# سجل التغييرات — Ghanima Changelog

## 2.2.0 — 2026-12-28 (Mustafa S.AL-Nafaai)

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
  This is a packaging-script fix; the embedded icon in `Ghanima.exe` was already correct and the
  app version stays 2.2.0.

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
  `Ghanima.exe` المدمجة كانت سليمة والإصدار يبقى 2.2.0.

## 2.1.0 — 2026-12-28 (Mustafa S.AL-Nafaai)

### هوية
- أيقونة مطوّرة: صندوق الكنز الذهبي مع حرف **G** محفور على الغطاء، خلفية أنظف، حواف أدق.
- شعار عربي/إنجليزي: `brand/wordmark-ar.png`، `brand/wordmark-en.png`،
  `brand/logo-horizontal*.png` / `.svg`، بانر نشر `brand/banner-github.png`،
  دليل هوية `brand/brand-guide.md`.
- بطاقة «حول البرنامج» في الإعدادات + حقوق المؤلف في النسخة التنفيذية (`Ghanima.exe`).

### حقوق
- حقوق النشر: **© 2026 Mustafa S.AL-Nafaai (مصطفى سعد النافعي)**.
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
