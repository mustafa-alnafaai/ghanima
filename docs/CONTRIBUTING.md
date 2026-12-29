# Contributing to Ghanima

Thank you for considering a contribution! Ghanima is a small, local-first Windows app that claims
free game giveaways. Bug reports, store/UI fixes, documentation and translations are welcome.

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). By submitting a
contribution you agree that it is licensed under **GPL-3.0** (the project's licence). You keep
your copyright on your contribution; no CLA is required.

## Before you start

- Open an issue (or comment on an existing one) for anything larger than a tiny fix, so the design
  can be discussed first.
- **Never** report a security vulnerability in a public issue. Use GitHub's private
  **Report a vulnerability** in the Security tab, or contact the maintainer privately. See
[SECURITY.md](../SECURITY.md).
- Do not include real session cookies, account data, screenshots exposing personal info, tokens
  or the `data/` folder in issues or pull requests.
- Store automation can break when a store changes its page. A bug report with the store name,
  what you expected, what happened and the app version helps a lot.

## Development setup

Requirements: Windows 10/11 x64, Microsoft Edge, Python 3.12+ and Node.js 20+. Playwright is
needed only for the UI test.

```powershell
git clone https://github.com/mustafa-alnafaai/ghanima.git
cd ghanima
python -m unittest discover -s tests -v
python app.py
```

- Run the app from source with `python app.py` (it prepares the engine profile and opens its own
  Edge window).
- Build `Ghanima.exe` with `powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1`.
- The portable package: `powershell -NoProfile -ExecutionPolicy Bypass -File .\release.ps1`.
  Use `-SkipBuild` to reuse an existing build.

### Bundled extension

The claim engine's source is in [`extension-source/`](../extension-source/) (WXT + TypeScript, forked
from Free Game Claimer 4.4.0 under GPL-3.0). After changing it:

```powershell
cd extension-source
npm ci
npm run compile
npm run build
Remove-Item ..\extension -Recurse -Force
Copy-Item .\dist\chrome-mv3 ..\extension -Recurse
```

- The extension ID is fixed by the manifest `key` in `wxt.config.ts` and must stay in sync with
  `gh-extension-id` in `web/index.html`.
- Keep the bridge security properties: only `http://127.0.0.1/*` may connect, every command
  requires the per-run token, only the closed command list is allowed, store hosts are validated,
  and claim/open actions are rate-limited.
- The fork's source and the built `extension/` folder must correspond. If you change the built
  extension without changing the source, explain why in the PR (for example, rebuilding the
  unchanged source).
- Do not add analytics, telemetry, remote code loading, new host permissions for stores that are
  not exposed in the UI, or removal of the bridge token checks.

## Translations and the bilingual interface

Arabic is the **source language** of the UI. English is a dictionary lookup.

1. Add or change the Arabic text in `web/app.js` and wrap visible strings in `tr("...")`. HTML
   literals are wrapped as a whole; the build script splits them into text and attribute segments.
2. Add the English translation for every new segment (trimmed Arabic text) to
[`tools/i18n/en.json`](../tools/i18n/en.json). Do not add leading/trailing spaces to the value:
   the library re-applies the whitespace from the Arabic source literal.
3. Regenerate and verify:

   ```powershell
   cd tools/i18n
   npm ci
   node build.cjs --check
   node build.cjs
   cd ..\..
   node --check web\app.js
   node --check web\i18n.js
   ```

4. Commit `web/i18n.js` together with `web/app.js` and `tools/i18n/en.json`. CI runs
   `node build.cjs --check` and fails on missing translations or outdated `i18n.js`.
5. Do not wrap the three search-normalization replacement strings inside `normalize()` in
   `tr(...)` (the build script skips `.replace(/regex/, "…")` arguments). Strings that are
   compared as data (store keys, CSS classes, HTML attributes used by code) must not be
   translated either.
6. Add any static `index.html` text or backend message you introduce to `en.json` as an extra
   key and translate it where shown. English mode must not show Arabic text outside the native
   language button ("العربية") and the brand assets.
7. Use the language switch pattern (`data-lang="ar"` / `data-lang="en"`); do not store the
   language anywhere except the existing `localStorage` + `gh-lang` cookie mechanism.
8. Keep the layout usable in both directions. English LTR overrides live at the end of
   `web/styles.css`; check both languages at 430 px, 820 px and 1320 px.

Developer explanation of the tooling: [tools/i18n/README.md](../tools/i18n/README.md).

## Tests

```powershell
python -m unittest discover -s tests -v
node --check web\app.js
node --check web\i18n.js
cd tools\i18n; npm ci; node build.cjs --check; cd ..\..
python -m pip install playwright
python tests\ui\i18n_ui_test.py
python tests\ui\roadmap_ui_test.py

cd extension-source
npm ci
npm test
```

The UI test starts a real local server and a temporary `Store`, mocks only the extension bridge in
the browser, and drives Microsoft Edge. It uses no external network. Please run it after UI or i18n
changes and attach the result (and a screenshot for visual changes). Do not commit generated
screenshots from the test under `.work/`.

## Pull request checklist

- [ ] The change is focused and the commit message explains *why*.
- [ ] Python tests pass; JS syntax checks and the translation check pass.
- [ ] The UI test passes for both languages if the interface changed.
- [ ] No `data/`, `extension/bridge-secret.json`, `.pfx`, `.env`, build output (`_internal`, exe
      for source PRs), release ZIPs or `node_modules` are committed.
- [ ] No new secrets, tokens or personal paths in the diff.
- [ ] For extension changes, `extension/` and `extension-source/` stay in sync and the source is
      still GPL-3.0 with upstream notices preserved.
- [ ] For a release: the version is bumped consistently (`ghanima/__init__.py`,
      `version_info.txt`, `web/app.js` fallback, README/CHANGELOG, release file name) and the
      `release.yml` tag matches it.
- [ ] No change weakens the bridge token, rate limits, URL validation, CSP or the local-only
      server without a clear security discussion first.

## Release checklist (maintainer)

1. Bump the version in `ghanima/__init__.py`, `version_info.txt`, the `VERSION` fallback in
   `web/app.js`, `release.ps1` default, README(s) and `CHANGELOG.md`.
2. Run the Python, translation, packaging/link checks, both UI tests and the extension Vitest suite.
   Rebuild the extension only if its source changed.
3. Rebuild the exe and the portable ZIP (`release.ps1`), verify the checksums and the generated
   SBOM. The release must not contain `data/`, bridge secrets or signing material.
4. If SignPath is not yet approved, publish the release clearly marked **unsigned**. If it is
   approved, push an annotated tag `vX.Y.Z` and approve the SignPath request when SignPath emails
   the maintainer. Wait for the workflow to verify the signature; do not publish a pre-built local
   unsigned exe as signed.
5. Update `CODE_SIGNING_POLICY.md` signing status and the README badge if the signing status
   changes.

## Questions

Open a GitHub issue for general questions. For security reports use the private
advisory channel. Thank you for helping make Ghanima better!
