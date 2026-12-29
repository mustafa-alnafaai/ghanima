# سجل التغييرات — Ghanima Changelog

## 2.4.0 — 2026-12-29 (Mustafa Saad Mutashar Al-Nafaai — Iraq)

### English

- **Honest offer capability.** The bundled engine (now 4.4.2) reports complete store lists for all
  four stores. `/api/engine-capabilities` matches offer links/Steam app ids to the engine's list;
  every offer carries `claimable` (true/false/unknown). Unsupported Steam DLC and similar offers
  now show **Manual claim only** with **Open page** instead of a Claim button that ends as
  `not-listed`. `Claim all` ignores them, and a direct backend attempt for a known-unsupported
  offer is rejected with `unsupported_offer`.
- **First-run guide.** A persistent three-step checklist (sign in → scan → claim) shows the actual
  progress, per-step actions, the keep-running/background note, and can be dismissed or restored
  from Settings.
- **Background/tray mode (on by default).** A native Windows tray icon with **Open Ghanima** and
  **Quit Ghanima**, a hidden local engine-host window that keeps the extension alive after the
  visible window is closed, and a Settings **Hide window to system tray** action. Turning background
  mode off closes the host and restores the previous "closing the window stops claiming" behavior.
  The hidden page is served locally at `/engine-host.html` and never exposes the loopback server
  beyond the existing app token.
- **Update check.** Settings now has **Check for updates** and **Open releases page**. The check is
  user-triggered, sends one unauthenticated HTTPS request to GitHub's public latest-release API,
  caches the result for ten minutes, shows up-to-date/update-available/error states, and never
  downloads or installs. Automatic updates remain disabled until signed builds exist.
- **Claim notifications and session sign-out.** Optional browser/Windows notifications fire on
  pending→finished/failed/needs-sign-in transitions and new recent engine claims; clicking one
  opens Activity & history. **Sign out of stores** in Settings closes Ghanima's own browser
  processes, removes cookies, login data and local/session site storage from its dedicated profile,
  keeps the library and settings, and reopens the window. It requires explicit confirmation.
- **Diagnostics.** Copy or download a local, privacy-safe report containing app/Python version,
  counts, settings, sanitized store health and capability counts — no offer titles, URLs, paths,
  sessions or tokens.
- **Accessibility and sorting.** Added a skip link, focus target, stronger focus-visible outlines,
  accessible names for controls, reduced-motion-friendly onboarding/settings, and sort choices for
  offers and the library (ending soonest, newest, biggest discount, name), remembered locally.
- **Engineering quality.** Fixed the four pre-existing upstream Vitest failures (fake-browser
  `onMessageExternal` mock, Ghanima branding expectations, optional store-assets skip, and a real
  `problem-report.yml` template), corrected the extension's issue-report links to Ghanima, and added
  the Vitest suite to CI. Added `tests/test_packaging.py`, `tools/check_links.py`, CI link checks,
  roadmap UI tests, a CycloneDX 1.5 SBOM generator (`tools/make_sbom.py`) produced by `release.ps1`
  and attached as a release asset, and grouped Dependabot updates.
- **Tests run:** 103 Python tests, 220 bilingual UI checks, 50 roadmap UI checks, and the extension
  Vitest suite (111 files pass, 1 optional store-assets file skipped; 3158 tests pass, 3 skipped).
- **Still external:** SignPath Foundation approval (release stays unsigned), real signed-in
  GOG/IndieGala claim verification, and signed automatic updates.

### العربية

- **قدرة استلام صريحة.** المحرك المرفق (الآن 4.4.2) يرسل قوائم كاملة للمتاجر الأربعة. مسار
  `/api/engine-capabilities` يطابق روابط العروض/معرّفات Steam مع قائمة المحرك، وكل عرض يحمل
  `claimable` (true/false/unknown). عروض Steam DLC وغيرها غير المدعومة تعرض الآن **«استلام يدوي
  فقط»** مع **«فتح الصفحة»** بدل زر استلام ينتهي بـ`not-listed`. «استلام الكل» يتجاهلها، وأي محاولة
  استلام مباشرة لعرض غير مدعوم تُرفض بـ`unsupported_offer`.
- **دليل أول تشغيل.** قائمة من ثلاث خطوات (تسجيل الدخول ← الفحص ← الاستلام) تعرض التقدم الفعلي
  وإجراء كل خطوة وملاحظة استمرار التشغيل، ويمكن إخفاؤها أو إرجاعها من الإعدادات.
- **وضع الخلفية/شريط النظام (مفعّل افتراضياً).** أيقونة Windows أصلية فيها **فتح غنيمة** و**خروج**،
  ونافذة محرك مخفية محلية تُبقي الإضافة شغالة بعد إغلاق النافذة الظاهرة، وزر **«إخفاء النافذة إلى
  شريط النظام»** في الإعدادات. إيقاف وضع الخلفية يغلق النافذة المخفية ويعيد سلوك «الإغلاق يوقف
  الاستلام». الصفحة المخفية محلية على `/engine-host.html` ولا تفتح الخادم المحلي خارج توكن التطبيق.
- **فحص التحديثات.** إعدادات جديدة فيها **«فحص التحديثات»** و**«فتح صفحة الإصدارات»**. الفحص عند
  ضغط المستخدم فقط: طلب HTTPS واحد غير مُصادق إلى واجهة إصدارات GitHub العامة، يُخزَّن 10 دقائق،
  ويعرض أحدث/يتوفر تحديث/خطأ، ولا ينزّل أو يثبّت شيئاً. التحديث التلقائي يبقى معطّلاً حتى تتوفر
  إصدارات موقّعة.
