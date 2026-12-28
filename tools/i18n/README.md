# Ghanima i18n tools

Development-only scripts that keep the Arabic source interface and its English translation in
sync. Arabic is the **source language**: `web/app.js` contains the Arabic text wrapped in
`tr("...")`, and `web/i18n.js` carries the runtime plus the English dictionary. The UI never calls
an online translation service.

## Files

| File | Purpose |
|---|---|
| `en.json` | Hand-authored translations: trimmed Arabic segment → English. Also contains extra keys for static `index.html` text, backend messages, data-level strings and templated `tr()` messages. |
| `build.cjs` | Validates that every Arabic string literal in `web/app.js` is wrapped in `tr()` and has an English translation; generates `web/i18n.js`. |
| `apply.cjs` | One-time AST migration helper that wrapped the original Arabic literals in `tr(...)`. The current `web/app.js` is already migrated; useful as documentation or for re-running on an older copy. |
| `package.json` / `package-lock.json` | The single build-time dependency is [acorn](https://github.com/acornjs/acorn). |

`web/i18n.js` is generated; commit it after regenerating. Do not edit it by hand.

## Usage

```powershell
cd tools/i18n
npm ci
node build.cjs --check      # validate only; exits 1 on missing translations or outdated i18n.js
node build.cjs              # regenerate ../../web/i18n.js
node build.cjs --missing-out missing.json   # additionally write missing keys (development)
```

Node.js 20+ is required. The CI workflow and the release workflow run `node build.cjs --check`.

## How a translation is produced

1. `web/app.js` is parsed with acorn. Every string literal containing Arabic must be the first
   argument of a `tr(...)` call; otherwise the build fails and names the unwrapped literal.
   - The three replacement strings inside `normalize()` (`.replace(/[...]/g, "ا")` etc.), which are
     search normalisation data, are skipped.
   - Object property keys are skipped.
2. A literal without `<`/`>` is looked up whole: the trimmed text is the key in `en.json`; the
   original leading/trailing whitespace is re-applied around the English translation. **Do not
   put leading or trailing spaces in a translation value** — spaces come from the source literal.
   This also matters when a sentence is assembled from fragments (`tr("… ") + value + tr("…")`).
3. A literal with HTML is split into tags, text chunks and double-quoted attribute values. Each
   Arabic chunk or attribute value is looked up in `en.json`, then the entire translated literal is
   stored in the dictionary. This is why `en.json` contains entries such as
   `"title=\"المطور\""` values or button text segments rather than only whole sentences.
4. Every key in `en.json` that is not a whole JS literal is copied into the dictionary as-is.
   That is how static `index.html` text, backend messages, data-level strings (type labels, default
   descriptions, store errors) and `tr("…{title}…", { title })` templates are translated. A few
   dynamic backend messages with numbers are matched by pattern in `web/app.js`
   (`localizeServerError`).
5. Values are trimmed when the dictionary is built; `tr()` in the browser first tries the exact
   string, then the trimmed string (re-applying surrounding whitespace).

## Adding or changing UI text

1. Change the Arabic text in `web/app.js`; wrap visible strings in `tr("...")`.
2. Add the trimmed Arabic key and English value to `en.json` (or update the existing entry).
3. Run `node build.cjs --check`, fix everything it reports, run `node build.cjs`, then
   `node --check ../../web/app.js ../../web/i18n.js`.
4. Run the bilingual UI test from the repository root:
   `python tests\ui\i18n_ui_test.py` (requires `pip install playwright` and Microsoft Edge).
5. The native language button label "العربية" is intentionally kept in Arabic in English mode;
   every other Arabic string must be translated.

Dynamic helpers (`relativeTime`, `offerCount`, `pagesPhrase`, `durationText`, `deadlineLabel`,
`libraryWhenText`, the claim toast and so on) have explicit `IS_EN` branches rather than being
assembled word-for-word, because English and Arabic plural rules and word order differ. Keep that
pattern. Dates use the `en-GB` locale in English and `ar-IQ-u-nu-latn-ca-gregory` in Arabic.

## Extras in `en.json`

- **Static page text:** e.g. `القائمة`, `الرئيسية`, `مكتبتي`, `التنقل الرئيسي`, the brand tagline
  and the sidebar note; `applyStaticTranslations()` walks the DOM at start-up.
- **Backend messages:** settings/validation errors, store status errors, default offer descriptions
  and type labels. Display sites pass backend data through `tr()`/`localizeData()` and store errors
  through `localizeServerError()`.
- **Templated messages:** `«{title}» مو بقائمة المحرك حالياً…` and `«{title}» مستلمة من قبل ✓`;
  `tr()` replaces `{name}` placeholders when the second argument is supplied. Do not add spaces
  around placeholders that are not in the rendered sentence.

If you add a new language, the simplest starting point is a second dictionary object in the
generated file and a corresponding `tr()`; the current runtime intentionally supports `ar` and
`en` only.

## Why a cookie is used

The local app server chooses a random loopback port on every run. `localStorage` is scoped to the
origin including the port, so it would forget the language on the next run. The chosen language is
therefore stored both in `localStorage` and in a `gh-lang` cookie, which is scoped to the host
(`127.0.0.1`) and survives a new port. `web/i18n.js` reads both before the page paints and sets
`<html lang dir>` immediately.
