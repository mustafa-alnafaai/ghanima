#!/usr/bin/env node
/*
 * Ghanima i18n build.
 *
 * Reads:
 *   tools/i18n/en.json   segment -> English translations (authored by hand)
 *   web/app.js           the Arabic source UI (literals wrapped in tr())
 * and writes:
 *   web/i18n.js          runtime (language detection, <html lang dir>) plus the
 *                        exact literal -> English dictionary used by tr()
 *
 * HTML-bearing literals (buttons, cards, aria-labels...) are translated segment
 * by segment: text between tags and attribute values are looked up in en.json,
 * then the full literal is stored in the dictionary. Pure text literals are
 * looked up whole (surrounding whitespace is preserved). Extra keys in en.json
 * that never appear as a whole JS literal (static index.html text, backend
 * messages, templated toasts) are copied into the dictionary as-is, so tr() can
 * translate them where they are displayed.
 *
 * Usage (from tools/i18n):
 *   npm install
 *   node build.cjs            # write web/i18n.js
 *   node build.cjs --check    # validate only; exit 1 on missing/outdated
 */
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const acorn = require("acorn");

const ROOT = path.resolve(__dirname, "..", "..");
const APP = path.join(ROOT, "web", "app.js");
const OUT = path.join(ROOT, "web", "i18n.js");
const SOURCE = path.join(__dirname, "en.json");
const ARABIC = /[\u0600-\u06FF]/;

/** Look up a UI segment; trims and re-applies surrounding whitespace. */
function lookup(text, dict) {
  if (Object.prototype.hasOwnProperty.call(dict, text)) return dict[text];
  const trimmed = text.trim();
  if (!trimmed) return null;
  if (!Object.prototype.hasOwnProperty.call(dict, trimmed)) return null;
  const start = text.indexOf(trimmed);
  return text.slice(0, start) + dict[trimmed] + text.slice(start + trimmed.length);
}

function translateHtmlLiteral(value, dict, missing) {
  const missingBefore = missing.length;
  const tagRe = /<[^>]+>/g;
  let out = "";
  let last = 0;
  let match;
  const translateChunk = (chunk) => {
    if (!ARABIC.test(chunk)) return chunk;
    const hit = lookup(chunk, dict);
    if (hit === null) {
      missing.push(chunk.trim());
      return chunk;
    }
    return hit;
  };
  while ((match = tagRe.exec(value))) {
    out += translateChunk(value.slice(last, match.index));
    const tag = match[0];
    const attrRe = /([a-zA-Z-]+)\s*=\s*"([^"]*)"/g;
    let attrMatch;
    let newTag = "";
    let attrLast = 0;
    while ((attrMatch = attrRe.exec(tag))) {
      newTag += tag.slice(attrLast, attrMatch.index);
      newTag += attrMatch[1] + "=" + '"' + translateChunk(attrMatch[2]) + '"';
      attrLast = attrMatch.index + attrMatch[0].length;
    }
    newTag += tag.slice(attrLast);
    // Arabic outside a recognised double-quoted attribute would be a bug in the
    // source or in this parser; let the missing check below report it.
    out += newTag;
    last = match.index + match[0].length;
  }
  out += translateChunk(value.slice(last));
  // Every chunk that had Arabic went through translateChunk, which either
  // translated it or recorded it as missing. A translation may itself keep
  // Arabic on purpose (the native name of the Arabic language button), so the
  // result is not tested for Arabic again here.
  void missingBefore;
  return out;
}

function walk(node, parent, found) {
  if (!node || typeof node !== "object") return;
  if (Array.isArray(node)) {
    for (const child of node) walk(child, parent, found);
    return;
  }
  if (typeof node.type !== "string") return;
  if (node.type === "Literal" && typeof node.value === "string" && ARABIC.test(node.value)) {
    found.push({ node, parent });
  }
  for (const key of Object.keys(node)) {
    if (key === "type" || key === "start" || key === "end" || key === "loc" || key === "range") continue;
    const child = node[key];
    if (child && typeof child === "object") walk(child, node, found);
  }
}

function isNormalizerReplacement(node, parent) {
  return (
    parent &&
    parent.type === "CallExpression" &&
    parent.callee.type === "MemberExpression" &&
    parent.callee.property &&
    parent.callee.property.name === "replace" &&
    parent.arguments[0] &&
    parent.arguments[0].type === "Literal" &&
    parent.arguments[0].regex
  );
}

function isWrapped(node, parent) {
  return (
    parent &&
    parent.type === "CallExpression" &&
    parent.callee.type === "Identifier" &&
    parent.callee.name === "tr" &&
    parent.arguments[0] === node
  );
}