- **إشعارات الاستلام وتسجيل الخروج من المتاجر.** إشعارات اختيارية عبر المتصفح/Windows عند انتقال
  الاستلام من انتظار إلى اكتمال/فشل/حاجة لتسجيل الدخول أو عند استلام جديد حديث من المحرك؛ الضغط
  عليها يفتح النشاط والسجل. **تسجيل الخروج من المتاجر** في الإعدادات يغلق عمليات متصفح غنيمة،
  ويحذف ملفات تعريف الارتباط وبيانات الدخول وتخزين المواقع/الجلسات من ملف تعريفها الخاص، ويبقي
  المكتبة والإعدادات، ثم يعيد فتح النافذة. يتطلب تأكيداً صريحاً.
- **التشخيصات.** نسخ أو تنزيل تقرير محلي آمن يحتوي إصدار التطبيق/Python والإحصاءات والإعدادات
  وصحة المتاجر المنقّحة وأعداد القدرات — بدون عناوين العروض أو الروابط أو المسارات أو الجلسات أو
  الرموز.
- **إمكانية الوصول والترتيب.** رابط تخطٍّ، هدف تركيز، حدود تركيز أوضح، أسماء واضحة لعناصر التحكم،
  دعم تقليل الحركة، وترتيب العروض والمكتبة (الأقرب انتهاءً، الأحدث، الأعلى خصماً، الاسم) مع تذكّر
  الاختيار محلياً.
- **جودة الهندسة.** أُصلحت ملفات Vitest الأربعة القديمة الفاشلة (mock لـ`onMessageExternal`،
  توقعات هوية غنيمة، تخطي اختياري لأصول المتجر غير المرفقة، وقالب `problem-report.yml` حقيقي)،
  وصُحّحت روابط الإبلاغ في الإضافة لتشير إلى غنيمة، وأُضيفت مجموعة Vitest إلى CI. أُضيف
  `tests/test_packaging.py` و`tools/check_links.py` وفحص الروابط في CI واختبار واجهة roadmap ومولّد
  SBOM بصيغة CycloneDX 1.5 (`tools/make_sbom.py`) يُنتجه `release.ps1` ويُرفق كأصل إصدار، وتحديثات
  Dependabot مجمّعة.
- **الاختبارات:** 103 اختبار Python، و220 فحص واجهة ثنائي اللغة، و50 فحص واجهة roadmap، ومجموعة
  Vitest للإضافة (111 ملفاً ناجحاً وملف أصول متجر اختياري واحد متخطّى؛ 3158 اختباراً ناجحاً و3
  متخطّاة).
- **ما زال خارجياً:** موافقة SignPath Foundation (الإصدار غير موقّع)، التحقق الحقيقي من استلام
  GOG/IndieGala بعد تسجيل الدخول، والتحديث التلقائي الموقّع.

## 2.3.2 — 2026-12-29 (Mustafa Saad Mutashar Al-Nafaai — Iraq)

### English

- **Repository tidy-up.** Secondary documentation moved out of the root without breaking public
  links: legal notices to `docs/legal/`, contributing/conduct/Arabic security to `docs/`, and brand
  assets and screenshots to `docs/brand/` and `docs/screenshots/`. `release.ps1`, the security and
  contributing docs, GitHub templates and brand tooling were updated for the new paths. The root
  now holds only the app, build scripts, READMEs, license and the three public policies.
