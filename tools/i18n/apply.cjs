#!/usr/bin/env node
/*
 * Ghanima i18n migration helper.
 *
 * Wraps every Arabic string literal in web/app.js with tr("...") so the runtime
 * can look it up in web/i18n.js when the interface language is English. Arabic
 * stays the source language, so the Arabic build is unchanged by construction.
 *
 * The transform is AST based (acorn), not a regex over the source text. It
 * deliberately skips:
 *   - literals that are already the first argument of tr(...)
 *   - object property keys (the dictionary keys are the values)
 *   - the replacement strings of .replace(/regex/, "x") calls (search
 *     normalisation must not be translated)
 *
 * The current web/app.js has already been migrated; keep this script for
 * reference or for re-running on an older copy. build.cjs validates that every
 * Arabic literal still has a translation.
 *
 * Usage (from tools/i18n):
 *   npm install
 *   node apply.cjs ../../web/app.js
 */
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const acorn = require("acorn");

const ARABIC = /[\u0600-\u06FF]/;

function isSkipped(node, parent) {
  if (!parent) return false;
  if (
    parent.type === "CallExpression" &&
    parent.callee.type === "Identifier" &&
    parent.callee.name === "tr" &&
    parent.arguments[0] === node
  ) {
    return true;
  }
  if (parent.type === "Property" && parent.key === node && !parent.computed) return true;
  if (
    parent.type === "CallExpression" &&
    parent.callee.type === "MemberExpression" &&
    parent.callee.property &&
    parent.callee.property.name === "replace" &&
    parent.arguments[0] &&
    parent.arguments[0].type === "Literal" &&
    parent.arguments[0].regex
  ) {
    return true;
  }
  if (parent.type === "MethodDefinition" && parent.key === node && !parent.computed) return true;
  return false;
}

function walk(node, parent, found) {
  if (!node || typeof node !== "object") return;
  if (Array.isArray(node)) {
    for (const child of node) walk(child, parent, found);
    return;
  }
  if (typeof node.type !== "string") return;
  if (node.type === "Literal" && typeof node.value === "string" && ARABIC.test(node.value)) {
    if (!isSkipped(node, parent)) found.push({ node, parent });
  }
  for (const key of Object.keys(node)) {
    if (key === "type" || key === "start" || key === "end" || key === "loc" || key === "range") continue;
    const child = node[key];
    if (child && typeof child === "object") walk(child, node, found);
  }
}

function main() {
  const file = process.argv[2];
  if (!file) {
    console.error("usage: node apply.cjs <path-to-app.js>");
    process.exit(2);
  }
  const source = fs.readFileSync(file, "utf8");
  const ast = acorn.parse(source, { ecmaVersion: "latest", sourceType: "script", locations: true });
  const found = [];
  walk(ast, null, found);
  const insertions = found.filter(({ node, parent }) => !isSkipped(node, parent));
  insertions.sort((a, b) => b.node.start - a.node.start);
  let output = source;
  for (const { node } of insertions) {
    output = output.slice(0, node.start) + "tr(" + output.slice(node.start, node.end) + ")" + output.slice(node.end);
  }
  fs.writeFileSync(file, output, "utf8");
  console.log("wrapped " + insertions.length + " Arabic literals in " + path.basename(file));
}

main();
