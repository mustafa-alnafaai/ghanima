# Security policy

**Ghanima 2.4.x** — Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai (Iraq).

> **No software is "unhackable".** This document explains the security design, its real limits
> and how to protect yourself and your accounts. Ghanima does not claim absolute protection.

[العربية](docs/SECURITY.ar.md) · [Privacy](PRIVACY.md) · [Code signing](CODE_SIGNING_POLICY.md)

## Supported versions

| Version | Supported |
|---|---|
| 2.4.x | Yes — current release |
| 2.3.x and older | No — upgrade to 2.4.x |

Security fixes are released on the current minor line. Only the portable release from the
[official GitHub Releases page](https://github.com/mustafa-alnafaai/ghanima/releases) and builds
from this repository's source are supported.

## Reporting a vulnerability

Please **do not open a public issue** for a security vulnerability.

Use GitHub's private **Report a vulnerability** feature in the Security tab of
<https://github.com/mustafa-alnafaai/ghanima> (GitHub Security Advisories), or contact the
maintainer, Mustafa Saad Mutashar Al-Nafaai, privately. Include the version, Windows and Edge
versions, clear
reproduction steps and the impact you believe it has. Do not attach real store cookies, session
data, personal data or passwords to a report.

You can expect an acknowledgement as soon as reasonably possible, a triage of the report, and
credit in the advisory if you want it. Please allow time for a fix before public disclosure.

## Threat model

**What Ghanima protects:**

- Store sign-in sessions (Epic Games, Steam, GOG, IndieGala) in Ghanima's own Edge profile. They
  stay on your PC and are not sent to any server operated by the project.
- The local dashboard from being controlled by other web pages or external commands.
- Store accounts from malicious text or links in offers: only official store domains are opened,
  and a claim is accepted only from the engine's own store list.

**What it does not protect:**

- A compromised Windows account or malware running with your rights. Such software can read
  `data` (including sessions) and the browser profile. Securing the device is your responsibility
  (updates, antivirus, strong password, not running unknown files).
- The stores themselves. They may ask for CAPTCHA/2FA, change their pages or close accounts for
  automation against their terms. Use only an account for which this automation is allowed.
- The current `Ghanima.exe` is **not yet code-signed** (no code-signing certificate has been
  issued at the time of writing). Verify `SHA256SUMS.txt` before running; a SmartScreen warning is
  expected for an unsigned app. SignPath Foundation signing is prepared and will be used after
  approval (see [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md)). `release.ps1` also supports
  signing with a CA-issued certificate via `-PfxPath`/`-PfxPassword` (or
  `GHANIMA_PFX_PATH`/`GHANIMA_PFX_PASSWORD`) with a timestamp and a `Valid` status check. A
  self-signed certificate is not enough for public distribution. Check any copy with
  `Get-AuthenticodeSignature .\Ghanima.exe`.
- Vulnerabilities in Edge or a store's own website.

## Controls in 2.4.0

### 1) Bridge between the dashboard and the engine

- The extension accepts external connections only from `http://127.0.0.1/*` (through
  `externally_connectable`) and rejects any other sender (`forbidden`).
- **Per-run bridge token:** the app generates a random 256-bit token on every run, writes it to the
  internal `extension/bridge-secret.json` before Edge starts, and removes it on a clean exit. The
  extension reads it and requires it for **every** bridge command; without it, or with a wrong
  one, it returns `unauthorized`. The token is passed only to the dashboard page (meta tag) and is
  not written to logs.
- **Rate limiting:** claim/open commands are limited to one every 300 ms (`rate-limited`).
- **Closed command list:** only `ping`, `status`, `configure`, `claimNow`, `claimOffer`,
  `openLogin`, `openStore`. There is no command to read files or run system commands.
- **URL validation:** `openStore`/`openLogin` accept only HTTPS URLs from supported store domains.
  `claimOffer` uses the link only as a key to search the engine's own list (`epicGames`,
  `steamGames`, `gogGames`, `indieGalaGames`); the dashboard (or another local page) cannot command
  a purchase of something that is not in the store's list.

### 2) Local server and interface

- The server listens on `127.0.0.1` only, on a random port, and protects every `/api/` route with
  a random session token (32 bytes) checked in the `X-App-Token` header (requests without it are
  rejected).
- Strict CSP for the interface: `default-src 'self'`, no external or inline scripts,
  `frame-ancestors 'none'`, `base-uri 'none'`, `form-action 'none'`.
- Responses use `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
- Data files are written to disk inside the app folder (or `LOCALAPPDATA\Ghanima`) using a
  temporary file and an atomic replace.
- **Claim ledger APIs (2.3.0):** `/api/claims/attempt`, `/api/claims/result`,
  `/api/claims/verify` and `/api/claims/import` require the same `X-App-Token`; bodies stay limited
  to 64 KiB and JSON objects. States, attempts, verification methods, error codes and imported
  records are validated and length-limited. `verified` is only accepted together with a verification
  method, imported history must carry engine evidence and is matched by normalized store page and
  title, and an import never opens URLs or triggers a claim. Event history is capped at 500 entries
  and titles/messages are truncated and displayed as text (never as markup).
- **Roadmap APIs (2.4.0):** `/api/engine-capabilities`, `/api/update-check`,
  `/api/diagnostics`, `/api/background/hide` and `/api/sessions/clear` require the same
  `X-App-Token` and bounded JSON bodies. Diagnostics contain only the app/Python version, local
  counts, settings, sanitized store health and capability counts; offer titles, URLs, paths,
  tokens and session data are excluded. Session clearing requires `confirm: true`.
- The English dictionary (`web/i18n.js`) is a static local file loaded from the same origin; no
  external translation service or CDN is involved. The language preference is stored only in a
  local cookie and `localStorage`.

### 3) Browser / engine

- The engine is a local (unpacked) extension loaded only from the `extension/` folder next to the
  app, with a fixed ID (`onpijcckkoeakabbacgkcoieomkfaief`) and pinned public key.
- Modern Edge requires **Developer mode** in the profile for unpacked extensions to stay enabled.
  The `ensure_engine.ps1` helper opens Edge **invisibly** with the same profile for a few seconds,
  enables the option through the official `edge://extensions` UI, then closes the browser. No
  DevTools port stays open, and the change applies only to Ghanima's profile (your personal
  profile is untouched). Do not edit the protected secrets in `Secure Preferences` by hand.
