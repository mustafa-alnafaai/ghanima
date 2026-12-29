# Ghanima · غنيمة

![Ghanima — automatic free-game claimer](docs/brand/banner-github.png)

**Never miss a free game.** Ghanima automatically claims limited-time free games from Epic Games,
Steam, GOG and IndieGala into your own accounts.

**Developer:** **Mustafa Saad Mutashar Al-Nafaai — Iraq** · [GitHub](https://github.com/mustafa-alnafaai)

[![Version](https://img.shields.io/badge/version-2.4.0-gold.svg)](CHANGELOG.md)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D4.svg)](#stores-and-requirements)
[![Code signing](https://img.shields.io/badge/code%20signing-SignPath%20Foundation%20(pending)-informational.svg)](CODE_SIGNING_POLICY.md)

**English** · [العربية](README.ar.md)

[Download](https://github.com/mustafa-alnafaai/ghanima/releases/latest) ·
[Releases](https://github.com/mustafa-alnafaai/ghanima/releases) ·
[Changelog](CHANGELOG.md) ·
[Privacy](PRIVACY.md) ·
[Security](SECURITY.md) ·
[Code signing policy](CODE_SIGNING_POLICY.md) ·
[Roadmap](docs/ROADMAP.md)

![Ghanima running on Windows](docs/screenshots/connect.png)

## Download and run

> **New here?** Read these five steps; the rest of the page is reference material.

1. Open the [latest release](https://github.com/mustafa-alnafaai/ghanima/releases/latest) and
  download `Ghanima-2.4.0-win64.zip` plus `SHA256SUMS.txt`. The release also attaches
  `Ghanima-2.4.0-win64.cdx.json`, a CycloneDX SBOM (also inside the ZIP as `SBOM.cdx.json`).
2. Check the download before running it:

   ```powershell
   Get-FileHash .\Ghanima-2.4.0-win64.zip -Algorithm SHA256
   Get-Content .\SHA256SUMS.txt
   ```

   The hash must match the ZIP line in `SHA256SUMS.txt`.
3. Extract the ZIP to a normal folder. If Windows marked it as downloaded, right-click the ZIP →
   **Properties** → **Unblock** before extracting.
4. Start Ghanima by double-clicking **`launch.vbs`**. For Desktop and Start Menu shortcuts, run
   `install.ps1` once (right-click → **Run with PowerShell**, or
   `powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1`).
5. Follow the short **three-step guide** on first run: sign in to the stores you use, scan offers,
   then claim. Return to Ghanima after signing in; it detects the session and starts claiming.

**Background mode is on by default.** Ghanima keeps the claim engine in a hidden tray window, so
you can minimise or close the visible window and automatic claiming continues. Use the system-tray
icon to reopen Ghanima, or choose **Quit Ghanima** to stop it completely. You can turn background
mode off in Settings; then closing the Ghanima window stops the local server and claiming. Do not
launch `Ghanima.exe` directly for daily use: `launch.vbs` and the shortcut prepare the bundled claim
engine first. Keep the extracted folder together.

## What it does

Ghanima watches four stores for limited-time giveaways, keeps a local library of every offer it
finds, and claims the free ones for you using your existing store sessions. Everything runs on your
PC in Ghanima's own Microsoft Edge window and browser profile; no Python and no administrator
rights are needed for the portable download.

## Features

- **Automatic claiming** for Epic Games, Steam, GOG and IndieGala, plus **Claim all** and a
  per-offer **Claim** button.
- **Honest capability handling:** offers the engine cannot claim (for example some DLC) show
  **Manual claim only** with an **Open page** button instead of a Claim button that would fail.
- **Honest claim status:** claimed, verified, unverified, failed and needs-sign-in are shown
  separately. A claim is never presented as verified without store-side confirmation.
- **Activity and History**, with per-claim details and retry for things that failed.
- **Store health monitor** so a broken store session or engine is visible instead of silent.
- **Local library** with search, store/status filters, sorting, automatic refresh and countdowns
  for upcoming offers.
- **System-tray background mode:** keep claiming after the window is hidden or closed, reopen the
  window, or quit completely from the tray icon.
- **Optional notifications** for claims that finish, fail or need your attention; click a
  notification to open Activity & history.
- **Settings you can use:** a first-run checklist, an explicit **Check for updates** action
  (release page link; no automatic installation before signed releases exist), and local
  diagnostics you can copy or download without exposing titles, URLs, sessions or tokens.
- **Store session sign-out:** close Ghanima's browser windows, clear its cookies and login data,
  and reopen it while keeping your library. You will need to sign in to stores again.
- **Bilingual Arabic / English** interface with right-to-left and left-to-right layouts.
- **Keyboard and accessibility improvements:** skip link, visible focus rings, labelled controls,
  reduce-motion support and scaling-friendly layouts.
- **Private and portable:** a loopback-only server, no telemetry, no ads, no author-operated
  servers.

![Ghanima English interface](docs/screenshots/english-offers.png)

*The English interface. The Arabic interface is shown above; switch languages at any time from the
sidebar or Settings.*

## Stores and requirements

| Store | Offers | Claiming |
|---|---|---|
| Epic Games Store | Official store API | Bundled claim engine |
| Steam | Steam store search (100% discounts) | Bundled claim engine |
| GOG | Bundled engine list | Bundled claim engine |
| IndieGala | Bundled engine list | Bundled claim engine |

Only offers that drop to **$0** are tracked; permanently free-to-play games are not counted. Epic,
Steam, GOG and IndieGala accounts are yours and stay on your PC. GOG and IndieGala claims require a
signed-in account.

**Requirements:** Windows 10 or 11 (64-bit), Microsoft Edge, an internet connection and store
accounts. Building from source additionally needs Python 3.12+ and Node.js 20+; see
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Privacy

Everything is local: the server listens on `127.0.0.1` only, and there is **no telemetry,
analytics or author-operated server**. `data/library.json` holds offers and settings;
`data/.browser-profile/` holds your store sessions; `data/logs/` holds local logs. **Never share
the `data` folder** — anyone with its browser profile can use your signed-in store sessions.
Notifications are generated locally by your browser, and the update check contacts only GitHub's
public releases API when you press the button; there is no telemetry.
Details: [PRIVACY.md](PRIVACY.md) and the security model in [SECURITY.md](SECURITY.md).

## Code signing and Windows warnings

**Current status:** Ghanima's SignPath Foundation application was submitted on 2026-12-29 and is
**pending review**. Releases are **unsigned until it is approved**, so Windows may show
**Unknown Publisher** or a SmartScreen warning. This is a missing-signature warning, not an
indication that the download is unsafe — still verify the SHA-256 hash above. After approval the
release workflow signs `Ghanima.exe`; Windows will then show **SignPath Foundation** as the
publisher (the certificate belongs to the foundation, not the developer).

Free code signing provided by [SignPath.io](https://signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/). See the full
[Code signing policy](CODE_SIGNING_POLICY.md) and the [SignPath setup guide](docs/SIGNPATH.md).

## If something goes wrong

- **A store asks you to sign in or complete a security check:** finish it in the Ghanima window,
  then return and scan or retry. Ghanima never bypasses CAPTCHAs or 2FA.
- **An offer shows "Manual claim only":** that offer (for example some DLC) is not in the claim
  engine's supported list. Open its page and claim it manually; Ghanima hides the automated Claim
  action instead of letting it fail.
- **The app stopped:** reopen it from the Ghanima shortcut. To keep automatic claiming while you
  are away, leave background mode on; use the tray icon to reopen the window or choose
  **Quit Ghanima** to stop it.
- **No tray icon appears:** some restricted sandboxes or low-integrity folders block Windows tray
  icons. Ghanima detects this, turns background mode off for that run and keeps working in the
  normal windowed mode; move it to a normal local folder if you need tray mode.
- **Engine offline:** offers remain visible; open the store page or mark an offer as claimed
  manually from My Library.
- **Removing Ghanima:** run `uninstall.ps1` for shortcuts. Add `-RemoveData` to also delete local
  data and signed-in sessions. Then delete the extracted folder.

## Help, security and contributing

- **Questions or bugs:** [open an issue](https://github.com/mustafa-alnafaai/ghanima/issues).
- **Security vulnerabilities:** do **not** open a public issue. Use GitHub's private
  **Report a vulnerability** feature; see [SECURITY.md](SECURITY.md) (Arabic:
  [docs/SECURITY.ar.md](docs/SECURITY.ar.md)).
- **Contributing:** read [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) and the
  [Code of Conduct](docs/CODE_OF_CONDUCT.md). For build, test and release steps, see
  [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
- **What comes next:** [docs/ROADMAP.md](docs/ROADMAP.md) lists proposed improvements from both a
  developer and an ordinary-user perspective. Nothing there is implemented until it is released.

## License and credits

**© 2026 Mustafa Saad Mutashar Al-Nafaai — Iraq.** Ghanima is released under the **GNU General
Public License v3.0 (GPL-3.0)**. See [LICENSE](LICENSE), [AUTHORS](docs/legal/AUTHORS.md),
[COPYRIGHT](docs/legal/COPYRIGHT.md), [NOTICE](docs/legal/NOTICE) and
[THIRD-PARTY-NOTICES](docs/legal/THIRD-PARTY-NOTICES.md).

The claim engine is a modified fork of the open-source
[Free Game Claimer](https://github.com/spin311/epic-free-games-claim) v4.4.0 (GPL-3.0). Its
authors keep their copyright; the corresponding source of this fork is in
[`extension-source/`](extension-source/). Ghanima is an independent project and is not affiliated
with or endorsed by Epic Games, Valve/Steam, GOG, IndieGala or the Free Game Claimer authors. The
software is provided **without warranty**.
