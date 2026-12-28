# Development guide

This page is for people building, testing or releasing Ghanima. If you only want to use the app,
the [README](../README.md) is the right place to start. Arabic readers can use
[README.ar.md](../README.ar.md) for usage; this developer guide is in English.

## Contents

- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Project layout](#project-layout)
- [Tests and checks](#tests-and-checks)
- [Interface and translations](#interface-and-translations)
- [Bundled claim engine](#bundled-claim-engine)
- [Packaging a release](#packaging-a-release)
- [Version checklist](#version-checklist)
- [Code signing and releases](#code-signing-and-releases)
- [Verification status and known limits](#verification-status-and-known-limits)

## Requirements

- Windows 10 or 11, 64-bit, with Microsoft Edge installed.
- Python 3.12+ for the app and tests. The runtime uses the standard library only.
- Node.js 20+ for the extension and translation tools.
- Git, and PowerShell 5.1+ for the build scripts.

## Quick start

```powershell
git clone https://github.com/mustafa-alnafaai/ghanima.git
cd ghanima
python -m unittest discover -s tests -v
python app.py
```

`python app.py` starts the loopback server, prepares the bundled engine in Ghanima's own Edge
profile when running from source, and opens the app window. Pass `--data-dir <path>` if you want the
local data folder somewhere else (if the app folder is not writable, Ghanima falls back to
`%LOCALAPPDATA%\Ghanima\data`). Use a dedicated test account when you are exercising real store
flows; never point development at a profile you are not willing to lose.

Do not commit anything from `data/`, `extension/bridge-secret.json`, `*.pfx` or other signing
material. They are git-ignored for a reason.

## Project layout

| Path | Purpose |
|---|---|
| `app.py` | Entry point: local server, session and bridge tokens, browser window |
| `ghanima/` | Python package: store sources, local store, claim controller, server, browser/engine helpers and adapters |
| `web/` | Arabic-first interface (`index.html`, `styles.css`, `app.js`, generated `i18n.js`) |
| `extension/` | Built claim engine loaded into Ghanima's Edge profile |
| `extension-source/` | Full corresponding source of the engine fork (WXT + TypeScript) |
| `launch.vbs`, `ensure_engine.ps1` | Everyday launcher and engine-profile preparation |
| `install.ps1`, `uninstall.ps1` | Shortcut installer and uninstaller |
| `build.ps1`, `release.ps1` | Executable build and portable ZIP + checksum packaging |
| `tools/i18n/` | Translation build (`en.json` → `web/i18n.js`) and literal checker |
| `tools/make_icon.py`, `tools/make_brand.py` | Icon and brand asset generation |
| `tests/` | Python unit/integration tests and `tests/ui/` Playwright test |
| `docs/` | Reliability design, SignPath guide, this guide, roadmap, contributing/conduct, Arabic security policy |
| `docs/legal/` | `AUTHORS.md`, `COPYRIGHT.md`, `NOTICE`, `THIRD-PARTY-NOTICES.md` |
| `docs/brand/`, `docs/screenshots/` | Brand assets and interface screenshots |
| `.github/workflows/` | CI and release automation |
| `.signpath/artifact-configuration.xml` | SignPath artifact restrictions |

The root keeps only the app entry point, build/launch scripts, the READMEs, the license and the
three public-facing policies (`PRIVACY.md`, `SECURITY.md`, `CODE_SIGNING_POLICY.md`). Everything
else lives under `docs/` or a purpose-specific folder. Keep it that way when adding files.

## Tests and checks

```powershell
# Python unit and integration tests
python -m unittest discover -s tests -v

# JavaScript syntax
node --check web\app.js
node --check web\i18n.js

# Every Arabic source literal has an English entry, and i18n.js is current
cd tools\i18n
npm ci
node build.cjs --check
node build.cjs          # only when you changed app.js or en.json
cd ..\..

# Bilingual interface test (Playwright + Microsoft Edge)
pip install playwright
python tests\ui\i18n_ui_test.py
```

The UI test mocks the extension bridge, serves deterministic sample offers from a temporary
store, and checks English and Arabic layouts, persistence across ports, claiming flows, the library,
settings, leftover-Arabic detection and overflow from 430 px to 1320 px. It writes screenshots under
`.work/`. It needs Microsoft Edge and the Python `playwright` package; it does not download a
browser.

As of 2.3.2, the Python suite runs 74 tests and the bilingual UI test runs 220 checks. CI runs the
Python tests, JS syntax, translation check, a build/package smoke test, an extension rebuild and
the Playwright UI test. Counts describe what was executed, not a guarantee that every store website
will behave the same way at every moment.

The extension's Vitest suite is not yet part of CI. Its build and compile pass; at the time of
writing four pre-existing upstream test files fail for reasons unrelated to the Ghanima bridge,
while the affected tests pass (244 checks in the last development run). Fixing that debt and
adding it to CI is tracked in [ROADMAP.md](ROADMAP.md).

## Interface and translations

Arabic is the **source** language of the interface. Visible Arabic text in `web/app.js` must be
wrapped in `tr(...)`; English translations are hand-authored in `tools/i18n/en.json`. Do not edit
`web/i18n.js` by hand — regenerate it:

```powershell
cd tools\i18n
npm ci
node build.cjs --check
node build.cjs
```

Commit the regenerated `web/i18n.js`. `tools/i18n/README.md` explains how HTML fragments, static
text, backend messages and templated messages are translated. The build fails on any unwrapped
Arabic literal or missing English entry, and CI runs the check.

Language names stay in their own script (`العربية`, `English`). Dates use `en-GB` in English and
`ar-IQ-u-nu-latn-ca-gregory` in Arabic. Keep right-to-left and left-to-right layouts tested.

## Bundled claim engine

The claim engine is a modified fork of Free Game Claimer 4.4.0 (GPL-3.0). Its complete source is
in `extension-source/`; `extension/` contains the built extension that ships with the app. The
extension ID is fixed by the manifest `key` in `wxt.config.ts` and by `gh-extension-id` in
`web/index.html`; change both together.

```powershell
cd extension-source
npm ci
npm run compile
npm run build
Remove-Item ..\extension -Recurse -Force
Copy-Item .\dist\chrome-mv3 ..\extension -Recurse
cd ..
```

Build from source, run the checks above, and do not hand-edit files under `extension/`. The
upstream test suite can be explored with `npm test`; see the known CI debt above. When updating the
upstream engine, re-check GPL attribution and the modified-file list in
[docs/legal/THIRD-PARTY-NOTICES.md](legal/THIRD-PARTY-NOTICES.md).

## Packaging a release

Build the executable (PyInstaller is installed into `.builddeps` on first use):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

This creates `Ghanima.exe` and `_internal/` in the project root. Then package the portable ZIP and
checksums:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\release.ps1 -SkipBuild -Version 2.3.2
```

`release.ps1` checks the required inputs, stages the folder, copies the docs and legal files,
excludes `data/`, `__pycache__` and bridge secrets, and writes
`release/Ghanima-2.3.2-win64.zip` and `release/SHA256SUMS.txt`. The ZIP root is a single
`Ghanima-2.3.2-win64/` folder. Use `-Version X.Y.Z` without `-SkipBuild` when you want the script
to rebuild first. Local packaging is unsigned unless you pass a CA-issued certificate with
`-PfxPath`/`-PfxPassword`; public releases are built and optionally signed by the release workflow.

If `python` is not on `PATH`, pass `-PythonExe <path>` to `build.ps1` or set
`GHANIMA_BUILD_PYTHON`.

## Version checklist

Bump all of these together before tagging:

- `ghanima/__init__.py` — `__version__`.
- `version_info.txt` — `filevers`, `prodvers`, `FileVersion`, `ProductVersion`.
- `release.ps1` — the default `-Version`.
- `web/app.js` — the `VERSION` fallback (the served HTML meta tag overrides it at runtime).
- `.github/workflows/release.yml` — the manual-dispatch example tag.
- `.github/ISSUE_TEMPLATE/bug_report.yml` — the version placeholder.
- `README.md` / `README.ar.md` — badges, download names and SHA-256 commands.
- `SECURITY.md`, `docs/SECURITY.ar.md`, `CODE_SIGNING_POLICY.md`, `docs/SIGNPATH.md` — hashes,
  status notes and "last updated" lines where they refer to the current version.
- `CHANGELOG.md` — a new section in English and Arabic.

Then run the tests and checks, build and inspect the ZIP locally, commit, push `main`, wait for CI,
tag `vX.Y.Z`, push the tag, and verify the Release workflow, assets, checksum and unsigned/signed
status. Do not tag before CI is green.

## Code signing and releases

Pushing a `v*` tag (or running the Release workflow manually with an existing tag) starts
`.github/workflows/release.yml`. It rebuilds the extension and executable on a GitHub-hosted
runner, runs checks, prepares the package and publishes the GitHub Release. If SignPath is
configured it submits `Ghanima.exe`, waits for manual approval and publishes only a valid signed
build. Without configuration the release is published and clearly marked **unsigned**.

SignPath Foundation status: the application was submitted on 2026-12-29 and is **pending review**.
Published `v2.3.2` and earlier builds are unsigned. After approval, configure the variables and
secrets listed in [SIGNPATH.md](SIGNPATH.md), then publish a **new** tag — for example `v2.3.3` —
so the signed workflow and metadata restrictions are used. SignPath requires MFA, manual approval
of each signing request and the PE metadata enforced by
`.signpath/artifact-configuration.xml` (`ProductName=Ghanima`, version from the tag).

## Verification status and known limits

- **Automated coverage:** Python unit/integration tests cover sources, store persistence, claim
  ledger states, verification receipts, retries, the health monitor, the controller, the local API
  and the browser engine wrappers. The Playwright UI test exercises the bilingual dashboard with a
  mocked bridge. The real bundled extension loads and scans in Edge; bridge-token rejection and
  the real public IndieGala list were verified during development.
- **Not yet verified end-to-end:** the final claim confirmation on a signed-in GOG or IndieGala
  account (a real claim still needs the maintainer's sign-in and possibly CAPTCHA/2FA). Steam
  offers that are DLC or otherwise outside the engine list show a Claim action but end as
  `not-listed`; that UX gap is a top roadmap item.
- **Stores change:** claiming is browser automation of third-party sites and can break without
  warning. The app records failures honestly; it does not bypass CAPTCHAs, 2FA or store security
  checks.
- **Signing:** SignPath is pending; builds remain unsigned until approval. See the status in
  [CODE_SIGNING_POLICY.md](../CODE_SIGNING_POLICY.md) and [SIGNPATH.md](SIGNPATH.md).

See [ROADMAP.md](ROADMAP.md) for prioritized product and engineering work.
