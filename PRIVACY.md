# Privacy policy

**Ghanima 2.4.x** — effective 2026-12-29
Maintainer: **Mustafa Saad Mutashar Al-Nafaai** — <https://github.com/mustafa-alnafaai>

This policy describes what Ghanima does with information on your device and on the network. It
applies to the desktop application, its bundled browser engine and the project's GitHub
repository. It does not cover the stores' own websites: when you visit or sign in to Epic Games,
Steam, GOG or IndieGala, their privacy policies apply.

## The short version

**Ghanima has no accounts, no telemetry, no analytics, no ads and no servers operated by the
author.** The app runs on your PC, keeps its data on your PC, and talks directly to the stores'
official sites to list offers and perform the claims you ask for. The author does not receive your
library, your sessions, your store activity or any usage statistics.

## Information stored locally on your device

| Location | Information | Why |
|---|---|---|
| `data/library.json` | Offers discovered from the stores (titles, links, prices, dates, images links, status, source), your claim marks and app settings (refresh, background mode, notifications, onboarding) | To show your offers and library after restarts |
| `data/.browser-profile/` | Ghanima's private Microsoft Edge profile: store cookies and sign-in sessions, browser cache and preferences | To list offers and claim free games using the store session you created by signing in yourself |
| `data/logs/app.log` | Local run log: timestamps, source status, error messages and local paths | Troubleshooting |
| `data/runtime.json` | Current local port and per-run session token | Lets the dashboard window connect to the local server |
| Cookie `gh-lang` and `localStorage` key `gh-lang` | Your interface language (`ar` or `en`) | To remember your language choice |
| `localStorage` keys `gh-sort-offers`, `gh-sort-library` | Only your chosen list sort order (for example ending soonest) | To remember your sorting choice |

- **Passwords are never requested from you by Ghanima and are never stored by it.** Sign-in takes
  place on the stores' own pages inside Ghanima's Edge window. The stores may save their own
  session cookie in Ghanima's profile; that is how auto-claim works.
- The browser profile and store sessions **never leave your device** through Ghanima. Do not share
  the `data` folder.
- The local web server used by the dashboard listens only on `127.0.0.1`, uses a fresh random
  session token for every run, and serves only the bundled interface files.

## Network connections

Ghanima connects to the stores' official sites and services, for example:

- Epic Games Store and its official API;
- Steam Store pages/search;
- GOG and IndieGala pages that the bundled engine reads;
- Amazon, only in a future version and only if you enable Prime Gaming;
- GitHub's public releases API, only when you press **Check for updates** in Settings. That request
  carries no app token or personal identifier; it is not an automatic background check.

The purpose is limited to discovering free offers, reading your own claim status and performing
the claims you request. Ghanima does **not** contact any analytics service, advertising network,
crash reporter, automatic update server or other server operated by the author. There is no
automatic telemetry, background update check or usage reporting of any kind.

**Notifications:** claim notifications are generated locally by your browser (and shown as Windows
notifications when you allow them). They are not sent to a push service or to the author. Turning
them off in Settings stops them.

**Diagnostics:** the copy/download diagnostics action builds a local JSON report (app and Python
version, local counts, settings, sanitized store health and capability counts). It contains no
offer titles, URLs, paths, tokens or session data and is never uploaded automatically. It is shared
only if you choose to paste or attach it to a report.

**Background mode:** the hidden engine-host window loads only a local Ghanima page; the tray icon
is a native Windows icon. Neither sends data anywhere.

The bundled browser engine runs as a local unpacked extension. Its bridge accepts commands only
from `http://127.0.0.1/*` (the local dashboard) and requires a random token generated for the
current run. It does not send your browsing history to the author or to any third party beyond
the stores involved in a claim.

When you download a release or open this repository, GitHub (a Microsoft company) processes your
visit under [GitHub's privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
That is outside the app. The SignPath Foundation code-signing process happens during builds: it
receives the build artifact and repository metadata, not your personal app data.

## Data sharing and disclosure

The author does not sell, rent, trade or share personal data — the author does not receive it in
the first place. Data is disclosed only:

- to the stores when the app opens their pages or you ask it to claim an offer, as part of using
  their services under their policies;
- if you choose to include logs, screenshots or other data in a public GitHub issue or
  discussion (that content is public);
- if required by applicable law, for data that the author actually holds (normally none).

## Your choices and controls

- **Delete local data:** close Ghanima, then delete the `data` folder, or run
  `powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1 -RemoveData`.
- **Sign out:** use **Sign out of stores** in Settings. It closes Ghanima's own browser windows,
  removes cookies, login data and local/session site storage from its profile, keeps your library
  and settings, and reopens the window (you will need to sign in again). You can also sign out of
  stores individually in Ghanima's Edge window, or delete `data/.browser-profile`.
- **Language preference:** switch language in the interface to overwrite the stored value, or
  clear the site data/cookie for `127.0.0.1` and `localStorage`.
- **Stop using the app:** run `uninstall.ps1` to remove shortcuts and delete the extracted app
  folder. Nothing is left on any server controlled by the author.
- **Search/filter history** is not sent anywhere; filters are held in memory for the current page
  and reset when the window reloads. Only the sort choice is remembered locally.

## Security

Local data can contain valid store sessions. Anyone with access to your Windows account or to a
copy of the `data` folder may be able to use them. Enable 2FA on your store accounts, keep the
device and Edge updated, do not share the `data` folder, and verify release checksums. See
[SECURITY.md](SECURITY.md) for the threat model and reporting instructions.

## Children

Ghanima is a general-purpose utility and is not directed at children under the age required to
consent to online services in their country. It does not knowingly collect personal information
from anyone.

## Changes to this policy

Changes will be committed to this repository with a new effective date and listed in the project
history. Material changes will be mentioned in the release notes.

## Contact

Questions about this policy can be opened as a non-sensitive issue in the
[GitHub repository](https://github.com/mustafa-alnafaai/ghanima/issues). For security matters,
please use GitHub's private vulnerability reporting instead of a public issue (see
[SECURITY.md](SECURITY.md)).