- Required extension permissions: Epic Games, Steam, GOG and IndieGala. Other stores (Prime Gaming,
  Fab, etc.) stay **optional and disabled** and are not requested unless you enable them later.
  `notifications` is optional too.
- The extension opens no welcome page and sends no external uninstall URL; both were removed in the
  fork.

### 4) Background mode, notifications and updates

- The optional background host is a hidden Edge/Chrome window loading only `/engine-host.html`
  from the same loopback server. It keeps the bundled extension alive when the visible window is
  closed. The tray icon is native Win32; **Quit** closes only browser processes whose command line
  contains Ghanima's dedicated profile path, then stops the loopback server. Turning background mode
  off closes the hidden host and restores the normal idle shutdown.
- Claim notifications use the browser Notification API (shown as Windows notifications). Content is
  generated locally from the claim ledger; nothing is sent to a notification service.
- **Check for updates** sends one unauthenticated HTTPS request to GitHub's public latest-release
  API only when the user presses the button. No app token or identifier is sent; the result is
  cached in memory for ten minutes. It never downloads or installs anything. Automatic updates stay
  disabled until signed builds exist.
- **Sign out of stores** can only be requested with `confirm: true`; it closes Ghanima's own
  browser processes and deletes cookies, login data, Web Data, session storage, local storage and
  IndexedDB under the dedicated profile. `data/library.json`, settings, preferences and extension
  local settings are preserved.

### 5) Passwords and data

- **Ghanima never asks for or sends your password.** Sign-in happens on the stores' own pages
  inside Edge, and sessions are saved in Ghanima's `data/.browser-profile`.
- `data/library.json` contains no passwords or session tokens.
- Do not share the `data` folder; anyone who opens it can use your signed-in sessions. To revoke
  them, sign out in Ghanima's window or delete the profile (you will need to sign in again).
- The log `data/logs/app.log` may contain local paths and network errors; it is not uploaded
  automatically.
- The app connects to no server of its own; only the official stores (Epic API, Steam, GOG,
  IndieGala; Amazon if Prime is enabled in a later version).

## Recommendations for users

1. Enable 2FA on your store accounts.
2. Download Ghanima only from the official Releases page and verify the published SHA-256.
3. Start Ghanima from the desktop shortcut (it runs `launch.vbs`, which prepares the engine
   safely).
4. Do not share the app folder or `data` with anyone, and do not place a copy on a public network
   share.
5. Keep Windows and Edge updated (browser vulnerabilities are a bigger risk than anything else
   here).
6. If you suspect a leak: sign out of your store accounts in Ghanima's window or use **Sign out of
   stores** in Settings, close Ghanima, delete `data/.browser-profile`, sign in again, and change
   your passwords from a safe device.

## Release integrity

- `release/SHA256SUMS.txt` lists the SHA-256 of the release ZIP, the packed `Ghanima.exe` and the
  CycloneDX SBOM (`Ghanima-<version>-win64.cdx.json`, also inside the ZIP as `SBOM.cdx.json`).
  Verify:

  ```powershell
  Get-FileHash .\Ghanima-2.4.0-win64.zip -Algorithm SHA256
  Get-Content .\SHA256SUMS.txt
  ```

- The **Open File – Security Warning / Unknown Publisher** dialog appears because the exe is
  unsigned, and often because the file came from a download or OneDrive. Use the **Ghanima**
  desktop shortcut rather than running `Ghanima.exe` directly. For downloaded copies, right-click
  the ZIP → Properties → **Unblock** before extracting, or run `install.ps1` (it removes the mark
  automatically); `ensure_engine.ps1` also removes it from the top-level launcher files on every
  start.
- `extension/bridge-secret.json` is a temporary per-run token; it is never published or committed.
  `release.ps1` excludes it and `.gitignore` ignores it.
- `.gitignore` excludes `data/` (library and browser profile), build output, release ZIPs and
  signing material from the repository.
- GitHub Actions builds releases only on GitHub-hosted runners; the SignPath workflow signs only
  the executable built from this repository and waits for manual approval.

## Dependencies

- Application: Python 3.12+ standard library only (no external network libraries).
- Build: PyInstaller (GPL with exceptions) — a build-time tool.
- Extension: Ghanima 4.4.2, a fork of Free Game Claimer 4.4.0 (GPL-3.0), plus npm packages (used
  at build time; the packaged result is an MV3 extension).
- Brand tools: Pillow, numpy, arabic-reshaper and python-bidi (generation time only).
- i18n tools: acorn (parser used at development time to validate translations).
- SBOM: CycloneDX 1.5 generated from the npm lockfile and pinned Python build requirements by
  `tools/make_sbom.py`; development-only packages are marked `build-only`.
- See [THIRD-PARTY-NOTICES.md](docs/legal/THIRD-PARTY-NOTICES.md) and
  [AUTHORS.md](docs/legal/AUTHORS.md).

*Last updated: 2026-12-29 — version 2.4.0.*