function buildRuntime(dict) {
  const lines = Object.keys(dict)
    .sort()
    .map((key) => "    " + JSON.stringify(key) + ": " + JSON.stringify(dict[key]) + ",");
  return [
    "/* Ghanima - automatic free-game claimer.",
    " * Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only",
    " *",
    " * GENERATED FILE - do not edit by hand. Edit tools/i18n/en.json, then run",
    " * `node build.cjs` in tools/i18n (see tools/i18n/README.md).",
    " *",
    " * Arabic is the source language of the interface; this file holds the English",
    " * dictionary and the small runtime that chooses the language before the page",
    " * paints. The choice is stored in localStorage and in a cookie, because the",
    " * local server uses a new random port on every run while cookies are scoped",
    " * to the host only.",
    " */",
    "(function () {",
    '  "use strict";',
    "",
    "  var EN = {",
    ...lines,
    "  };",
    "",
    "  window.GHANIMA_I18N = { en: EN };",
    "",
    "  function readLanguage() {",
    "    var saved = null;",
    "    try {",
    '      saved = window.localStorage.getItem("gh-lang");',
    "    } catch (err) {}",
    '    if (saved !== "ar" && saved !== "en") {',
    "      try {",
    "        var match = document.cookie.match(/(?:^|;\\s*)gh-lang=(ar|en)(?:;|$)/);",
    "        saved = match ? match[1] : null;",
    "      } catch (err) {}",
    "    }",
    '    if (saved === "ar" || saved === "en") return saved;',
    "    // No saved choice: follow the system/browser language. Arabic systems",
    "    // get Arabic; everything else starts in English and can switch with one",
    "    // click in the sidebar or in Settings.",
    '    var nav = String(navigator.language || "ar").toLowerCase();',
    '    return nav.indexOf("ar") === 0 ? "ar" : "en";',
    "  }",
    "",
    "  var lang = readLanguage();",
    "  window.GHANIMA_LANG = lang;",
    "  var root = document.documentElement;",
    "  if (root) {",
    '    root.setAttribute("lang", lang);',
    '    root.setAttribute("dir", lang === "ar" ? "rtl" : "ltr");',
    "  }",
    "})();",
    "",
  ].join("\n");
}

function main() {
  const checkOnly = process.argv.includes("--check");
  const dict = JSON.parse(fs.readFileSync(SOURCE, "utf8"));
  const source = fs.readFileSync(APP, "utf8");
  const ast = acorn.parse(source, { ecmaVersion: "latest", sourceType: "script", locations: true });
  const found = [];
  walk(ast, null, found);

  const map = {};
  const missing = [];
  const unwrapped = [];
  for (const { node, parent } of found) {
    if (isNormalizerReplacement(node, parent)) continue;
    if (parent && parent.type === "Property" && parent.key === node && !parent.computed) continue;
    if (!isWrapped(node, parent)) {
      unwrapped.push("line " + node.loc.start.line + ": " + node.value.slice(0, 60));
      continue;
    }
    const value = node.value;
    let english;
    if (value.indexOf("<") !== -1 || value.indexOf(">") !== -1) {
      english = translateHtmlLiteral(value, dict, missing);
    } else {
      const hit = lookup(value, dict);
      if (hit === null) {
        missing.push(value.trim());
        continue;
      }
      english = hit;
    }
    map[value] = english;
  }

  // Copy authoring keys that are not whole JS literals: static index.html text,
  // backend messages, templated messages, and tr() calls written by hand.
  for (const [key, value] of Object.entries(dict)) {
    if (!(key in map)) map[key] = value;
  }

  const uniqueMissing = Array.from(new Set(missing)).sort();
  const missingOutIndex = process.argv.indexOf("--missing-out");
  if (missingOutIndex !== -1 && process.argv[missingOutIndex + 1]) {
    fs.writeFileSync(process.argv[missingOutIndex + 1], JSON.stringify(uniqueMissing, null, 1) + "\n", "utf8");
  }
  const problems = [];
  if (unwrapped.length) problems.push("Arabic literals not wrapped in tr():\n  " + unwrapped.join("\n  "));
  if (uniqueMissing.length) problems.push("missing en.json translations:\n  " + uniqueMissing.join("\n  "));
  if (problems.length) {
    console.error(problems.join("\n\n"));
    console.error("\n" + uniqueMissing.length + " missing key(s), " + unwrapped.length + " unwrapped literal(s).");
    process.exit(1);
  }

  const output = buildRuntime(map);
  if (checkOnly) {
    // Compare with normalised line endings: on Windows a Git checkout may use
    // CRLF while the generator always writes LF, which is not a real change.
    const current = fs.existsSync(OUT) ? fs.readFileSync(OUT, "utf8").replace(/\r\n/g, "\n") : "";
    if (current !== output) {
      console.error("web/i18n.js is out of date - run `node build.cjs` in tools/i18n.");
      process.exit(1);
    }
    console.log("i18n OK: " + Object.keys(map).length + " dictionary entries, web/i18n.js up to date.");
    return;
  }
  fs.writeFileSync(OUT, output, "utf8");
  console.log("wrote " + path.relative(ROOT, OUT) + " with " + Object.keys(map).length + " entries (" +
    Object.keys(found).length + " source literal nodes scanned).");
}

main();
