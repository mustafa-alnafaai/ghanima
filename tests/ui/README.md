# Bilingual interface test

`i18n_ui_test.py` drives Ghanima's real web interface in **Microsoft Edge** through
[Playwright](https://playwright.dev/python/) for Python. It starts a real local Ghanima server on
a random `127.0.0.1` port with a temporary data folder and deterministic sample offers (no
network access), mocks only the browser-extension bridge inside the page, and checks both
languages.

## Requirements

- Windows with Microsoft Edge installed;
- Python 3.12+ with the `playwright` package:

  ```powershell
  python -m pip install playwright
  ```

  No `playwright install` browser download is needed: the test uses the installed Edge
  executable (or the `msedge` channel).

## Run

From the repository root:

```powershell
python tests\ui\i18n_ui_test.py
```

The script prints `PASS:` lines and ends with `UI_I18N_OK` on success. On failure it prints
`UI_I18N_FAILED` and a traceback. Screenshots are written to a temporary directory; set
`GHANIMA_UI_SHOTS` to choose one.

Optional environment variables:

| Variable | Use |
|---|---|
| `GHANIMA_EDGE` | Full path to `msedge.exe` |
| `GHANIMA_EDGE_CHANNEL=msedge` | Use Playwright's installed Edge channel (used by CI) |
| `GHANIMA_UI_SHOTS=<dir>` | Save screenshots there |
| `GHANIMA_PLAYWRIGHT_PATH=<dir>` | Add a directory to `sys.path` for Playwright dependencies |

## What it checks

- English default for an `en-US` browser, LTR direction, title, navigation, hero, cards, backend
  Arabic default type labels/descriptions translated, upcoming section, store accounts, scan
  status.
- Claiming one offer with the mocked bridge: English start/success toasts, card becomes
  *Auto-claimed*, open-page button remains.
- Claim all: English progress (*Claiming offer 1 of 3*, *This continues in the background*),
  *Everything is claimed* status, all cards auto-claimed, multi-claim toast.
- My Library and Settings in English, language buttons and native language labels.
- No Arabic text or attributes left in English mode outside the native language button
  (`.lang-switch`) — the Arabic language name is intentionally shown in Arabic.
- Switching to Arabic in Settings: `html[lang=ar][dir=rtl]`, title, brand, navigation, hero,
  `localStorage` and `gh-lang` cookie; the active language button.
- Language persistence across new random local ports (cookie is host-scoped) both from Arabic to
  English and back; a fresh port has no `localStorage` yet.
- Arabic default for an `ar-IQ` browser, four offers and Arabic labels.
- No horizontal overflow at 1100 px, 820 px and 430 px in both languages, and no uncaught page or
  console errors.

The test creates and removes its own temporary data folders and servers. It does not open the
user's real Ghanima data or launch the installed app.