- **Concise, user-first READMEs.** English and Arabic READMEs were rewritten from long reference
  pages into a short download/run guide followed by features, stores, privacy, signing and help.
  Build, test and release details moved to [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
- **Product review published.** [docs/ROADMAP.md](docs/ROADMAP.md) records prioritized
  improvements from an ordinary-user and a developer perspective, including first-run onboarding,
  a tray/background mode, an update check, real signed-in claim verification, extension test debt
  and the known Steam DLC "Claim button but not listed" issue. Nothing in the roadmap is claimed as
  implemented.
- **Developer identity confirmed.** The full name **Mustafa Saad Mutashar Al-Nafaai** and country
  **Iraq** now appear in the About card, READMEs, legal files, package metadata, installer
  shortcut description and source headers. The Arabic spelling is **مصطفى سعد متشر النفيعي —
  العراق**. The About card has a separate country row and links to the new legal file paths.
- **No claim-engine or reliability behaviour change.** The bundled extension stays at 4.4.1 and
  all Phase 1 claim-ledger, verification, retry and health features from 2.3.0 remain.
- **UI test reliability:** the bilingual Playwright test now dispatches the two language-switch
  clicks directly, so a background status re-render cannot detach the button mid-click. All 220
  checks pass.
- **Signing status:** the SignPath Foundation application was submitted on 2026-12-29 and is
  pending review; `Ghanima-2.3.2-win64.zip` is **unsigned** until approval. See
  [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md).

### العربية

- **ترتيب المستودع.** نُقلت الوثائق الثانوية خارج الجذر مع إصلاح الروابط: الملفات القانونية إلى
  `docs/legal/`، وملفات المساهمة ومدونة السلوك والأمان العربي إلى `docs/`، وأصول الهوية
  واللقطات إلى `docs/brand/` و`docs/screenshots/`. حُدّثت `release.ps1` ووثائق الأمان
  والمساهمة وقوالب GitHub وأدوات الهوية للمسارات الجديدة. بقي في الجذر التطبيق وسكربتات
  البناء والـREADMEs والرخصة والسياسات العامة الثلاث فقط.
- **READMEs مختصرة وموجّهة للمستخدم.** أُعيدت كتابة النسختين الإنجليزية والعربية من صفحات مرجعية
  طويلة إلى دليل تحميل وتشغيل قصير تليه الميزات والمتاجر والخصوصية والتوقيع والمساعدة. انتقلت
  تفاصيل البناء والاختبار والإصدار إلى [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
- **مراجعة المنتج منشورة.** [docs/ROADMAP.md](docs/ROADMAP.md) يعرض تحسينات مرتّبة بعين المستخدم
  العادي والمطوّر، ومنها تهيئة أول تشغيل، وضع التصغير إلى شريط النظام، فحص التحديثات، التحقق
  الحقيقي من الاستلام بعد تسجيل الدخول، دين اختبارات الإضافة، ومشكلة عروض Steam من نوع DLC
  المعروفة. لا شيء في الخطة يُعدّ منفَّذاً.
- **تأكيد هوية المطوّر.** الاسم الكامل **مصطفى سعد متشر النفيعي** والبلد **العراق** (بالإنجليزية
  Mustafa Saad Mutashar Al-Nafaai — Iraq) ظاهران الآن في بطاقة «حول البرنامج» والـREADMEs
  والملفات القانونية وبيانات النسخة التنفيذية ووصف الاختصار وترويسات الملفات. أُضيف صف مستقل
  للبلد في بطاقة «حول»، وصُحّحت مسارات الملفات القانونية.
- **لا تغيير في محرك الاستلام أو الموثوقية.** تبقى الإضافة المرفقة بإصدار 4.4.1، وكل مزايا
  دفتر الاستلام والتحقق وإعادة المحاولة ومراقبة السلامة من 2.3.0 موجودة.
- **موثوقية اختبار الواجهة:** اختبار Playwright ثنائي اللغة يرسل الآن نقرتَي تبديل اللغة مباشرةً
  إلى الزر، حتى لا يؤدي إعادة رسم الحالة في الخلفية إلى فصل الزر أثناء النقر. جميع الفحوص
  الـ220 ناجحة.
- **حالة التوقيع:** أُرسل طلب مؤسسة SignPath Foundation بتاريخ 2026-12-29 وهو قيد المراجعة؛
  `Ghanima-2.3.2-win64.zip` **غير موقّع** حتى الموافقة. راجع
  [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md).

## 2.3.1 — 2026-12-29 (Mustafa Saad Mutashar Al-Nafaai)

### English

- **Maintenance release: dependency and repository hygiene.** No application code change from
  2.3.0; every Phase 1 reliability feature is included.
- **Dev dependency security:** `node-forge` (transitive dev dependency of the extension build via
  `@devicefarmer/adbkit`) updated 1.4.5 → 1.5.0. It is not part of the built extension. Five
  Dependabot alerts cleared (GHSA-q5xr-2c22-5qfr, GHSA-cr65-7wx4-q5vw, GHSA-v27q-xm59-5w47,
  GHSA-8vcw-c7rf-mfwq, GHSA-4f24-j528-49r3).
- **Build dependency:** removed `pillow==13.0.0` from `requirements-build.txt`; PyInstaller does
  not need it because the icon is already a multi-size `.ico`. GHSA-rr9w-vmjp-9cg9 affects Pillow
  ≤ 13.0.0 and no fixed PyPI release existed at the time of writing. Pillow stays only in
  `tools/requirements-brand.txt` for brand-asset generation (dev tooling, not part of the build or
  runtime).
- **Repository:** Dependabot security updates enabled; open Dependabot alerts 0; secret scanning
  and push protection on; ruleset `Protect main` blocks deletion and force-pushes on `main`
  (normal pushes still allowed); delete head branches on merge, auto-merge and update-branch
  enabled.
- **Release:** `Ghanima-2.3.1-win64.zip` rebuilt from this commit; version bumped to **2.3.1**
  (`ghanima/__init__.py`, `version_info.txt`, `web/app.js`, `release.ps1`, READMEs, SECURITY,
  CODE_SIGNING_POLICY, this changelog). SignPath signing is still pending.

### العربية

- **إصدار صيانة: نظافة الاعتماديات والمستودع.** كود التطبيق ما تغيّر عن 2.3.0؛ وكل مزايا
  الموثوقية في المرحلة الأولى موجودة.
- **أمان اعتماديات التطوير:** `node-forge` (اعتمادية تطوير غير مباشرة لبناء الإضافة عبر
  `@devicefarmer/adbkit`) من 1.4.5 إلى 1.5.0. غير مضمّنة في الإضافة المبنية. انغلقت خمسة تنبيهات
  Dependabot (GHSA-q5xr-2c22-5qfr، GHSA-cr65-7wx4-q5vw، GHSA-v27q-xm59-5w47،
  GHSA-8vcw-c7rf-mfwq، GHSA-4f24-j528-49r3).
- **اعتمادية البناء:** حُذف `pillow==13.0.0` من `requirements-build.txt`؛ PyInstaller ما يحتاجه
  لأن الأيقونة `.ico` جاهزة متعددة الأحجام. GHSA-rr9w-vmjp-9cg9 يصيب Pillow ≤ 13.0.0 وما كانت
  موجودة نسخة مصلّحة على PyPI وقت الكتابة. Pillow يبقى فقط في `tools/requirements-brand.txt`
  لتوليد أصول العلامة (أداة تطوير، مو ضمن البناء ولا التشغيل).
- **المستودع:** تحديثات Dependabot الأمنية مفعّلة، تنبيهات Dependabot المفتوحة 0، وSecret scanning
  وPush protection مفعّلان، وقاعدة `Protect main` تمنع حذف `main` والـforce-push عليه (الدفع
  العادي يبقى مسموحاً)، وحذف الفرع عند الدمج والدمج التلقائي وتحديث الفرع مفعّلة.
- **الإصدار:** `Ghanima-2.3.1-win64.zip` مبني من هذا الالتزام، والإصدار صار **2.3.1** في
  `ghanima/__init__.py` و`version_info.txt` و`web/app.js` و`release.ps1` والـREADMEs وSECURITY
  وCODE_SIGNING_POLICY وهذا السجل. توقيع SignPath لسه معلّقاً.

## 2.3.0 — 2026-12-28 (Mustafa Saad Mutashar Al-Nafaai)

### English

**Phase 1 — Reliability.** Every claim is now tracked, checked and de-duplicated instead of being
assumed successful after a click.

- **Claim ledger and verification.** `library.json` (now schema 2, migrated additively, no data
  removed) keeps a claim record per game with state `pending`, `claimed`, `verified`, `unverified`,
  `failed`, `needs_login` or `manual`, plus attempts, consecutive failures, verification
  `{result, method, checked_at, note}`, last error and `next_retry_at`. A `verified` claim is sticky
  and can never be downgraded; older claimed offers and manual marks are stored as `unverified`
  (never presented as verified).
- **Engine verification receipts.** New claims carry a verification block in `claimHistory`:
  Steam rechecks owned apps (`steam-library`), GOG re-reads `/giveaway/status` after claiming
  (`gog-status`), Epic records the store-page confirmation evidence (`epic-confirmation` — the page
  confirmed the claim, not an independent library lookup), IndieGala records the store API
  acknowledgement (`indiegala-api`). Unknown/empty evidence is `unverified`.
- **Idempotent claim APIs.** New token-protected endpoints `POST /api/claims/attempt`,
  `/api/claims/result`, `/api/claims/verify` and `/api/claims/import`. Attempts are idempotent on
  `attempt_id`; terminal claims cannot be claimed again; an in-flight attempt is not counted twice;
  stale results and `verified` downgrades are rejected. `GET /api/state` now exposes `claims`,
  `events` and `event_seq` (plus `claim` on each offer).
- **Duplicate-claim prevention.** The engine's claim history is imported and matched to offers by
  normalized store page, then platform + title, de-duplicated, with unmatched history kept as
  `engine:<platform>:<hash>` entries. Engine list `claimed` marks cannot clear a terminal claim.
- **Smart retry/backoff.** Python fetchers retry only transient failures (429/5xx, timeouts,
  connection errors, truncated JSON) with capped exponential backoff and jitter, honour `Retry-After`
  (seconds or HTTP-date), and record `attempts`, `retries`, `http_status`, `error_code` and
  `retry_after_s`. Epic and Steam have separate policies. `source_status` gains
  `consecutive_failures`, `total_failures`, `last_failure_at`, `next_retry_at` and the retry fields.
  Failed claims wait for a growing per-store backoff; `needs_login` can be retried immediately
  after sign-in. The extension's `fetchWithRetry` now honours `Retry-After` and adds jitter.
- **Session-expiry handling.** IndieGala `unauthorized`/401/403 now records `indieGalaLoggedIn =
  false` and claim-stage health failures instead of being reported as a generic failure; the
  dashboard shows a `needs sign-in` claim with a sign-in button. Unknown login state stays unknown.
- **Store Health Monitor and Activity & History.** New Activity & History view (Arabic RTL and
  English LTR) with a per-store health card (Epic, Steam, GOG, IndieGala): connected/error, last
  check, last success, response time, consecutive/total failures, attempts/retries, localized error
  and next retry, alongside engine sign-in and check/claim problems. It also lists all claims
  (state chip, attempts, verification method/time/note, localized failure reason, retry countdown,
  retry/sign-in actions), an event timeline (newest first) and summary counters.
- **Per-game operation log.** Append-only, sequence-numbered `events` (latest 500) record claim
  requests, results, verifications, imports and manual marks. Strings are truncated and rendered as
  text.
- **Bundled engine refresh.** The extension bundle is now version **4.4.1**. At startup Ghanima
  fingerprints the bundled engine and, when it changed since the previous run, removes the app
  profile's `Service Worker` script cache before the browser opens. Real upgrade testing showed
  Chromium could keep executing an old cached background worker after an unpacked-engine update —
  even after a manifest version bump — leaving the dashboard on old bridge code. Cookies, passwords
  and store sessions are stored elsewhere and are not touched. The engine's bridge now supports
  `claimOffer` (it had been answering `unknown-action` from the stale worker).
- **Tests.** `tests/test_phase1.py` adds 42 tests for the ledger, idempotency, store adapters, retries,
  health counters, imports, retry/backoff parsing and the new HTTP endpoints; the Playwright UI test
  covers the Activity view in both languages (220 checks). Python suite: 74 tests.
- **Version 2.3.0** in `ghanima/__init__.py`, `version_info.txt`, `web/app.js`, `release.ps1`,
  READMEs and this changelog; release asset `Ghanima-2.3.0-win64.zip`.
- **Still unchanged on purpose:** no AI, no cloud account, no Electron, no plugin downloads; data
  stays local JSON. SignPath signing is still pending the owner's application; 2.3.0 is unsigned
  until then.

### العربية

**المرحلة الأولى — الموثوقية.** كل استلام صار متتبَّعاً ومُتحقَّقاً منه ومحمياً من التكرار، بدل
افتراض النجاح بمجرد الضغط.

- **سجل الاستلام والتحقق:** `library.json` (الآن schema 2، ترقية إضافية بدون حذف بيانات) يحفظ لكل
  لعبة سجلاً بحالة `pending` أو `claimed` أو `verified` أو `unverified` أو `failed` أو
  `needs_login` أو `manual`، مع المحاولات والإخفاقات المتتالية وبيانات التحقق
  `{result, method, checked_at, note}` وآخر خطأ و`next_retry_at`. حالة `verified` ثابتة ولا تُنزل
  أبداً؛ الاستلامات القديمة والتحديد اليدوي تُخزَّن `unverified` (ولا تظهر كمؤكدة).
- **إيصالات تحقق من المحرك:** الاستلامات الجديدة تحمل كتلة تحقق في `claimHistory`: Steam يعيد فحص
  الألعاب المملوكة (`steam-library`)، GOG يعيد قراءة `/giveaway/status` بعد الاستلام
  (`gog-status`)، Epic يسجّل دليل تأكيد صفحة المتجر (`epic-confirmation` — الصفحة أكّدت الاستلام،
  وليس فحصاً مستقلاً للمكتبة)، وIndieGala يسجّل إقرار واجهة المتجر (`indiegala-api`). الدليل
  المجهول أو الفارغ = `unverified`.
- **واجهات استلام قابلة للتكرار بأمان:** مسارات جديدة محمية بالتوكن: `POST /api/claims/attempt`
  و`/api/claims/result` و`/api/claims/verify` و`/api/claims/import`. المحاولة لا تُحسب مرتين بنفس
  `attempt_id`؛ الحالات النهائية ما تنستلم مرة ثانية؛ المحاولة الجارية ما تنحسب مرتين؛ النتائج
  القديمة وتنزيل `verified` مرفوضة. `GET /api/state` صار يعرض `claims` و`events` و`event_seq`
  (و`claim` مع كل عرض).
- **منع الاستلام المكرر:** سجل استلامات المحرك يُستورد ويُطابق مع العروض حسب صفحة المتجر المطبّعة
  ثم المنصة والاسم، ويُزال المكرر، والسجلات غير المطابقة تُحفظ بصيغة `engine:<platform>:<hash>`.
  علامة `claimed` القادمة من قائمة المحرك ما تقدر تمسح استلاماً نهائياً.
- **إعادة محاولة ذكية وتراجع:** جامع البيانات في بايثون يعيد المحاولة فقط عند الأخطاء المؤقتة
  (429/5xx، المهلة، انقطاع الاتصال، JSON مقطوع) بتراجع أُسّي محدود مع تشتيت، ويحترم `Retry-After`
  (ثوانٍ أو تاريخ HTTP)، ويسجّل `attempts` و`retries` و`http_status` و`error_code` و
  `retry_after_s`. لـEpic وSteam سياستان مختلفتان. `source_status` صار يحتوي
  `consecutive_failures` و`total_failures` و`last_failure_at` و`next_retry_at` وحقول الإعادة.
  الاستلام الفاشل ينتظر تراجعاً متزايداً حسب المتجر، و`needs_login` يُعاد فوراً بعد تسجيل الدخول.
  `fetchWithRetry` في الإضافة صار يحترم `Retry-After` ويضيف تشتيتاً.
- **معالجة انتهاء الجلسة:** رد IndieGala `unauthorized`/401/403 صار يسجّل
  `indieGalaLoggedIn = false` وفشل صحة مرحلة الاستلام بدل فشل عام؛ واللوحة تعرض استلاماً بحالة
  «يحتاج تسجيل دخول» مع زر تسجيل الدخول. حالة الدخول المجهولة تبقى مجهولة.
- **مراقب صحة المتاجر وصفحة النشاط والسجل:** صفحة جديدة (عربي RTL وإنجليزي LTR) فيها بطاقة صحة
  لكل متجر (Epic وSteam وGOG وIndieGala): متصل/خطأ، آخر فحص، آخر نجاح، مدة الاستجابة، الإخفاقات
  المتتالية/الإجمالية، المحاولات وإعاداتها، الخطأ المترجم وموعد إعادة المحاولة، مع حالة تسجيل
  الدخول ومشاكل الفحص/الاستلام في المحرك. وتعرض أيضاً كل الاستلامات (شريحة الحالة، المحاولات،
  طريقة التحقق/وقته/ملاحظته، سبب الفشل المترجم، عدّاد الإعادة، أزرار الإعادة/تسجيل الدخول)،
  وخطاً زمنياً للأحداث (الأحدث أولاً) وعدّادات ملخصة.
- **سجل عمليات لكل لعبة:** `events` مُلحقة فقط ومرقّمة تسلسلياً (آخر 500) تسجّل الطلبات والنتائج
  والتحقق والاستيراد والتحديد اليدوي. النصوص تُقصّ وتُعرض كنص.
- **تحديث المحرك المرفق:** حزمة الإضافة صارت بإصدار **4.4.1**. عند التشغيل تبصم غنيمة ملفات المحرك
  المرفق، وإذا تغيّرت عن التشغيل السابق تمسح كاش سكربتات `Service Worker` من ملف تعريف التطبيق
  قبل فتح المتصفح. الاختبار الحقيقي للترقية بيّن أن Chromium قد يبقى يشغّل background worker قديماً
  من الكاش بعد تحديث إضافة غير محزومة — حتى بعد رفع رقم الإصدار — فيضلّ الجسر على كود قديم.
  الكوكيز وكلمات المرور وجلسات المتاجر محفوظة في مكان آخر ولا تُمس. جسر المحرك صار يقبل
  `claimOffer` (كان يرد `unknown-action` بسبب العامل القديم المخزّن).
- **الاختبارات:** `tests/test_phase1.py` يضيف 42 اختباراً للسجل والتكرار الذكي والتراجع وعدّادات
  الصحة والاستيراد ومهايئات المتاجر وتحليل `Retry-After` والواجهات الجديدة؛ واختبار Playwright
  يغطي صفحة النشاط باللغتين (220 فحصاً). مجموع اختبارات بايثون: 74.
- **الإصدار 2.3.0** في `ghanima/__init__.py` و`version_info.txt` و`web/app.js` و`release.ps1`
  والـ READMEs وهذا السجل؛ واسم الحزمة `Ghanima-2.3.0-win64.zip`.
- **بدون تغيير مقصود:** لا AI، لا حساب سحابي، لا Electron، ولا تنزيل إضافات؛ البيانات تبقى JSON
  محلية. توقيع SignPath لسه ينتظر تقديم المالك؛ إصدار 2.3.0 غير موقّع لحينها.

## 2.2.1 — 2026-12-28 (Mustafa Saad Mutashar Al-Nafaai)

### English

- **Maintenance release.** The application code is unchanged from 2.2.0.
- **Desktop / Start Menu shortcut icon fixed for long OneDrive paths.** `install.ps1` copies
  `assets/icon.ico` to `%LOCALAPPDATA%\Ghanima\icons\icon-<hash>.ico` and points the shortcuts
  there; the embedded icon in `Ghanima.exe` was already correct. `uninstall.ps1` removes the
  per-copy icon. This was first shipped in the refreshed 2.2.0 package and is now part of a clean
  2.2.1 release.
- **GitHub Actions updated** to current Node 24 based major releases: `actions/checkout@v7`,
  `actions/setup-python@v7`, `actions/setup-node@v7`, `actions/upload-artifact@v7`,
  `actions/download-artifact@v8`, and `signpath/github-action-submit-signing-request` pinned to
  v3.3 (`f6fab66967157cd0cb21458b70a4dcf0d0c273eb`). This removes the Node 20 deprecation warnings.
- **Repository housekeeping:** the empty Copilot investigation PR #14 was closed with an
  explanation and the stale Dependabot branches were removed. No store sessions, cookies, browser
  profiles, bridge tokens or signing keys are in the repository or release ZIP.
- **Version bumped to 2.2.1** (`ghanima/__init__.py`, `version_info.txt`, `web/app.js`,
  `release.ps1`, READMEs, this changelog). The release asset is `Ghanima-2.2.1-win64.zip`.

### العربية

- **إصدار صيانة:** كود التطبيق نفسه ما تغيّر عن 2.2.0.
- **إصلاح أيقونة اختصار سطح المكتب وStart Menu لمسارات OneDrive الطويلة:** `install.ps1` ينسخ
  `assets/icon.ico` إلى `%LOCALAPPDATA%\Ghanima\icons\icon-<hash>.ico` ويشير الاختصارين إلها،
  وأيقونة `Ghanima.exe` المدمجة كانت سليمة؛ و`uninstall.ps1` يمسح الأيقونة الخاصة بكل نسخة.
  نُشر هذا أولاً في حزمة 2.2.0 المحدّثة، والآن ضمن إصدار 2.2.1 نظيف.
- **تحديث GitHub Actions** لأحدث الإصدارات الرئيسية المبنية على Node 24: `actions/checkout@v7`،
  `actions/setup-python@v7`، `actions/setup-node@v7`، `actions/upload-artifact@v7`،
  `actions/download-artifact@v8`، وإجراء SignPath مثبّت على v3.3
  (`f6fab66967157cd0cb21458b70a4dcf0d0c273eb`). تختفي تحذيرات Node 20.
- **تنظيف المستودع:** أغلق طلب Copilot القديم #14 (بلا تعديلات) مع توضيح، وحُذفت فروع Dependabot
  القديمة. ما في أي جلسات متاجر أو كوكيز أو ملف تعريف متصفح أو توكن جسر أو مفاتيح توقيع في
  المستودع أو حزمة الإصدار.
- **الإصدار 2.2.1** في `ghanima/__init__.py` و`version_info.txt` و`web/app.js` و`release.ps1`
  والـ READMEs وهذا السجل؛ واسم الحزمة `Ghanima-2.2.1-win64.zip`.

## 2.2.0 — 2026-12-28 (Mustafa Saad Mutashar Al-Nafaai)

### English

- **Bilingual Arabic / English interface.** Every view, button, message, tooltip and dialog is
  available in English as well as Arabic. Arabic stays the source language; `web/app.js` wraps
  visible strings in `tr(...)` and `web/i18n.js` holds the generated dictionary and language
  runtime. The English layout mirrors to LTR; the Arabic layout remains RTL. Default store
  descriptions, type labels and store-error messages from the local backend are localised too.
- **Language switch** in the sidebar and in Settings. The first run follows the system language
  (Arabic systems → Arabic, others → English). The choice is saved in `localStorage` and a
  `gh-lang` cookie so it survives the new random local port of the next run. The native language
  names stay in their own script.
- **i18n build tooling** in `tools/i18n/` (acorn AST check + dictionary generator). Every Arabic
  literal in `web/app.js` must be wrapped in `tr()` and have an English entry; CI and the release
  workflow run `node build.cjs --check`.
- **Open-source GitHub preparation.** English README plus an Arabic `README.ar.md`;
  `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `PRIVACY.md`, `CODE_SIGNING_POLICY.md`; English
  `SECURITY.md` with the Arabic `SECURITY.ar.md`; `uninstall.ps1`; issue/PR templates;
  CI (tests, translation check, extension build, bilingual UI test, package smoke test) and
  release workflows; `.gitattributes`.
- **SignPath Foundation integration.** `.signpath/artifact-configuration.xml`,
  `.github/workflows/release.yml` and `docs/SIGNPATH.md`: after approval, tagged releases build
  `Ghanima.exe` from source on GitHub-hosted runners, submit it to SignPath for free code signing,
  wait for manual approval, verify the Authenticode signature and package only the signed exe.
  Without the SignPath configuration the release is still published, clearly marked **unsigned**.
  **Current status: the SignPath Foundation application is prepared but not yet approved; the
  published exe is unsigned until then.** Once signed, Windows will show **SignPath Foundation**
  as the publisher (not the author), which is expected.
- **Verification:** 32 Python unit/integration tests, Node syntax checks, the i18n coverage check
  and a new bilingual Playwright + Edge UI test with 92 checks (English/Arabic views, language
  switch and persistence across ports, smart claim and claim-all through the mocked bridge,
  library, settings, no leftover Arabic in English outside the native language switch, responsive
  430–1320 px, no console errors).
- Version bumped to **2.2.0** everywhere (`ghanima/__init__.py`, `version_info.txt`,
  `web/app.js`, `release.ps1`, README(s)). Release files: `Ghanima-2.2.0-win64.zip` and
  `SHA256SUMS.txt`.
- **Fixed: desktop shortcut showed a generic white icon.** When the app lives under a long path
  (for example a OneDrive Documents workspace), Explorer could not resolve the shortcut's custom
  icon. `install.ps1` now copies `assets/icon.ico` to a short per-copy file under
  `%LOCALAPPDATA%\Ghanima\icons\` and points the shortcuts there; `uninstall.ps1` removes it.
  This is a packaging-script fix; the embedded icon in `Ghanima.exe` was already correct. It was
  first shipped in the refreshed 2.2.0 package and is included in the 2.2.1 release.

### العربية

- **واجهة ثنائية اللغة (عربي/إنجليزي):** كل الشاشات والأزرار والرسائل والتلميحات متاحة
  بالإنجليزية مع اتجاه LTR، والعربية تبقى اللغة المصدر واتجاه RTL. تُترجم أيضاً الأوصاف
  الافتراضية وتسميات الأنواع ورسائل أخطاء المتاجر القادمة من الخلفية المحلية.
- **زر تبديل اللغة** في الشريط الجانبي والإعدادات؛ أول تشغيل يتبع لغة النظام، والاختيار ينحفظ
  في `localStorage` وكوكي `gh-lang` (الكوكي ضروري لأن منفذ الخادم المحلي يتغير كل تشغيل).
- **أدوات بناء الترجمة** في `tools/i18n/`: فحص AST بأن كل نص عربي ملفوف بـ`tr()` وله ترجمة
  إنجليزية، وتوليد `web/i18n.js`. CI وسير الإصدار يشغّلان `node build.cjs --check`.
- **تجهيز GitHub مفتوح المصدر:** README إنجليزي + `README.ar.md`، دليل مساهمة، مدونة سلوك،
  سياسة خصوصية، سياسة توقيع، `SECURITY.md` إنجليزي + `SECURITY.ar.md`، `uninstall.ps1`،
  قوالب issues/PRs، سير عمل CI (اختبارات + فحص ترجمة + بناء الإضافة + اختبار
  الواجهة الثنائي + فحص الحزمة) وسير إصدار، و`.gitattributes`.
- **تكامل SignPath Foundation:** `.signpath/artifact-configuration.xml` و
  `.github/workflows/release.yml` و`docs/SIGNPATH.md`. بعد الموافقة، الإصدارات الموسومة تبني
  `Ghanima.exe` من المصدر على GitHub-hosted runners، ترسله لـ SignPath للتوقيع المجاني، تنتظر
  الموافقة اليدوية، تتحقق من توقيع Authenticode، ثم تحزم الـ exe الموقّع فقط. بدون إعداد
  SignPath ينشر الإصدار **غير موقّع** مع تنبيه واضح. **الحالة الآن: التقديم جاهز ولم تتم
  الموافقة بعد، والـ exe المنشور غير موقّع.** بعد التوقيع سيظهر **SignPath Foundation**
  كناشر (مو اسم المؤلف) وهذا متوقع.
- **الفحص:** 32 اختبار بايثون، فحص صياغة JS، فحص تغطية الترجمة، واختبار واجهة جديد
  (Playwright + Edge) بـ92 فحصاً ثنائي اللغة: العرض بالعربية والإنجليزية، تبديل اللغة وحفظها
  بين المنافذ، «استلم» و«استلام الكل» بمحاكاة الجسر، المكتبة، الإعدادات، خلو الإنجليزية من
  العربية خارج زر اللغة، 430–1320 بكسل، وبلا أخطاء كونسول.
- الإصدار **2.2.0** في كل الملفات، واسم الحزمة `Ghanima-2.2.0-win64.zip`.
- **إصلاح أيقونة الاختصار:** لما يكون التطبيق داخل مسار طويل (مثل مجلد مشروع داخل OneDrive
  Documents) كان ويندوز ما يقدر يقرأ أيقونة الاختصار المخصّصة فتطلع ورقة بيضاء. `install.ps1`
  صار ينسخ `assets/icon.ico` لملف قصير خاص بكل نسخة داخل `%LOCALAPPDATA%\Ghanima\icons\`،
  والاختصارات تشير إله؛ و`uninstall.ps1` يمسحه. هذا إصلاح لسكربتات التثبيت/الحزم فقط؛ أيقونة
  `Ghanima.exe` المدمجة كانت سليمة. نُشر أولاً في حزمة 2.2.0 المحدّثة وهو ضمن إصدار 2.2.1.

## 2.1.0 — 2026-12-28 (Mustafa Saad Mutashar Al-Nafaai)

### هوية
- أيقونة مطوّرة: صندوق الكنز الذهبي مع حرف **G** محفور على الغطاء، خلفية أنظف، حواف أدق.
- شعار عربي/إنجليزي: `brand/wordmark-ar.png`، `brand/wordmark-en.png`،
  `brand/logo-horizontal*.png` / `.svg`، بانر نشر `brand/banner-github.png`،
  دليل هوية `brand/brand-guide.md`.
- بطاقة «حول البرنامج» في الإعدادات + حقوق المؤلف في النسخة التنفيذية (`Ghanima.exe`).

### حقوق
- حقوق النشر: **© 2026 Mustafa Saad Mutashar Al-Nafaai (مصطفى سعد متشر النفيعي)**.
- ملفات `AUTHORS.md`، `NOTICE`، `COPYRIGHT.md`، ترخيص GPL-3.0 محفوظ، ونسبة Free Game
  Claimer باقية كما يجب.
- ترويسات SPDX في الكود الأصلي.

### منصات جديدة
- **GOG** و**IndieGala**: تظهر عروضهما في الرئيسية والمكتبة والفلاتر، مع أزرار
  «استلم» وفتح الصفحة و«استلام الكل»، وربط الحسابات.
- الإضافة: أوامر جسر جديدة `claimOffer` للمتاجر الأربعة، `openStore`/`openLogin` تشمل
  GOG وIndieGala، وتفعيل تلقائي للمتاجر المطلوبة. صلاحيات GOG وIndieGala صارت
  مطلوبة عند التثبيت (بقية المتاجر تبقى اختيارية ومطفأة).
- المكتبة المحلية تستقبل عروض المحرك وتدمجها بأمان دون أن تمسحها فحوصات Epic/Steam.

### أمان
- توكن جسر عشوائي لكل تشغيل داخل `extension/bridge-secret.json` + تحقق أصار/مُصادق
  لجميع أوامر الجسر (بدونه: `unauthorized`).
- تحديد معدل لكل أمر استلام/فتح (300ms)، قائمة أوامر مغلقة، تحقق نطاق صارم للروابط.
- استمرار: الخادم على 127.0.0.1 برمز جلسة، CSP صارمة، لا كلمات مرور محفوظة.
- `SECURITY.md` بنموذج تهديد واضح، وتوصيات للمستخدم، و`SHA256SUMS.txt` للإصدار.
- **تحديث لاحق لنفس الإصدار:** `install.ps1` و`ensure_engine.ps1` يزيلان
  Mark-of-the-Web (علامة «جاي من الإنترنت») تلقائياً؛ `release.ps1` يدعم توقيع
  `Ghanima.exe` بشهادة CA عبر `-PfxPath`/`-PfxPassword` مع Timestamp. الـ exe يبقى
  غير موقّع حتى تُستخدم شهادة، لذلك يظهر Unknown Publisher.

### إصلاحات وتحسينات
- إصلاح «الاستلام التلقائي غير متصل»: وضع المطوّر يُفعّل تلقائياً بملف تعريف غنيمة
  عبر `ensure_engine.ps1` من `launch.vbs` (النسخة المجمّعة) و«engine.py» (المصدر).
- زر «استلم» الذكي لكل لعبة + «استلام الكل (العدد)» + «فتح الصفحة» عبر المحرك.
- تنبيه «ترجمة الصفحة» من Edge لا يظهر (notranslate)، ونافذة 1260×780.
- أداة إصدار `release.ps1` (ZIP محمول + SHA256) ومثبّت اختصارات `install.ps1`.

## 2.0.0 — 2026-12-28
- إعادة تسمية إلى **غنيمة / Ghanima**، أيقونة وهوية جديدة.
- استلام تلقائي عبر إضافة مدمجة (فرع من Free Game Claimer) وجسر محلي.
- إصلاح «افتح للاستلام»/«استلام الكل»/أزرار الاستلام الفردي.

## 1.0.0
- الإصدار الأول (Free Game Claimer): فحص Epic Games وSteam وعرض العروض المجانية.
