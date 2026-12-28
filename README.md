# Ghanima · غنيمة

![Ghanima — automatic free-game claimer](brand/banner-github.png)

**Automatic claims for free game giveaways from Epic Games, Steam, GOG and IndieGala — straight to your account.**

[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-2.3.1-gold.svg)](CHANGELOG.md)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D4.svg)](#requirements)
[![Code signing](https://img.shields.io/badge/code%20signing-SignPath%20Foundation%20(pending)-informational.svg)](CODE_SIGNING_POLICY.md)

**Read this page in:** **English** · [العربية](README.ar.md)

[Releases](https://github.com/mustafa-alnafaai/ghanima/releases) ·
[Code signing policy](CODE_SIGNING_POLICY.md) ·
[Privacy](PRIVACY.md) ·
[Security](SECURITY.md) ·
[Contributing](CONTRIBUTING.md) ·
[Changelog](CHANGELOG.md)

Ghanima is a Windows desktop app that watches the stores for giveaways, knows which offers have
dropped to **$0**, and claims them for you instead of making you open every page and press the
claim button by hand. It runs in its own Microsoft Edge window and its own browser profile. The
interface is **bilingual: Arabic and English**.

![Ghanima running on Windows](screenshots/connect.png)

*The Arabic interface running as a real portable window. The interface can be switched to English
at any time; [see the English preview below](#english-interface).*

## Contents

- [What is new in 2.3.1](#what-is-new-in-231)
- [What is new in 2.3.0](#what-is-new-in-230)
- [What is new in 2.2.1](#what-is-new-in-221)
- [What is new in 2.2.0](#what-is-new-in-220)
- [Features](#features)
- [Supported stores](#supported-stores)
- [Requirements](#requirements)
- [Download, verify and run](#download-verify-and-run)
- [Using Ghanima](#using-ghanima)
- [Interface language](#interface-language)
- [Auto-claim in detail](#auto-claim-in-detail)
- [Privacy and your data](#privacy-and-your-data)
- [Code signing and Windows warnings](#code-signing-and-windows-warnings)
- [Uninstall](#uninstall)
- [Build from source](#build-from-source)
- [Tests](#tests)
- [Project layout](#project-layout)
- [Honest verification status](#honest-verification-status)
- [License, copyright and attribution](#license-copyright-and-attribution)
- [Contributing and reporting security issues](#contributing-and-reporting-security-issues)

## What is new in 2.3.1

A maintenance release: the application code is unchanged from 2.3.0.

- **Dependency hygiene.** The dev-only `node-forge` transitive dependency of the extension build
  was updated to 1.5.0 (five Dependabot alerts cleared); it is not part of the built extension.
  Pillow was removed from `requirements-build.txt` because packaging does not use it (the icon is
  already a multi-size `.ico`); Pillow has no fixed release for its current advisory yet and stays
  a brand-tools-only dependency (`tools/requirements-brand.txt`).
- **Repository hardening.** Dependabot security updates are enabled, open Dependabot alerts are
  zero, secret scanning and push protection remain on, and the `main` branch is protected from
  deletion and force-pushes.
- **Release.** `Ghanima-2.3.1-win64.zip` is rebuilt from this commit. All Phase 1 reliability
  features from 2.3.0 are included. The build is still unsigned while SignPath Foundation approval
  is pending.

## What is new in 2.3.0

**Phase 1 — Reliability.** Ghanima no longer treats "the claim button was clicked" as success: it
records each claim, checks the store's own answer, refuses to claim the same game twice, and tells
you honestly when a claim could not be confirmed.

- **Claim Verification and an honest claim state.** Every game has a durable claim record whose
  state is one of `pending`, `claimed`, `verified`, `unverified`, `failed`, `needs sign-in` or
  `manual`. New claims carry a verification receipt: Steam rechecks the account's owned apps
  (`steam-library`), GOG re-reads the giveaway status (`gog-status`), Epic records the store-page
  confirmation (`epic-confirmation` — the Epic page confirmed the order, not an independent library
  lookup) and IndieGala records the store API acknowledgement (`indiegala-api`). A `verified`
  claim is sticky and is never downgraded. Games claimed before this version, or marked by hand,
  are shown as **claimed — unverified**, never as verified.
- **Duplicate-claim protection.** Claim attempts and results go through idempotent, token-protected
  APIs (`/api/claims/attempt`, `/result`, `/verify`, `/import`). A verified/claimed/unverified/
  manual game cannot be claimed again; an attempt in progress is not counted twice; older claimed
  offers in `library.json` are backfilled as `unverified` so they are not re-claimed. The browser
  engine's claim history is imported, matched to offers by normalized store page and title,
  de-duplicated and used to upgrade claims when it carries verification.
- **Smart per-store retries.** Epic and Steam scans retry only transient failures with capped
  exponential backoff and jitter, honour `Retry-After` (seconds or HTTP-date) and record attempts,
  retries, HTTP status and an error code. A failed claim waits for a growing per-store backoff
  (the store's `Retry-After` wins when it asks for longer); a `needs sign-in` claim may be retried
  as soon as you sign in. The browser engine's network retry also honours `Retry-After` with jitter.
- **Session-expiry handling.** A 401/403 from IndieGala during a claim now marks the store signed
  out instead of being reported as a generic failure; claims become `needs sign-in` and offer a
  sign-in button. Unknown login state is shown as unknown, never as signed in.
- **Store Health Monitor and Activity & History.** A new **Activity & History** page shows, for
  Epic, Steam, GOG and IndieGala: connected/error, last check, last success, response time,
  consecutive and total failures, attempts/retries, the localized error and the next retry time —
  side by side with the engine's sign-in state and check/claim problems. The same page lists every
  claim (state, attempts, verification method and time, localized failure reason, retry countdown)
  and an event timeline. Both Arabic (RTL) and English (LTR) are supported.
- **Per-game operation log.** The ledger keeps every attempt, result, verification, manual mark and
  imported engine claim as an append-only event (latest 500, with sequence numbers) in
  `data/library.json`. The library file remains JSON and is migrated additively to schema 2; no
  data is deleted. Cloud accounts, AI features and Electron are still deliberately not used.
- **Clean engine upgrades.** The bundled browser engine is now version 4.4.1. On startup Ghanima
  fingerprints it and, when it changed since the previous run, removes the app profile's cached
  service-worker scripts before the browser opens. Real upgrade testing showed Chromium could keep
  executing an old cached background worker (even after a version bump), which would leave the
  dashboard on old bridge code. Passwords, cookies and store sessions are not touched.
- Version bumped to **2.3.0**; the release file is `Ghanima-2.3.0-win64.zip`.

## What is new in 2.2.1

A maintenance release: the shortcut icon fix for long OneDrive paths and updated GitHub Actions.
See [CHANGELOG.md](CHANGELOG.md) for the details.

## What is new in 2.2.0

- **English interface.** Every view, button, message, tooltip and dialog is available in English as
  well as Arabic. The layout mirrors to left-to-right for English, while keeping the same design.
- **Language switch.** Switch between **العربية** and **English** from the sidebar or from
  *Settings → Language*. The first run follows your system language (Arabic systems start in
  Arabic, everything else starts in English). Your choice is remembered for the next run.
- **Localised store data.** Default descriptions, type labels and store-error messages generated by
  the local backend are shown in English too; real game titles and descriptions are shown as the
  store provides them.
- **Open-source release preparation.** English README, Arabic README, contributing guide, code of
  conduct, privacy policy, code-signing policy, uninstaller, GitHub Actions CI and release
  workflows, SignPath artifact configuration and a step-by-step SignPath Foundation guide.
- **SignPath Foundation code signing support.** Releases built by the GitHub workflow can be signed
  for free by SignPath Foundation once the project is approved. See
  [Code signing policy](CODE_SIGNING_POLICY.md) and [docs/SIGNPATH.md](docs/SIGNPATH.md).
- Earlier 2.1.0 features are all still here: GOG and IndieGala, the per-run authenticated bridge
  token, the refined icon and brand, author notices, and the portable ZIP with SHA-256 checksums.

## Features

- **Automatic claiming** for Epic Games, Steam, GOG and IndieGala using your existing store
  sessions in Ghanima's own browser profile. Your passwords are never requested or stored.
- **Smart per-offer claim.** Each active offer has its own **Claim** button. It claims only that
  game, shows progress while it works, and becomes *Auto-claimed* when done. If the store is signed
  out it opens that store's sign-in page for you.
- **Claim all.** One button claims every active free offer.
- **Local library.** Every offer Ghanima discovers is saved locally with its status
  (available / claimed / ended), original price, discount and end date. You can search, filter and
  keep history even after an offer ends.
- **Four store filters and account chips** with a sign-in button for every disconnected store.
- **Upcoming offers** section with a live countdown.
- **Manual fallback.** If the browser engine cannot start, the dashboard still shows the offers
  with *Open store* and *Mark as claimed* buttons.
- **Automatic refresh** at 15 / 30 / 60 / 120 minutes, or manual only.
- **Bilingual Arabic / English** with right-to-left and left-to-right layouts.
- **Local and private by design:** a loopback-only server, no telemetry, no author-operated
  servers. See [Privacy](PRIVACY.md).
- **Portable.** Unzip, run the installer helper for shortcuts, and keep the folder anywhere. No
  administrator rights or system-wide installation are required.

## Supported stores

| Store | Offer listing | Claiming | Notes |
|---|---|---|---|
| Epic Games Store | Python fetcher (official store API) | Bundled engine | Free weekly games and 100% discounts |
| Steam | Python fetcher (store search) | Bundled engine | 100% discounts only |
| GOG | Bundled engine list | Bundled engine | Claims need a signed-in GOG account |
| IndieGala | Bundled engine list | Bundled engine | Freebies; the public list is often available before sign-in |

Only offers and discounts that drop the price to **zero** are tracked. Permanently free
free-to-play games are not counted. Steam's original prices are shown in USD from the US store as
an estimate.

**Not enabled in the UI yet:** Prime Gaming (needs an Amazon Prime subscription and extra
permissions) and Fab (asset packs rather than full games). They exist in the upstream claim engine
but are deliberately not exposed. Other stores are not supported.

The claiming engine is a modified fork of the open-source **Free Game Claimer** extension
(v4.4.0, GPL-3.0); see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) and the full modified
source in [`extension-source/`](extension-source/).

## Requirements

- Windows 10 or Windows 11, 64-bit.
- Microsoft Edge (preinstalled on Windows 10/11). The app opens its own Edge window and profile.
- An internet connection to reach the stores.
- For the portable download: no Python and no admin rights.
- For building from source: Python 3.12+ (standard library only at runtime) and Node.js 20+ for the
  extension and i18n tools.

## Download, verify and run

1. Download the latest `Ghanima-<version>-win64.zip` and `SHA256SUMS.txt` from
   [Releases](https://github.com/mustafa-alnafaai/ghanima/releases).
2. Verify the checksum **before** running anything:

   ```powershell
   Get-FileHash .\Ghanima-2.3.1-win64.zip -Algorithm SHA256
   Get-Content .\SHA256SUMS.txt
   ```

   The first value must equal the first line of `SHA256SUMS.txt`.
3. Extract the ZIP to a normal folder. A path without OneDrive synchronisation is preferable for
   the `data` folder and store sessions. If Windows marked the ZIP as downloaded, right-click it →
   **Properties** → check **Unblock** → **Apply**, then extract; or let `install.ps1` do it (it
   removes the Mark-of-the-Web from the app files automatically).
4. From the extracted folder, create the desktop and Start Menu shortcuts:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
   ```

   Or simply run `launch.vbs`. Using the shortcut is the supported way to start Ghanima: it prepares
   the app's browser profile and then opens the app window.
5. Open the **Ghanima / غنيمة** desktop shortcut.
6. On first run, press **Sign in once** and sign in to the stores you use inside the Edge windows
   that open. Return to Ghanima; it detects the sign-in and starts claiming automatically.

> **Do not double-click `Ghanima.exe` directly for everyday use.** The desktop shortcut runs
> `launch.vbs`, which enables the bundled engine in Ghanima's own browser profile before starting
> the app. Running the exe alone skips that preparation and may leave auto-claim offline.
> Keep the whole folder together: `Ghanima.exe` needs `_internal`, `extension`, `launch.vbs` and
> `ensure_engine.ps1`.

By default the interface follows your system language. You can switch it at any time; see
[Interface language](#interface-language).

## Using Ghanima

- **Home / Offers:** the active offers, original price, discount, end time, store filter, type
  filter and search. Each card has **Claim** and **Open page**.
- **Claim all (n):** claims every active free offer in one run and shows live progress.
- **Open page:** opens the offer in the same profile through the bundled engine, so the store
  session is shared. If the engine is offline, the button opens a regular browser window instead.
- **My Library:** every offer Ghanima has discovered, with its claim state, search, store/status
  filters and the date it was added or ends. Mark an offer as claimed or unmark it manually.
- **Settings:**
  - store accounts and engine status;
  - automatic refresh frequency;
  - the interface language;
  - data folder shortcut and privacy information;
  - About card with the author, version and GPL-3.0 licence.
- **Toasts and warnings:** the app announces started/finished claims, errors, security checks
  required by a store, or offers whose price changed. If a store asks for a CAPTCHA or extra
  approval, open it from the warning, finish the step, then press **Scan again**.

Claiming runs in the background; you can minimise the window and keep working. Closing every
Ghanima window stops the local server.

## Interface language

- **First run:** Arabic if your system/browser language starts with `ar`, otherwise English.
- **Switch:** use the **العربية / English** buttons at the bottom of the sidebar, or go to
  **Settings → Language** and press the other language. The page reloads immediately in the
  selected language and direction.
- **Remembered:** the choice is stored in `localStorage` and in a `gh-lang` cookie. A cookie is
  used in addition to `localStorage` because the local server picks a new random port on every
  run, while cookies are scoped to the host (`127.0.0.1`) and survive a new port.
- **Language names** are always shown in their own script (`العربية`, `English`), so you can find
  your way back from either language.

### English interface

![Ghanima English interface](screenshots/english-offers.png)

*English interface preview with sample data from the automated UI test. The real data comes from
the stores listed above.*

## Auto-claim in detail

| State | What happens |
|---|---|
| No store connected | The hero shows *Accounts need connecting* and a button that opens the store sign-in pages. |
| Signed in | Ghanima detects it, starts claiming active offers and shows live progress. |
| Ready | *Claim all (n)* and a **Claim** button on every active offer are available. |
| Claimed | The offer shows *Auto-claimed* and stays in the library. |
| Store asks for verification | A clear warning such as *Security check required* appears with **Open store**, which opens the exact offer that stalled. Finish the step, then scan again. |
| Price is no longer zero | Ghanima refuses to continue the purchase, refreshes the list and tells you the offer changed. |
| Engine offline or browser problem | The dashboard stays usable in manual mode with *Open store* and *Mark as claimed*. |

- Claims happen **in your store account**. Ghanima presses the claim steps for you using the store
  session already signed in inside Ghanima's Edge profile.
- **The dashboard's link is not trusted for claiming.** The engine looks the offer up in the
  store's own list (the same list used by the extension's claim button) and refuses unknown
  links or non-store hosts. If the offer is not listed yet, it refreshes that store's list first.
- **No passwords:** sign-in happens on the stores' own pages. Ghanima never asks for or stores
  your store password. The session lives in `data/.browser-profile`.
- The local dashboard and the engine talk over a bridge restricted to `127.0.0.1` and protected by
  a fresh random 256-bit token for every run. Commands are limited to a closed list, rate-limited
  to 300 ms per claim/open action, and validated against official store hosts. See
  [SECURITY.md](SECURITY.md).
- **GOG and IndieGala** lists come from the engine. They appear after the engine produces its list
  (often after a scan or a claim). The IndieGala public list usually loads even before signing in;
  GOG needs a signed-in account. If they do not appear, press **Claim all** once or confirm that
  you are signed in.
- Stores may throttle or ask for CAPTCHA/2FA; such a step needs you. Ghanima retries where it can
  and shows what is blocking.

## Privacy and your data

- Everything runs locally on your PC. The local web server listens on `127.0.0.1` only.
- **No telemetry, no analytics, no author-operated servers, no ads.**
- Data lives in the `data` folder next to the app:

  | Path | Contents |
  |---|---|
  | `data/library.json` | Discovered offers, their status and settings. Never passwords. |
  | `data/.browser-profile/` | Ghanima's private Edge profile with your store sign-in sessions. **Never share this folder.** |
  | `data/logs/app.log` | Local run log (not uploaded automatically). |
  | `data/runtime.json` | Current port and session token, recreated every run. |

- The app talks to the stores' official sites to list offers and perform the claims you ask for.
  It does not send anything to the author.
- The language preference is stored locally in a cookie (`gh-lang`) and `localStorage`.
- Full details: [PRIVACY.md](PRIVACY.md). Threat model and recommendations:
  [SECURITY.md](SECURITY.md).

> Don't share the `data` folder or put the app folder on a public network share. Anyone who can
> open `data/.browser-profile` can use your signed-in store sessions. Enable 2FA on your store
> accounts and delete the profile if you suspect a leak.

## Code signing and Windows warnings

**Current status: the published `Ghanima.exe` is not yet code-signed.** Windows may show
*Open File – Security Warning* or *Unknown Publisher*, especially for a fresh download or a copy
that still carries the Mark-of-the-Web. This is a warning about the missing signature, not an
error in the app. Verify the SHA-256 checksum and run it from the **Ghanima** desktop shortcut.
`install.ps1` and `ensure_engine.ps1` remove the download mark automatically; you can also unblock
the file in its Properties.

> **The desktop / Start Menu icon shows a generic white page:** Some Windows + OneDrive setups
> fail to resolve a shortcut's custom icon when its path is very long (for example a workspace deep
> inside OneDrive Documents). The icon embedded in `Ghanima.exe` is fine. `install.ps1` now copies
> `assets/icon.ico` to a short per-copy file under `%LOCALAPPDATA%\Ghanima\icons\` and points both
> shortcuts there. Re-run `install.ps1` to recreate shortcuts made by an older version, then press
> **F5** on the desktop if Explorer still shows the old icon. `uninstall.ps1` removes that icon
> file.

**Free code signing for this open-source project:** the repository is prepared for
[SignPath Foundation](https://signpath.org/), which provides free code signing to eligible
open-source projects. The application is prepared but **not yet approved**; until it is approved,
releases remain unsigned. After approval, the release workflow in
[`.github/workflows/release.yml`](.github/workflows/release.yml) builds `Ghanima.exe` on
GitHub-hosted runners, submits it to SignPath, waits for manual approval and packages only the
signed executable.

When that is active, Windows will show **SignPath Foundation** as the verified publisher — not the
author. That is expected: the certificate is issued to SignPath Foundation, which vouches that the
file was built from this repository. See [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md) for the
policy, roles and privacy link, and [docs/SIGNPATH.md](docs/SIGNPATH.md) for the exact application
and configuration steps.

SmartScreen reputation has to be built over downloads and time even with a valid certificate, so
early signed releases may still warn for a while. Local builds can also be signed with a
CA-issued certificate owned by the author via `release.ps1 -PfxPath`/`-PfxPassword`; a self-signed
certificate is not suitable for public distribution. Verification in PowerShell:

```powershell
Get-AuthenticodeSignature .\Ghanima.exe | Format-List Status, StatusMessage, SignerCertificate
Get-FileHash .\Ghanima-2.3.1-win64.zip -Algorithm SHA256
```

## Uninstall

Ghanima is portable; `install.ps1` only creates shortcuts and unblocks files. To remove it:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1        # shortcuts only
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1 -RemoveData   # and local data/profile
```

`uninstall.ps1` removes the desktop and Start Menu shortcuts created by `install.ps1` and the
per-copy shortcut icon under `%LOCALAPPDATA%\Ghanima\icons\`. With
`-RemoveData` it also deletes the `data` folder (library, logs, browser profile and store sessions)
after checking that Ghanima is not running from that folder. After that, delete the extracted app
folder. If you want to sign out of store sessions first, sign out in Ghanima's Edge window or run
the uninstaller with `-RemoveData`.

## Build from source

```powershell
git clone https://github.com/mustafa-alnafaai/ghanima.git
cd ghanima
python -m unittest discover -s tests -v
python app.py
```

`python app.py` starts the local server, prepares the engine profile (when running from source) and
opens the app window. See [Requirements](#requirements). For a packaged build:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

`build.ps1` installs PyInstaller into `.builddeps` if needed and creates `Ghanima.exe` and
`_internal/` at the project root. To build the portable release ZIP and checksums:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\release.ps1
```

That creates `release/Ghanima-2.3.1-win64.zip` and `release/SHA256SUMS.txt`. Pass `-SkipBuild` to
reuse the current build, or `-Version X.Y.Z` when bumping the version.

### Rebuilding the bundled claim engine (optional)

The complete modified extension source is in [`extension-source/`](extension-source/) (see its
`README-GHANIMA.md`). With Node.js 20+:

```powershell
cd extension-source
npm ci
npm run compile
npm run build
Remove-Item ..\extension -Recurse -Force
Copy-Item .\dist\chrome-mv3 ..\extension -Recurse
```

The extension ID is fixed (`onpijcckkoeakabbacgkcoieomkfaief`) by the manifest `key` in
`wxt.config.ts`; `web/index.html` carries the same ID in `gh-extension-id`. Change both together.

### Editing translations

Arabic is the source language of the interface. Developer notes are in
[`tools/i18n/README.md`](tools/i18n/README.md). In short:

```powershell
cd tools/i18n
npm ci
node build.cjs --check    # verifies every Arabic literal has an English entry
node build.cjs            # regenerates web/i18n.js from tools/i18n/en.json + web/app.js
```

Commit `web/i18n.js`; it is bundled into the app. The CI workflow runs the same check.

## Tests

```powershell
# Python unit and integration tests (32)
python -m unittest discover -s tests -v

# JavaScript syntax + translation coverage
node --check web\app.js
node --check web\i18n.js
cd tools\i18n; npm ci; node build.cjs --check; cd ..\..

# Bilingual interface test: Playwright drives Microsoft Edge, mocks only the extension bridge
# and serves deterministic sample offers from a temporary Store.
python tests\ui\i18n_ui_test.py
```

The UI test needs the Python `playwright` package and Microsoft Edge; it uses no browser download.
It verifies the English and Arabic views, language switching and persistence across local ports,
smart claim and claim-all with the mocked bridge, the library, settings, the absence of leftover
Arabic in English mode (except the native language button), and no horizontal overflow from
430 px to 1320 px. See [tests/ui/](tests/ui/) and the CI workflow.

The test count and coverage in this repository describe what was actually executed in development.
They are not a promise that every store flow works at every moment: stores change, throttle and
require human verification. See [Honest verification status](#honest-verification-status).

## Project layout

| Path | Purpose |
|---|---|
| `app.py` | Entry point: local server, session/bridge tokens, browser window |
| `Ghanima.exe`, `_internal/` | PyInstaller build artifacts |
| `ghanima/` | Python package: `sources.py`, `store.py`, `controller.py`, `server.py`, `browser.py`, `engine.py`, `util.py` |
| `extension/` | Bundled claim engine (modified Free Game Claimer fork, GPL-3.0) |
| `extension-source/` | Full corresponding source of the engine fork (WXT/TypeScript) |
| `web/` | Bilingual interface: `index.html`, `styles.css`, `app.js`, `i18n.js` |
| `launch.vbs`, `ensure_engine.ps1` | Shortcut launcher and one-time engine preparation helper |
| `install.ps1`, `uninstall.ps1` | Shortcut installer and uninstaller |
| `build.ps1`, `release.ps1` | Exe build and portable release ZIP + `SHA256SUMS.txt` |
| `tools/i18n/` | Translation build (`en.json` → `web/i18n.js`) and literal checker |
| `tools/make_icon.py`, `tools/make_brand.py` | Icon and brand-generation scripts |
| `tests/` | Python unit/integration tests and `tests/ui/` Playwright test |
| `assets/`, `brand/`, `screenshots/` | App icon, brand assets and UI screenshots |
| `docs/` | [Reliability design (Phase 1)](docs/RELIABILITY.md), [SignPath guide](docs/SIGNPATH.md), [v2 Rust roadmap](docs/V2-RUST.md) |
| `.github/workflows/` | `ci.yml` (tests), `release.yml` (build, SignPath, release) |
| `.signpath/artifact-configuration.xml` | SignPath artifact configuration |
| `AUTHORS.md`, `COPYRIGHT.md`, `NOTICE`, `THIRD-PARTY-NOTICES.md` | Copyright, licensing and third-party notices |
| `CODE_SIGNING_POLICY.md`, `PRIVACY.md`, `SECURITY.md` | Signing policy, privacy policy, security model |

## Honest verification status

- **Automated tests:** 74 Python unit/integration tests pass, including `tests/test_phase1.py` for
  the claim ledger, verification states, retries, health counters and the new claim APIs. The Node translation check validates
  that every Arabic source literal has an English entry. The Playwright bilingual UI test passes
  220 checks in English and Arabic with a mocked extension bridge and deterministic sample offers,
  including the new Activity & History page, the Store Health Monitor, verified/unverified/failed/
  needs-sign-in claim states, claim-history import and retry actions.
- **Real browser engine:** earlier real tests loaded the bundled extension in Edge with all four
  stores enabled, verified bridge-token rejection (missing/wrong token), started `claimOffer` for
  Epic/GOG/IndieGala, performed a real scan that fetched the public IndieGala list (8 freebies,
  including *My Darkest Witch*), and confirmed that nothing was claimed while signed out. GOG's
  giveaway list required a signed-in account.
- **Not fully verified:** the final claim on a **signed-in** GOG or IndieGala account (and the
  final steps of Epic/Steam claims) could not be confirmed end-to-end, because that needs real
  store accounts and may involve CAPTCHA/2FA. The claim flow was exercised through the mocked
  bridge and the real engine's pre-claim checks. If a store asks for verification, finish it from
  the warning in the app and scan again.
- **Proprietary store automation** can break when stores change their pages. Ghanima is an
  unofficial project and is not affiliated with the stores, Valve, Epic Games, GOG, IndieGala or
  the Free Game Claimer authors. Use it only with accounts where this automation is allowed.

## License, copyright and attribution

**© 2026 Mustafa S.AL-Nafaai (مصطفى سعد النافعي).** Ghanima, its name, logo, interface, original
code and modifications are by the author. The project is licensed as a whole under the
**GNU General Public License v3.0 (GPL-3.0)** — see [LICENSE](LICENSE), [NOTICE](NOTICE),
[COPYRIGHT.md](COPYRIGHT.md) and [AUTHORS.md](AUTHORS.md).

The claim engine is based on the open-source
[Free Game Claimer](https://github.com/spin311/epic-free-games-claim) v4.4.0 (GPL-3.0). The
upstream authors keep their copyright; the corresponding source of the modified fork is in
[`extension-source/`](extension-source/) and the changes are documented in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). Store names and logos are trademarks of their
owners and are used only to identify the stores the app connects to. The software is provided
**without warranty**.

The next phase is planned as a separate, fully original project with a new engine and a Rust
core under the author's name; see the [v2 Rust roadmap](docs/V2-RUST.md) (Arabic). It has not been
started yet. Reimplementing after reading GPL code is not a clean-room process; the roadmap
discusses this legal caveat.

## Contributing and reporting security issues

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md) first. For translations and UI changes, run the i18n check
and the UI test. Never commit `data/`, `extension/bridge-secret.json`, signing keys or `.pfx`
files.

Please do **not** open public issues for security vulnerabilities. Use GitHub's private
**Report a vulnerability** feature in this repository's Security tab or contact the maintainer
privately; see [SECURITY.md](SECURITY.md). Report store breakage from the store's own pages only
when it does not expose private session data.

---

**Keywords:** free games, Epic Games, Steam, GOG, IndieGala, automatic claim, giveaway, Windows,
Arabic, English, bilingual, open source, GPL-3.0, SignPath Foundation.
