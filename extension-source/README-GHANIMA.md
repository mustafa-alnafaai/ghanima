# Ghanima claim engine — source of the bundled extension fork

This folder is the complete, modified WXT source tree of the extension bundled in
`../extension`. It is a fork of **Free Game Claimer 4.4.0**
(<https://github.com/spin311/epic-free-games-claim>), licensed under **GPL-3.0**
(see `LICENSE`). Ghanima is an unofficial fork and is not affiliated with the
upstream author or the stores it talks to. Fork modifications and the Ghanima
bridge: © 2026 Mustafa Saad Mutashar Al-Nafaai (GPL-3.0).

## Changes made for Ghanima

| File | Change |
|---|---|
| `wxt.config.ts` | Static Ghanima name/description, fixed manifest `key`, `externally_connectable.matches = ["http://127.0.0.1/*"]`. GOG and IndieGala origins stay in `host_permissions` (required) so the dashboard can enable them without an optional-permission prompt; every other store remains optional. |
| `entrypoints/background.ts` | Added the authenticated `runtime.onMessageExternal` bridge with actions `ping`, `status`, `configure`, `claimNow`, `claimOffer`, `openLogin` (epic/steam/gog/indiegala), `openStore`; `answerExternalMessage` / `buildExternalStatus` helpers; origin checked against `http://127.0.0.1:<port>/`; removed the welcome-tab side effect on install. Every bridge message must carry the per-launch token read from `bridge-secret.json` (written by the Ghanima launcher); mutating actions are rate limited to 300 ms. `claimOffer` resolves a single game from the store's own list for Epic, Steam, GOG and IndieGala (refreshing that list without claiming when it is not listed yet) and uses upstream's `claimListedGame` pick path. `configure` switches the four dashboard stores on. `openStore` accepts an optional validated offer link from the same store's https host. `status` now also reports GOG/IndieGala `games`, `login`, `health`, `stores` and `lists`. |
| `entrypoints/utils/uninstallPage.ts` | No-op: no external uninstall URL is configured. |
| `public/_locales/*/messages.json` | Extension name/action title changed to Ghanima; en/ar description updated. |
| `public/icon/*.png` | Replaced with the Ghanima chest icon. |

Everything else (store detection and claim logic, pacing, health checks, popup,
tests) is upstream code.

## Build

Requirements: Node.js 20+ and npm.

```powershell
npm install
npm run compile
npm run build
```

The unpacked MV3 build is written to `dist/chrome-mv3`. To update the app's
bundled copy, replace the contents of `../extension` with `dist/chrome-mv3`.
The extension ID stays `onpijcckkoeakabbacgkcoieomkfaief` because the manifest
`key` is fixed; `../web/index.html` and the fixed manifest key must stay in sync
if it is ever changed.

## Loading it into Edge/Chrome

Chromium 134+ disables unpacked extensions loaded with `--load-extension` unless
Developer mode is on in that browser profile. The Ghanima desktop app turns
Developer mode on once through the browser's own `chrome.developerPrivate`
API (`../ghanima/engine.py` for source runs, `../ensure_engine.ps1` invoked by
`../launch.vbs` for the packaged exe, both a short invisible warm-up); after
that the bundled extension stays enabled on every launch. This is a browser
rule, not a change to the upstream claim logic.

## Bridge token

The Ghanima launcher writes `bridge-secret.json` (random token, deleted on clean
shutdown) next to the built extension files before the browser starts, and the
dashboard page embeds the same token in `<meta name="gh-bridge-token">`. The
service worker reads the file with `fetch(runtime.getURL("bridge-secret.json"))`
(extension-origin only; the file is not web-accessible). Messages without the
right token get `{ok: false, error: "unauthorized"}`. Keep
`bridge-secret.json` out of source control and release packages (it is ignored
and excluded automatically).

The `canary/`, `release/` and `vitest.*.config.ts` files are kept from upstream
so the fork can be rebuilt and tested the same way.
