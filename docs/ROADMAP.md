# Product and engineering roadmap

**Status:** living plan, not a release promise. As of Ghanima 2.4.0 (2026-12-29), the items under
[Shipped in 2.4.0](#shipped-in-240) are implemented; everything below remains a proposal until it is
released. Dates are deliberately absent; order reflects value and risk, not a commitment.

This document looks at Ghanima from two sides: what an ordinary person notices when they install
it, and what a developer/maintainer should fix before adding more surface area. The guiding rule is
simple: **protect the honest claim status and local-only privacy while reducing friction.**

## Where Ghanima stands now

- Four stores (Epic Games, Steam, GOG, IndieGala), per-offer claiming, Claim all, a local library,
  a claim ledger with verified/unverified/failed/needs-sign-in states, an activity history, a
  store health monitor and smart retries.
- A bilingual Arabic/English interface, a portable Windows build and a local-only server.
- Automated coverage exists (Python tests and a Playwright bilingual UI test), but no real signed-in
  GOG/IndieGala claim has been confirmed end-to-end yet.
- The SignPath Foundation application was submitted on 2026-12-29 and is pending review, so current
  releases are unsigned.
- The former Steam DLC dead-end is fixed in 2.4.0: unsupported offers are marked with an engine
  capability map and show **Manual claim only** instead of a failing Claim button.

## Shipped in 2.4.0

- Offer capability handling in adapters/store (per-offer `claimable`), server-side rejection of
  known-unsupported attempts, and a manual-only card/activity UI.
- Three-step first-run guide, persistent dismissal and a Settings action to show it again.
- Optional background/tray mode with a native Windows tray icon, a hidden local engine-host
  window, reopen/quit actions and a Settings hide-to-tray button.
- Explicit **Check for updates** (GitHub Releases only; no download/install) and a versioned
  read-only result.
- Optional browser/Windows notifications for claim completion and attention needed, with click to
  open Activity & history.
- **Sign out of stores** from Settings: closes Ghanima's browser profile processes, clears cookies,
  login data and site storage, keeps the library/settings, then reopens the window.
- Keyboard/focus improvements (skip link, stronger focus rings, labelled controls), accessible-name
  test coverage and sortable offer/library lists with remembered sort choice.
- Extension Vitest debt fixed and the suite added to CI; packaging regression tests; Markdown link
  checker in CI; CycloneDX SBOM inside the release ZIP, as a separate asset, and in SHA256SUMS;
  grouped Dependabot configuration for GitHub Actions, pip and npm.
- New tests: Python 103 tests, 220 bilingual UI checks, 50 roadmap UI checks, extension 3158 tests
  passed (3 skipped optional store-assets tests).

**Still open:** SignPath approval and the first signed release; a real signed-in GOG/IndieGala
claim confirmation; signed automatic updates; a normal installer after signing; and the P2–P3
product ideas below (watch list/ratings, library import, backup/restore, local API).

## The five things to do first

1. **Get the first signed release out** after SignPath responds, and make the publisher check part
   of the release notes. This is an external dependency, not a coding task.
2. **Verify one real claim per signed-in store** (starting with IndieGala and GOG) and document the
   result honestly. Never close this item on mocked evidence alone.
3. ~~**Stop offering Claim on offers the engine cannot claim.**~~ Done in 2.4.0.
4. ~~**Improve first-run guidance**~~ Done in 2.4.0.
5. ~~**Make updates visible**~~ Done as an explicit check in 2.4.0; automatic installation still
   waits for signed builds.

## Through an ordinary user's eyes

| # | What they feel today | What to add or change | Priority |
|---|---|---|---|
| 1 | "I pressed Claim and it failed; why was the button there?" | Hide or relabel Claim when the engine does not support the offer. Show "Not claimable automatically — open in store". A capability field per offer makes this honest. | P0 |
| 2 | "I logged in, but I don't know if it worked." | Onboarding checklist: stores signed in / available offers / first claim. Per-store state with one clear action. Do not use technical wording such as bridge or engine. | P0 |
| 3 | "I closed the window and it stopped." | Explain "keep one window open" during first run, and offer a **minimise to tray** mode with an explicit Quit. Keep the idle-shutdown rule only for the no-window case. | P0 |
| 4 | "How do I know I have the newest version?" | A Settings row: current version, latest released version, changelog and download link. Network check must be explicit, short and privacy-respecting (no identifiers). | P0 |
| 5 | "There is an error and I don't understand it." | Human message first, technical detail second, action button third. Add a **Copy diagnostics** button that strips cookies, tokens, paths and account names. | P0 |
| 6 | "Windows warns me before running it." | Clear signing status in the app and release notes, SHA-256 help, and a signed release once SignPath approves. Do not tell people to disable SmartScreen. | P0 |
| 7 | "Installing takes several steps." | Keep `launch.vbs` simple; make `install.ps1` discoverable; after signing, consider a normal setup program with a folder choice and shortcuts. Avoid an unsigned installer executable. | P1 |
| 8 | "How do I sign out or remove a store session?" | Buttons in Settings: sign out of all stores, clear Ghanima's browser profile, with an explicit warning about what is deleted. This is safer than asking people to delete `data/` by hand. | P1 |
| 9 | "I want to know when a claim finishes." | Optional Windows notifications for "claimed", "needs your attention" and "failed", with a link back to the activity row. Off or controllable by the user. | P1 |
| 10 | "I only care about a few games." | Watch list / favourites for upcoming offers and a "notify me" marker. No account or cloud sync. | P2 |
| 11 | "The list is getting long." | Sort by end date/discount, hide ended offers, compact/card view, remembered filters. | P1 |
| 12 | "Arabic and English should feel equally finished." | Native review of every new Arabic string, RTL screenshots for each view, consistent date/number formats. Keep both languages in every UI test. | Continuous |
| 13 | "I use a keyboard / screen reader / high scaling." | Accessibility pass: focus order, labels, visible focus, contrast, 125–200% scaling, reduce-motion behaviour, no colour-only status. | P1 |
| 14 | "I want my data on another PC." | Optional backup/restore of the library and settings **without** store sessions; explain that sign-in has to be repeated. | P3 |

## Through a developer's eyes

### Correctness and trust

- **Offer capability model.** `sources.py`/adapters should mark whether the engine can claim an
  offer, not let the UI infer it. Offer cards and `Claim all` must skip unsupported offers with an
  explanatory label. Test with current Steam DLC cases. **Done in 2.4.0** via
  `adapters.claim_capability`, persisted engine capability keys, `claimable` on every offer and a
  server-side `unsupported_offer` rejection.
- **Verification receipts.** Keep the Phase 1 ledger rules: a claim is `verified` only with a store
  method and evidence. Add a manual test matrix for Epic, Steam, GOG and IndieGala with signed-in and
  signed-out states, CAPTCHA/2FA interruption and network loss. Record what was actually observed.
- **Retry safety.** Retries must be idempotent from the UI's perspective: no duplicate claims and
  no downgrade of `verified`. Cover retry after an uncertain network response.
- **Update safety.** Do not build an auto-updater before signed releases exist. When auto-update is
  considered, verify the signature and checksum, use HTTPS, sign update metadata, keep a manual
  download fallback and never replace a running executable.
- **Fail closed on secrets.** Continue to exclude `data/`, bridge secrets, certificates and keys
  from packages. A parity test should assert the release ZIP does not contain them.

### Engineering quality

- **CI debt in the extension.** **Done in 2.4.0:** the fake-browser bridge mock and Ghanima
  branding expectations were fixed, the optional store-assets suite is skipped with a documented
  reason, and the full Vitest suite (3158 passed, 3 skipped) runs in CI. Keep the fork's attribution
  and modified-file list current.
- **Packaging regression tests.** **Done in 2.4.0:** `tests/test_packaging.py` parses the
  `release.ps1` allowlist and checks docs/policies/assets, ignore rules and SBOM requirements; the
  CI package smoke test also validates the packaged docs and SBOM.
- **Documentation link check.** **Done in 2.4.0:** `tools/check_links.py` runs in CI and fails on
  broken relative Markdown/HTML links.
- **Dependency updates.** Dependabot security updates are on; consider a small, reviewed schedule
  for version updates, grouped by ecosystem. A basic SBOM attached to each release would make the
  dependency surface auditable.
- **Diagnostics.** Replace ad-hoc error text with stable error codes plus human strings. A local
  diagnostics export should redact tokens, cookies, user paths and store identifiers by default.
- **Logging and rotation.** Cap log size, avoid writing sensitive URLs or tokens, and expose the
  log folder from Settings (already partly present).
- **Test depth for the bridge.** The UI test mocks the extension. Add contract tests for every
  bridge command, including malformed/partial responses and timeouts, and keep testing the real
  extension's token rejection in Edge.
- **Performance.** Synthetic benchmark for 1,000+ offers and long histories; measure scan latency,
  UI rendering and disk growth. Avoid blocking the local server while a store is slow.
- **Accessibility automation.** Add automated axe-like checks where practical, but combine them
  with manual keyboard and screen-reader passes; automated checks do not prove accessibility.
- **Security posture.** Keep CodeQL and secret scanning enabled. Revisit the unavailable
  non-provider secret-scanning patterns and validity checks later; they do not block releases.
  Review extension permissions each time upstream changes.

### Architecture boundaries worth preserving

- The server stays bound to loopback and requires the per-run token. Do not add a remote control
  endpoint.
- The browser profile is the trust boundary for store sessions. Never sync it or copy it into
  backups/diagnostics without explicit, informed action.
- Store adapters should stay small and testable. Any remote code or remote adapter loading is out
  of scope; a local, reviewed adapter registry would be safer if extensibility is ever needed.
- Do not bypass store CAPTCHA, 2FA or rate limits. A "needs you" outcome is a legitimate result.
- The Rust core plan in [V2-RUST.md](V2-RUST.md) is a separate long-term option, not a prerequisite
  for these improvements.

## Phased proposal

### P0 — release readiness (do first)

- SignPath approval and the first signed release (external dependency); update status docs and
  release notes when it happens.
- Real signed-in claim verification and a documented manual acceptance matrix.
- Offer capability handling so unsupported Steam offers never look claimable.
- First-run sign-in checklist and a clear "keep a window open" explanation.
- Settings: version, "Check for updates" link to Releases, and a sanitised diagnostics export.
- Extension test triage; packaging and Markdown link checks in CI.

### P1 — everyday quality (next)

- Optional tray/background mode and claim notifications.
- Store sign-out / reset-profile controls, backup/restore of settings only.
- Accessibility and performance passes; better sorting/filtering and empty states.
- A normal installer after code signing is available; keep the portable ZIP.
- Release SBOM, grouped dependency updates and a documented security review cadence.

### P2 — gaming intelligence (later)

- Watch list, favourites and "notify me when it becomes free" using local data.
- Ratings and review summaries with a clear source label and cached results; prefer official
  APIs/providers, never present scraped content as neutral truth.
- Remaining-time emphasis, calendar export and richer offer filters.
- Optional Windows notifications that deep-link to a specific offer or claim.

### P3 — unified library and evolution (longer term)

- Fetch owned libraries where official APIs allow it, show duplicates across stores, advanced
  search and local statistics. Respect each store's terms and rate limits.
- Optional encrypted backup/restore across devices, without store sessions by default.
- A documented local API for power users if a concrete use case appears.
- Automatic updates only after signed builds exist, with signature verification and rollback safety.

## Non-goals and product principles

- No telemetry, analytics, advertising or cloud account for core features.
- No storing store passwords; Ghanima uses the user's own browser session.
- No fake "verified" claims, inflated success counts or hidden failures.
- No bypassing CAPTCHAs, 2FA, regional restrictions or store security checks.
- No auto-installing unsigned updates, and no asking users to disable Windows security.
- No feature that requires exporting the browser profile or session cookies.

## How priorities are judged

1. Does it prevent a confusing/failed claim or loss of user trust?
2. Does it protect accounts, sessions and local data?
3. Does it reduce steps for a first-time user?
4. Does it improve daily use for someone with many offers?
5. Is it cheap to maintain, test and explain in both languages?

Because Ghanima has no telemetry, prioritisation uses GitHub issues, sanitised local diagnostics
and maintainer testing rather than user tracking. Any future quality metric must remain local or
explicitly opt-in, and must never collect store credentials or browsing history.
