## Summary

<!-- What does this change and why? -->

## Type of change

- [ ] Bug fix
- [ ] Feature / UI / translation
- [ ] Documentation / build / CI
- [ ] Security hardening

## How it was tested

<!-- Commands run and results (tests, node --check, tools/i18n/build.cjs --check, tests/ui/i18n_ui_test.py). Attach a screenshot for visual changes. -->

## Checklist

- [ ] I read `docs/CONTRIBUTING.md` and follow the Code of Conduct.
- [ ] My contribution is licensed under GPL-3.0 and preserves upstream notices.
- [ ] Python tests and JS syntax checks pass.
- [ ] `node build.cjs --check` passes in `tools/i18n` for translation/UI changes, and `web/i18n.js` is regenerated and committed.
- [ ] English mode has no leftover Arabic outside the native language switch.
- [ ] `extension/` and `extension-source/` stay in sync if the engine changed.
- [ ] No passwords, tokens, `data/`, `extension/bridge-secret.json`, signing keys, build output or release ZIPs are included.
- [ ] No security control (bridge token, rate limit, URL validation, CSP, local-only server) was weakened without prior discussion.
