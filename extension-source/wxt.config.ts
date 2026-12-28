// Ghanima fork - automatic free-game claimer.
// Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
import { defineConfig } from 'wxt';
import { copyFile, rm } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
// Relative imports: the config loads outside Vite, so the `@/` alias isn't set up yet.
import { ACCESS_GROUP_ORIGINS, withOptionalHostAccess } from './entrypoints/utils/optionalAccess.ts';
import { RUNTIME_CONTENT_SCRIPT_MATCHES } from './entrypoints/utils/runtimeContentScripts.ts';

// WXT's manifest type predates Mozilla's data_collection_permissions, so the
// gecko settings are typed here rather than checked against it.
interface GeckoSettings {
  id: string;
  strict_min_version: string;
  // Only 'none' for now: a data category added here must also be true of the code.
  data_collection_permissions: { required: Array<'none'> };
}

const GECKO_SETTINGS: GeckoSettings = {
  id: '{116f2aed-395e-42cd-8bf1-1b221519911d}',
  // declarativeNetRequestWithHostAccess (the Luna lookup's Origin rewrite)
  // needs Firefox 113.
  strict_min_version: '113.0',
  // Firefox 140+ shows this at install. What does leave the browser (a typed Legacy Games email,
  // into Legacy's own form; version and browser in the uninstall address) is in the AMO reviewer
  // notes, and on Firefox the problem report copies its diagnostics to the clipboard instead.
  data_collection_permissions: {
    required: ['none'],
  },
};

export default defineConfig({
  outDir: "dist",
  modules: ['@wxt-dev/module-react'],
  // GPL-3.0 requires the license text with every copy. The hooks below copy the repo-root LICENSE
  // into the output, and briefly here so the sources zip stores it as LICENSE, not '../LICENSE'.
  zip: {
    includeSources: ['LICENSE'],
  },
  alias: {
    '@': '.',
  },
  // Vite 7.2+ drops license comments when it minifies; keep them inline so the bundles still
  // carry React's MIT notices.
  vite: () => ({
    esbuild: { legalComments: 'inline' },
  }),
  manifest: {
    default_locale: 'en',
    // Ghanima fork: own name, icon and a fixed public key so the local dashboard
    // can always reach the extension through externally_connectable.
    name: 'Ghanima - Automatic Free Game Claimer',
    description: 'Automatically claims free-to-keep games from Epic Games Store and Steam using the sessions already signed in to this browser.',
    key: 'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA+zfTRmny+2FVk1oWqmMFUMpCPHSGjS7f4ka0bV0Ek8kyo6EFFf7BDvLAP1bteoMBTyiviTdn4ZOPW6F/xsVrH1TcW7v0Yjv2eppUPd3VuEl8t9BQ1QEakGKpW3Ivg4ms3tXZYstOvwtIaoYjxt5hzX/m1IVVUZJ7XVz28boJ3oE9jaWMm6Ff6t1SBTQAey4Xrqyt2s3Y5U/a5rUasHeUvqcIkf4S8C684sgBE617+lz6G1oeLOsA6USQJBRen/2JCZy0VVQFKbS5wmVjD0o//QQdGrV7UeQieu2R2A3JcU0Z0DjS01MbRwZRyiJqRWnW0YP/op1nggH8QruXFGWl5wIDAQAB',
    externally_connectable: {
      matches: ['http://127.0.0.1/*'],
    },
    permissions: ['storage', "tabs", "scripting", "alarms", "declarativeNetRequestWithHostAccess"],
    // Asked for when the user turns on NotifySwitch.
    optional_permissions: ['notifications'],
    // Never add one: Chrome disables an extension on update until the user approves a new
    // install-time host. Every other host is optional, requested from the popup.
    host_permissions: [
      'https://store.steampowered.com/*',
      "https://store-site-backend-static-ipv4.ak.epicgames.com/*"
    ],
    browser_specific_settings: {
      gecko: GECKO_SETTINGS,
      // Lists FGC for Firefox for Android on AMO. 120 is the first release with
      // general extension support there.
      gecko_android: { strict_min_version: '120.0' },
    },
  },
  hooks: {
    'zip:sources:start': async (wxt) => {
      await copyFile(join(wxt.config.root, '..', 'LICENSE'), join(wxt.config.root, 'LICENSE'));
    },
    'zip:sources:done': async (wxt) => {
      await rm(join(wxt.config.root, 'LICENSE'), { force: true });
    },
    'build:done': async (wxt) => {
      // In the sources zip (where reviewers rebuild) LICENSE sits in the root;
      // in the repo it is one level up.
      const ownLicense = join(wxt.config.root, 'LICENSE');
      const license = existsSync(ownLicense) ? ownLicense : join(wxt.config.root, '..', 'LICENSE');
      await copyFile(license, join(wxt.config.outDir, 'LICENSE'));
    },
    // WXT adds every runtime content script's matches to host_permissions;
    // those and the optional groups' origins move to the optional list. The
    // hook's contract is to edit the manifest it's handed, hence the assign.
    'build:manifestGenerated': (wxt, manifest) => {
      Object.assign(manifest, withOptionalHostAccess(manifest, wxt.config.manifestVersion, RUNTIME_CONTENT_SCRIPT_MATCHES));
      // Ghanima fork: the desktop dashboard enables GOG and IndieGala from its
      // own onboarding, where Chrome's optional-permission prompt cannot be
      // shown. Keep only those two stores' origins as install-time required
      // hosts so they can be switched on without an extra browser dialog.
      // Every other store stays optional, exactly as upstream.
      const gogAndIndieGala = [...ACCESS_GROUP_ORIGINS.gog, ...ACCESS_GROUP_ORIGINS.indieGala];
      const required = new Set(gogAndIndieGala);
      const raw = manifest as unknown as {
        host_permissions?: string[];
        optional_host_permissions?: string[];
        optional_permissions?: string[];
      };
      raw.host_permissions = [...new Set([...(raw.host_permissions ?? []), ...gogAndIndieGala])];
      if (wxt.config.manifestVersion === 3) {
        raw.optional_host_permissions = (raw.optional_host_permissions ?? []).filter((origin) => !required.has(origin));
      } else {
        raw.optional_permissions = (raw.optional_permissions ?? []).filter((origin) => !required.has(origin));
      }
    },
  },
});
