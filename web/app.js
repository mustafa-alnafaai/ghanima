// Ghanima - automatic free-game claimer.
// Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
(function () {
  "use strict";

  // ------------------------------------------------------------------ constants
  const META = (name) => {
    const node = document.querySelector('meta[name="' + name + '"]');
    return node ? node.content : "";
  };
  const TOKEN = META("gh-token");
  const VERSION = META("gh-version") || "2.4.0";
  const EXTENSION_ID = META("gh-extension-id");
  const BRIDGE_TOKEN = META("gh-bridge-token");

  // ------------------------------------------------------------------ language
  // Arabic stays the source language: every UI literal is written in Arabic and
  // passed through tr(). In English mode tr() looks the text up in the
  // dictionary generated into web/i18n.js. i18n.js has already chosen the
  // language and set <html lang dir> before this file runs.
  const LANG = (function () {
    var chosen = window.GHANIMA_LANG;
    if (chosen !== "ar" && chosen !== "en") {
      try {
        var saved = window.localStorage.getItem("gh-lang");
        if (saved === "ar" || saved === "en") chosen = saved;
      } catch (err) {}
    }
    if (chosen !== "ar" && chosen !== "en") {
      var nav = String(navigator.language || "ar").toLowerCase();
      chosen = nav.indexOf("ar") === 0 ? "ar" : "en";
    }
    return chosen;
  })();
  const IS_EN = LANG === "en";

  function tr(text, vars) {
    var out = text;
    if (IS_EN) {
      var dict = (window.GHANIMA_I18N && window.GHANIMA_I18N.en) || {};
      if (Object.prototype.hasOwnProperty.call(dict, text)) {
        out = dict[text];
      } else {
        var trimmed = String(text).trim();
        if (trimmed && Object.prototype.hasOwnProperty.call(dict, trimmed)) {
          out = String(text).replace(trimmed, dict[trimmed]);
        }
      }
    }
    if (vars) {
      out = String(out).replace(/\{(\w+)\}/g, function (match, key) {
        return vars[key] !== undefined && vars[key] !== null ? vars[key] : match;
      });
    }
    return out;
  }

  // Store data (titles, descriptions, type labels) may contain Arabic defaults
  // produced by the local backend; the same dictionary translates them.
  function localizeData(value) {
    return value == null || value === "" ? value : tr(String(value));
  }

  // Store status errors can carry a numeric HTTP code inside an Arabic
  // sentence; translate exact known messages through the dictionary and handle
  // the code pattern here.
  function localizeServerError(value) {
    if (!value) return "";
    var text = String(value);
    if (!IS_EN) return text;
    var mapped = tr(text);
    if (mapped !== text) return mapped;
    var match = text.match(/^المتجر رد بخطأ \((.+)\)$/);
    if (match) return "The store returned an error (" + match[1] + ")";
    return text;
  }

  function joinAnd(list) {
    return (Array.isArray(list) ? list : []).join(IS_EN ? " and " : tr(" و"));
  }

  const SOURCE_NAMES = { epic: "Epic Games", steam: "Steam", gog: "GOG", indiegala: "IndieGala" };
  const SOURCE_ORDER = ["epic", "steam", "gog", "indiegala"];
  const RELEASES_URL = "https://github.com/mustafa-alnafaai/ghanima/releases";
  const STORE_LOGOS = { epic: "E", steam: "ST", gog: "G", indiegala: "IG" };
  const RECORD_PLATFORM_KEYS = { "Epic Games": "epic", Steam: "steam", GOG: "gog", IndieGala: "indiegala" };
  const TYPE_LABELS = {
    game: tr("لعبة"),
    bundle: tr("حزمة"),
    dlc: tr("إضافة"),
    addon: tr("إضافة"),
    music: tr("موسيقى"),
    demo: tr("تجربة"),
    video: tr("فيديو"),
    series: tr("سلسلة"),
    episode: tr("حلقة"),
    mod: tr("تعديل"),
    other: tr("عرض"),
  };
  const TYPE_FILTER_CATEGORIES = { game: "game", bundle: "game", dlc: "dlc", addon: "dlc", music: "dlc" };
  const REFRESH_OPTIONS = [
    [15, tr("كل 15 دقيقة")],
    [30, tr("كل 30 دقيقة")],
    [60, tr("كل ساعة")],
    [120, tr("كل ساعتين")],
    [0, tr("يدوي فقط")],
  ];
  const STATUS_LABELS = {
    available: tr("متاحة الآن"),
    claimed: tr("تم الاستلام"),
    ended: tr("انتهى العرض"),
    upcoming: tr("قريباً"),
  };
  const CLAIM_ERROR_COPY = {
    "signed-out": tr("الحساب مو مسجّل دخول في المتجر."),
    "store-off": tr("استلام هذا المتجر مو مفعّل داخل المحرك."),
    "not-listed": tr("العرض مو موجود بقائمة المتجر حالياً. جرّب «استلام الكل» أو افتح صفحة العرض."),
    "not-started": tr("هذا العرض لسه ما بدأ."),
    unavailable: tr("هذا العرض مو متاح بمنطقتك."),
    "invalid-link": tr("رابط العرض غير صالح."),
    "store-failed": tr("تعذر تحديث قائمة المتجر. جرّب مرة ثانية."),
    "unknown-platform": tr("هذا المتجر غير مدعوم للاستلام التلقائي."),
  };
  const PLATFORM_NAMES = {
    epic: "Epic Games",
    steam: "Steam",
    gog: "GOG",
    indiegala: "IndieGala",
    fab: "Fab",
    prime: "Prime Gaming",
  };
  const CLAIM_TERMINAL_STATES = { claimed: true, verified: true, unverified: true, manual: true };
  // State labels for the claim ledger. "claimed" means the store accepted the
  // claim; only "verified" is independently confirmed ownership.
  const CLAIM_STATE_LABELS = {
    pending: tr("جاري الاستلام..."),
    claimed: tr("تم الاستلام"),
    verified: tr("مؤكدة"),
    unverified: tr("مستلمة — غير مؤكدة"),
    failed: tr("فشل الاستلام"),
    needs_login: tr("تحتاج تسجيل دخول"),
    manual: tr("معلّمة يدوياً"),
  };
  const CLAIM_STATE_CLASSES = {
    pending: "claim-pending",
    claimed: "claim-claimed",
    verified: "claim-verified",
    unverified: "claim-unverified",
    failed: "claim-failed",
    needs_login: "claim-needs-login",
    manual: "claim-manual",
  };
  // Why a claim stopped or failed. The code is looked up first; the backend or
  // engine message is only a fallback because it may arrive in either language.
  const CLAIM_FAILURE_COPY = Object.assign({}, CLAIM_ERROR_COPY, {
    network: tr("تعذر الاتصال بالمتجر."),
    timeout: tr("المتجر تأخر في الرد."),
    "rate-limited": tr("المتجر يطلب الانتظار قليلاً (حد الطلبات)."),
    rate_limited: tr("المتجر يطلب الانتظار قليلاً (حد الطلبات)."),
    http_429: tr("المتجر يطلب الانتظار قليلاً (حد الطلبات)."),
    changed: tr("صفحة المتجر تغيّرت والمحرك يحتاج تحديثاً."),
    captcha: tr("المتجر يطلب تحققاً أمنياً (CAPTCHA)."),
    action: tr("المتجر يطلب خطوة منك لإكمال الاستلام."),
    unfinished: tr("الاستلام ما اكتمل داخل المتجر."),
    "not-free": tr("العرض ما عاد مجانياً."),
    notFree: tr("العرض ما عاد مجانياً."),
    needs_login: tr("الحساب مو مسجّل دخول في المتجر."),
    busy: tr("المحرك كان مشغولاً بعملية استلام ثانية."),
    unconfirmed: tr("ما وصل تأكيد من المتجر خلال الوقت المتوقع."),
    engine_only: tr("عروض هذا المتجر تجي من المحرك"),
    "offer-ended": tr("انتهى العرض قبل الاستلام."),
    "engine-confirmed": tr("المحرك أكد الاستلام."),
    "engine-already": tr("المحرك يقول إن العرض مستلم من قبل."),
    engine_list: tr("المحرك يعرضها كمستلمة."),
    claim_failed: tr("تعذر إكمال الاستلام."),
    http_server: tr("المتجر رد بخطأ في الخادم."),
    http_client: tr("المتجر رفض الطلب."),
    invalid_response: tr("رد المتجر غير مفهوم."),
    unknown_error: tr("صار خطأ غير متوقع من المتجر."),
    unexpected_error: tr("صار خطأ غير متوقع من المتجر."),
  });
  const CLAIM_FAILURE_SHORT = {
    network: tr("تعذر الاتصال"),
    timeout: tr("انتهت المهلة"),
    "rate-limited": tr("حد الطلبات"),
    rate_limited: tr("حد الطلبات"),
    http_429: tr("حد الطلبات"),
    changed: tr("تغيّرت الصفحة"),
    captcha: tr("تحقق مطلوب"),
    action: tr("خطوة مطلوبة"),
    unfinished: tr("ما اكتمل"),
    "not-free": tr("العرض تغيّر"),
    notFree: tr("العرض تغيّر"),
    "offer-ended": tr("انتهى العرض"),
    "signed-out": tr("تسجيل الدخول مطلوب"),
    needs_login: tr("تسجيل الدخول مطلوب"),
    "store-off": tr("المتجر غير مفعّل"),
    "not-listed": tr("مو بقائمة المحرك"),
    "not-started": tr("العرض ما بدأ"),
    unavailable: tr("مو متاح بمنطقتك"),
    "invalid-link": tr("رابط غير صالح"),
    "store-failed": tr("تعذر تحديث المتجر"),
    "unknown-platform": tr("متجر غير مدعوم"),
    busy: tr("المحرك مشغول"),
    unconfirmed: tr("بدون تأكيد"),
    claim_failed: tr("تعذر الاستلام"),
  };
  const VERIFICATION_METHOD_LABELS = {
    "engine-history": tr("سجل المحرك"),
    "engine-list": tr("قائمة المحرك"),
    "library-check": tr("فحص المكتبة"),
    "steam-library": tr("مكتبة Steam"),
    "gog-status": tr("حالة GOG"),
    "epic-confirmation": tr("تأكيد Epic"),
    "epic-in-library": tr("مكتبة Epic"),
    "indiegala-api": tr("واجهة IndieGala"),
    unknown: tr("غير معروفة"),
  };

  const ICON_PATHS = {
    refresh:
      '<path d="M20.5 8A9 9 0 0 0 5 5.6L3 8"/><path d="M3 3v5h5"/><path d="M3.5 16A9 9 0 0 0 19 18.4l2-2.4"/><path d="M21 21v-5h-5"/>',
    sparkles:
      '<path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z"/>',
    external:
      '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    check: '<path d="m20 6-11 11-5-5"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.2-3.2"/>',
    close: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    gift:
      '<path d="M20 12v9H4v-9"/><path d="M2 7h20v5H2z"/><path d="M12 7v14"/><path d="M12 7H7.5a2.5 2.5 0 0 1 0-5C11 2 12 7 12 7Z"/><path d="M12 7h4.5a2.5 2.5 0 0 0 0-5C13 2 12 7 12 7Z"/>',
    gamepad:
      '<path d="M6 11h4"/><path d="M8 9v4"/><path d="M15 12h.01"/><path d="M18 10h.01"/><path d="M7 6h10a5 5 0 0 1 4.5 7.1l-1.3 3.2a2.6 2.6 0 0 1-4.4.8L14.5 16h-5l-1.3 1.1a2.6 2.6 0 0 1-4.4-.8l-1.3-3.2A5 5 0 0 1 7 6Z"/>',
    tag:
      '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L2 12V2h10l8.6 8.6a2 2 0 0 1 0 2.8Z"/><circle cx="7.5" cy="7.5" r="1.2"/>',
    layers:
      '<path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    shield:
      '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/>',
    folder:
      '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
    globe:
      '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a15 15 0 0 1 0 18a15 15 0 0 1 0-18Z"/>',
    sliders:
      '<path d="M4 6h10"/><path d="M18 6h2"/><circle cx="16" cy="6" r="2"/><path d="M4 12h2"/><path d="M10 12h10"/><circle cx="8" cy="12" r="2"/><path d="M4 18h7"/><path d="M15 18h5"/><circle cx="13" cy="18" r="2"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>',
    alert:
      '<path d="M12 9v4"/><path d="M12 17h.01"/><path d="M10.3 3.9 2.4 17.5A2 2 0 0 0 4.1 20.5h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/>',
    bolt: '<path d="m13 2-8 12h7l-1 8 8-12h-7l1-8Z"/>',
    login:
      '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><path d="m10 17 5-5-5-5"/><path d="M15 12H3"/>',
    hourglass:
      '<path d="M6 2h12"/><path d="M6 22h12"/><path d="M7 2v4a5 5 0 0 0 10 0V2"/><path d="M7 22v-4a5 5 0 0 1 10 0v4"/>',
    chevron: '<path d="m6 9 6 6 6-6"/>',
    bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Z"/><path d="M10 21h4"/>',
    download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
  };

  function icon(name, extraClass) {
    const cls = extraClass ? ' class="' + extraClass + '"' : "";
    return (
      '<svg' +
      cls +
      ' viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      (ICON_PATHS[name] || "") +
      "</svg>"
    );
  }

  const HERO_SVG =
    '<svg viewBox="0 0 240 190" fill="none" aria-hidden="true">' +
    "<defs>" +
    '<radialGradient id="ghHeroGlow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#35e0a1" stop-opacity=".34"/><stop offset="1" stop-color="#35e0a1" stop-opacity="0"/></radialGradient>' +
    '<linearGradient id="ghHeroPad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2d5170"/><stop offset="1" stop-color="#10273e"/></linearGradient>' +
    '<linearGradient id="ghHeroTag" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffe493"/><stop offset="1" stop-color="#ffb544"/></linearGradient>' +
    '<filter id="ghHeroShadow" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="12" stdDeviation="10" flood-color="#000" flood-opacity=".35"/></filter>' +
    "</defs>" +
    '<circle cx="128" cy="96" r="92" fill="url(#ghHeroGlow)"/>' +
    '<circle cx="198" cy="84" r="70" stroke="rgba(112,197,255,.15)" stroke-width="1"/>' +
    '<circle cx="194" cy="88" r="50" stroke="rgba(53,224,161,.13)" stroke-width="1"/>' +
    '<g transform="translate(12 86) rotate(-9)" filter="url(#ghHeroShadow)">' +
    '<path d="M42 6h48c15 0 25 10 29 25l9 34c4 17-9 28-23 23-7-3-13-9-19-16H34c-6 7-12 13-19 16-14 5-27-6-23-23l9-34C5 16 15 6 30 6h12Z" fill="url(#ghHeroPad)" stroke="rgba(180,214,246,.28)" stroke-width="1.5"/>' +
    '<rect x="33" y="25" width="8" height="28" rx="4" fill="#c5dcf2" opacity=".82"/>' +
    '<rect x="23" y="35" width="28" height="8" rx="4" fill="#c5dcf2" opacity=".82"/>' +
    '<circle cx="88" cy="32" r="5.5" fill="#ffca6b"/>' +
    '<circle cx="102" cy="45" r="5.5" fill="#70c5ff"/>' +
    '<circle cx="78" cy="47" r="4" fill="rgba(197,220,242,.5)"/>' +
    '<circle cx="108" cy="61" r="4" fill="rgba(197,220,242,.5)"/>' +
    "</g>" +
    '<g transform="rotate(-7 166 62)" filter="url(#ghHeroShadow)">' +
    '<path d="M136 22h66a20 20 0 0 1 20 20v34a20 20 0 0 1-20 20h-66L92 66a9 9 0 0 1 0-14l44-30Z" fill="url(#ghHeroTag)"/>' +
    '<circle cx="119" cy="59" r="6" fill="#4a2c00" opacity=".72"/>' +
    '<text x="173" y="78" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="52" font-weight="800" fill="#2b1a02">$0</text>' +
    '<path d="M139 33h52" stroke="rgba(255,255,255,.5)" stroke-width="3" stroke-linecap="round"/>' +
    "</g>" +
    '<path d="m42 28 3.2 8.2L53.5 39l-8.3 2.8L42 50l-2.8-8.2L31 39l8.2-2.8L42 28Z" fill="#ffd16a" opacity=".92"/>' +
    '<circle cx="214" cy="148" r="4" fill="#70c5ff" opacity=".65"/>' +
    '<circle cx="25" cy="110" r="3" fill="#ffca6b" opacity=".6"/>' +
    '<path d="M207 33v10M202 38h10" stroke="#68f2c3" stroke-width="2" stroke-linecap="round" opacity=".7"/>' +
    "</svg>";

  // ------------------------------------------------------------------ state
  const state = {
    view: "offers",
    offers: [],
    upcoming: [],
    settings: {
      auto_refresh_minutes: 30,
      auto_open_new: false,
      background_mode: true,
      notify_claims: false,
      onboarding_dismissed: false,
    },
    last_scan: null,
    last_attempt: null,
    source_status: {},
    claims: {},
    events: [],
    event_seq: 0,
    data_dir: "",
    booting: true,
    loaded: false,
    connected: true,
    connectionError: "",
    scanning: false,
    heartbeatFailures: 0,
    lastRefreshAttempt: 0,
    liveSignature: "",
    filters: {
      query: "",
      type: "all",
      libraryStatus: "all",
      stores: new Set(SOURCE_ORDER),
      claimStore: "all",
      claimState: "all",
      eventLimit: 40,
      offerSort: "ending",
      librarySort: "status",
    },
  };

  let timersStarted = false;
  let autoRefreshTimer = null;
  let bootInFlight = false;
  const DEFAULT_SETTINGS = {
    auto_refresh_minutes: 30,
    auto_open_new: false,
    background_mode: true,
    notify_claims: false,
    onboarding_dismissed: false,
  };
  const updateUi = { busy: false, result: null };
  const notificationUi = { historyKeys: null, healthKeys: null };
  const bridge = {
    available: false,
    checked: false,
    status: null,
    error: null,
    failures: 0,
    polling: false,
    timer: null,
    uiSignature: "",
    autoClaimedIds: new Set(),
    seenClaims: null,
    lastLogin: { epic: null, steam: null, gog: null, indiegala: null },
    configured: false,
    stores: null,
    initialTriggerDone: false,
    pendingAutoTrigger: false,
    triggerInFlight: false,
    pendingStart: false,
    claimRequestedAt: 0,
    pendingClaims: new Map(),
    importedKeys: null,
    importing: false,
    importRetryAt: 0,
  };

  // ------------------------------------------------------------------ formatting / helpers
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function safeImage(url) {
    return typeof url === "string" && /^https:\/\//i.test(url) ? url : "";
  }

  function safeLink(url) {
    const value = typeof url === "string" ? url.trim() : "";
    return /^https?:\/\//i.test(value) ? value : "";
  }

  function formatMoney(value) {
    const n = Number(value);
    return Number.isFinite(n) ? "$" + n.toFixed(2) : "";
  }

  const dateFormatter = (function () {
    try {
      return new Intl.DateTimeFormat(IS_EN ? "en-GB" : "ar-IQ-u-nu-latn-ca-gregory", {
        dateStyle: "medium",
        timeStyle: "short",
      });
    } catch (err) {
      return null;
    }
  })();

  function formatDateTime(value) {
    const t = typeof value === "number" ? value : Date.parse(value || "");
    if (!Number.isFinite(t)) return "";
    try {
      return dateFormatter ? dateFormatter.format(new Date(t)) : new Date(t).toLocaleString();
    } catch (err) {
      return new Date(t).toLocaleString();
    }
  }

  function relativeTime(value) {
    const t = Date.parse(value || "");
    if (!Number.isFinite(t)) return "—";
    const minutes = Math.max(0, Math.floor((Date.now() - t) / 60000));
    if (IS_EN) {
      if (minutes < 1) return "just now";
      if (minutes < 60) return minutes === 1 ? "a minute ago" : minutes + " minutes ago";
      const hours = Math.floor(minutes / 60);
      if (hours < 24) return hours === 1 ? "an hour ago" : hours + " hours ago";
      const days = Math.floor(hours / 24);
      if (days === 1) return "yesterday";
      if (days < 30) return days + " days ago";
      return formatDateTime(t);
    }
    if (minutes < 1) return tr("الآن");
    if (minutes < 60) {
      if (minutes === 1) return tr("قبل دقيقة");
      if (minutes === 2) return tr("قبل دقيقتين");
      return tr("قبل ") + (minutes <= 10 ? minutes + tr(" دقائق") : minutes + tr(" دقيقة"));
    }
    const hours = Math.floor(minutes / 60);
    if (hours < 24) {
      if (hours === 1) return tr("قبل ساعة");
      if (hours === 2) return tr("قبل ساعتين");
      return tr("قبل ") + (hours <= 10 ? hours + tr(" ساعات") : hours + tr(" ساعة"));
    }
    const days = Math.floor(hours / 24);
    if (days === 1) return tr("أمس");
    if (days < 30) return tr("قبل ") + (days <= 10 ? days + tr(" أيام") : days + tr(" يوم"));
    return formatDateTime(t);
  }

  function countPhrase(count, one, two, few, many) {
    const n = Number(count) || 0;
    if (n === 1) return one;
    if (n === 2) return two;
    if (n >= 3 && n <= 10) return n + " " + few;
    return n + " " + many;
  }

  function offerCount(n) {
    if (IS_EN) return (Number(n) || 0) === 1 ? "1 offer" : (Number(n) || 0) + " offers";
    return countPhrase(n, tr("عرض"), tr("عرضين"), tr("عروض"), tr("عرضاً"));
  }

  function pagesPhrase(n) {
    const count = Number(n) || 0;
    if (IS_EN) return count === 1 ? "1 claim page" : count + " claim pages";
    if (count === 1) return tr("صفحة استلام واحدة");
    if (count === 2) return tr("صفحتين للاستلام");
    if (count >= 3 && count <= 10) return count + tr(" صفحات استلام");
    return count + tr(" صفحة استلام");
  }

  function savedOffersPhrase(n) {
    const count = Number(n) || 0;
    if (IS_EN) return "You have " + count + " saved offer" + (count === 1 ? "" : "s");
    if (count === 1) return tr("عندك عرض واحد محفوظ");
    if (count === 2) return tr("عندك عرضان محفوظان");
    if (count >= 3 && count <= 10) return tr("عندك ") + count + tr(" عروض محفوظة");
    return tr("عندك ") + count + tr(" عرضاً محفوظاً");
  }

  function newOffersMessage(n) {
    const count = Number(n) || 0;
    if (IS_EN) {
      return "We found " + count + " new offer" + (count === 1 ? "" : "s") + " and added " +
        (count === 1 ? "it" : "them") + " to your library.";
    }
    if (count === 1) return tr("لقينا عرضاً جديداً وأضفناه إلى مكتبتك.");
    if (count === 2) return tr("لقينا عرضين جديدين وأضفناهما إلى مكتبتك.");
    if (count >= 3 && count <= 10) return tr("لقينا ") + count + tr(" عروض جديدة وأضفناها إلى مكتبتك.");
    return tr("لقينا ") + count + tr(" عرضاً جديداً وأضفناها إلى مكتبتك.");
  }

  function durationText(ms) {
    const totalMinutes = Math.max(1, Math.ceil(ms / 60000));
    const days = Math.floor(totalMinutes / 1440);
    const hours = Math.floor((totalMinutes % 1440) / 60);
    const minutes = totalMinutes % 60;
    const parts = [];
    if (IS_EN) {
      if (days > 0) parts.push(days + (days === 1 ? " day" : " days"));
      if (hours > 0) parts.push(hours + (hours === 1 ? " hour" : " hours"));
      if (minutes > 0) parts.push(minutes + (minutes === 1 ? " minute" : " minutes"));
      return parts.join(" ");
    }
    if (days > 0) parts.push(countPhrase(days, tr("يوم"), tr("يومين"), tr("أيام"), tr("يوماً")));
    if (hours > 0) parts.push(countPhrase(hours, tr("ساعة"), tr("ساعتين"), tr("ساعات"), tr("ساعة")));
    if (minutes > 0) parts.push(countPhrase(minutes, tr("دقيقة"), tr("دقيقتين"), tr("دقائق"), tr("دقيقة")));
    return parts.join(tr(" و"));
  }

  function deadlineLabel(value, now, kind) {
    const t = typeof value === "number" ? value : Date.parse(value || "");
    if (!Number.isFinite(t)) {
      if (IS_EN) return kind === "start" ? "Soon" : "Limited time";
      return kind === "start" ? tr("قريباً") : tr("لفترة محدودة");
    }
    const diff = t - (Number.isFinite(now) ? now : Date.now());
    if (IS_EN) {
      if (kind === "start") {
        if (diff <= 0) return "Starts in a moment";
        return "Starts in " + durationText(diff);
      }
      if (diff <= 0) return "Offer ended";
      return "Ends in " + durationText(diff);
    }
    if (kind === "start") {
      if (diff <= 0) return tr("يبدأ خلال لحظات");
      return tr("يبدأ خلال ") + durationText(diff);
    }
    if (diff <= 0) return tr("انتهى العرض");
    return tr("ينتهي خلال ") + durationText(diff);
  }

  function normalize(value) {
    return String(value || "")
      .toLocaleLowerCase("ar")
      .replace(/[إأآٱ]/g, "ا")
      .replace(/ى/g, "ي")
      .replace(/ة/g, "ه")
      .replace(/\s+/g, " ")
      .trim();
  }

  function normTitle(value) {
    return String(value || "")
      .toLocaleLowerCase("ar")
      .replace(/[®™©]/g, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  // Mirrors the extension's pageIdentity(): host + the first two path segments,
  // ignoring locale and trailing name. Steam /app/123/Name and Epic /xx/p/slug match.
  function pageIdentity(url) {
    try {
      const parsed = new URL(url);
      const segments = parsed.pathname.toLowerCase().split("/").filter(Boolean);
      const hasLocale = segments.length > 1 && /^[a-z]{2}(-[a-z0-9]{2,4})?$/.test(segments[0]);
      const rest = hasLocale ? segments.slice(1) : segments;
      return parsed.host.toLowerCase() + "/" + rest.slice(0, 2).join("/");
    } catch (err) {
      return "";
    }
  }

  // Mirrors the extension's claimGameKey(): Epic "p/slug" or "bundle/slug",
  // Steam numeric app id. Used to point store-warning actions at the exact
  // offer that stalled.
  function claimKeyForOffer(offer) {
    try {
      const source = storeKey(offer);
      const pathname = new URL(offer.url).pathname;
      if (source === "epic") {
        const match = pathname.match(/\/(p|bundle)\/([^/]+)/);
        return match ? match[1] + "/" + match[2] : "";
      }
      if (source !== "steam") return "";
      const match = pathname.match(/\/app\/(\d+)/);
      return match ? match[1] : "";
    } catch (err) {
      return "";
    }
  }

  // ------------------------------------------------------------------ claim ledger helpers
  function claimForOffer(offer) {
    if (!offer) return null;
    const id = typeof offer === "string" ? offer : offer.id;
    if (!id) return null;
    const claims = state.claims || {};
    if (claims[id]) return claims[id];
    return typeof offer === "object" && offer.claim ? offer.claim : null;
  }

  function isTerminalClaimState(value) {
    return !!value && CLAIM_TERMINAL_STATES[value] === true;
  }

  function platformLabel(platform) {
    const key = String(platform || "").toLowerCase();
    return PLATFORM_NAMES[key] || (platform ? String(platform) : tr("متجر"));
  }

  // Short, honest wait phrases. Arabic/English word order differs, so every
  // unit is chosen in its own branch instead of being glued together.
  function retryWaitLabel(ms) {
    const total = Math.max(0, Math.ceil(ms / 1000));
    if (IS_EN) {
      if (total < 60) return "in " + total + " s";
      if (total < 3600) return "in " + Math.ceil(total / 60) + " min";
      return "in " + Math.ceil(total / 3600) + " h";
    }
    if (total < 60) return tr("خلال ") + total + tr(" ثانية");
    if (total < 3600) return tr("خلال ") + Math.ceil(total / 60) + tr(" دقيقة");
    return tr("خلال ") + Math.ceil(total / 3600) + tr(" ساعة");
  }

  function retryCountdownLabel(ms) {
    const total = Math.max(0, Math.ceil(ms / 1000));
    if (IS_EN) {
      if (total < 60) return "Retry in " + total + " s";
      if (total < 3600) return "Retry in " + Math.ceil(total / 60) + " min";
      return "Retry in " + Math.ceil(total / 3600) + " h";
    }
    if (total < 60) return tr("إعادة المحاولة خلال ") + total + tr(" ثانية");
    if (total < 3600) return tr("إعادة المحاولة خلال ") + Math.ceil(total / 60) + tr(" دقيقة");
    return tr("إعادة المحاولة خلال ") + Math.ceil(total / 3600) + tr(" ساعة");
  }

  function retryEtaText(value, now) {
    const t = Date.parse(value || "");
    if (!Number.isFinite(t)) return "—";
    const current = Number.isFinite(now) ? now : Date.now();
    if (t <= current) return tr("الآن");
    return retryWaitLabel(t - current);
  }

  function claimRetryDue(claim, now) {
    if (!claim) return true;
    const t = claim.next_retry_at ? Date.parse(claim.next_retry_at) : NaN;
    if (!Number.isFinite(t)) return true;
    return t <= (Number.isFinite(now) ? now : Date.now());
  }

  // The backend considers a pending attempt stale after 15 minutes; mirror
  // that so an abandoned attempt can be retried from the UI.
  function claimPendingStale(claim, now) {
    if (!claim || claim.state !== "pending") return false;
    const t = claim.last_attempt_at ? Date.parse(claim.last_attempt_at) : NaN;
    if (!Number.isFinite(t)) return true;
    return (Number.isFinite(now) ? now : Date.now()) - t > 15 * 60 * 1000;
  }

  function verificationMethodLabel(method) {
    const key = String(method || "").toLowerCase();
    if (Object.prototype.hasOwnProperty.call(VERIFICATION_METHOD_LABELS, key)) {
      return VERIFICATION_METHOD_LABELS[key];
    }
    return method ? String(method) : tr("غير معروفة");
  }

  function claimErrorText(error) {
    if (!error) return "";
    const code = String(error.code || "").toLowerCase();
    if (code && Object.prototype.hasOwnProperty.call(CLAIM_FAILURE_COPY, code)) {
      return CLAIM_FAILURE_COPY[code];
    }
    const httpMatch = code.match(/^http_(\d{3})$/);
    if (httpMatch) {
      if (httpMatch[1] === "429") return CLAIM_FAILURE_COPY.rate_limited;
      return tr("المتجر رد بخطأ") + " (" + httpMatch[1] + ")";
    }
    const message = error.message != null ? String(error.message).trim() : "";
    if (message) return localizeServerError(message);
    return CLAIM_FAILURE_COPY.claim_failed;
  }

  function claimFailureShortText(error) {
    if (!error) return "";
    const code = String(error.code || "").toLowerCase();
    if (Object.prototype.hasOwnProperty.call(CLAIM_FAILURE_SHORT, code)) {
      return CLAIM_FAILURE_SHORT[code];
    }
    const httpMatch = code.match(/^http_(\d{3})$/);
    if (httpMatch) {
      if (httpMatch[1] === "429") return CLAIM_FAILURE_SHORT.rate_limited;
      return tr("خطأ ") + httpMatch[1];
    }
    return tr("تعذر الاستلام");
  }

  // Engine health problems (shared with the existing warning banner).
  function claimProblemCopy(problem) {
    const mapping = {
      captcha: [tr("تحقق أمان مطلوب"), tr("افتح نافذة المتجر وأكمل التحقق، وبعدها غنيمة تكمّل الاستلام تلقائياً.")],
      action: [tr("المتجر يطلب خطوة منك"), tr("افتح نافذة المتجر وأكمل الخطوة المطلوبة (تحقق أو موافقة)، وبعدها نكمّل تلقائياً.")],
      unfinished: [tr("الاستلام ما اكتمل"), tr("جرّب إعادة المحاولة، وإذا تكرر افتح المتجر وكمّل الاستلام يدوياً.")],
      notFree: [tr("العرض تغيّر"), tr("السعر ما عاد صفراً، لذلك ما نكمل شراء. راح نحدّث القائمة.")],
      network: [tr("تعذر الاتصال بالمتجر"), tr("راح نعيد المحاولة تلقائياً، وتقدر تضغط إعادة المحاولة الحين.")],
      changed: [tr("صفحة المتجر تغيّرت"), tr("المحرك يحتاج تحديثاً. تقدر تفتح المتجر وتستلم يدوياً مؤقتاً.")],
    };
    return mapping[problem] || [tr("المتجر يحتاج انتباهك"), tr("راجع حالة المتجر أو أعد المحاولة.")];
  }

  function problemToClaimCode(problem) {
    if (problem === "network") return "network";
    if (problem === "changed") return "changed";
    if (problem === "captcha") return "captcha";
    if (problem === "action") return "action";
    if (problem === "unfinished") return "unfinished";
    if (problem === "notFree") return "not-free";
    return "claim_failed";
  }

  // One chip for both offer cards and the Activity ledger. Returns "" when the
  // ledger has no record so existing behaviour stays untouched.
  function claimStateChip(offer, claim, now) {
    if (!claim || !claim.state) return "";
    const claimState = claim.state;
    const label = CLAIM_STATE_LABELS[claimState] || tr("غير معروفة");
    const cls = CLAIM_STATE_CLASSES[claimState] || "claim-failed";
    let text = label;
    let title = "";
    if (claimState === "failed") {
      const shortText = claimFailureShortText(claim.last_error);
      if (shortText) text = label + " — " + shortText;
      title = claimErrorText(claim.last_error);
    } else if (claimState === "needs_login") {
      title = claimErrorText(claim.last_error) || CLAIM_ERROR_COPY["signed-out"];
    } else if (claimState === "pending") {
      title = tr("المحاولة جارية الآن.");
    } else if (claimState === "unverified") {
      title = tr("المتجر قبل الاستلام، لكن ما تأكدنا إن اللعبة بمكتبتك.");
    } else if (claimState === "verified") {
      const verification = claim.verification;
      if (verification) {
        title = verificationMethodLabel(verification.method) + (verification.note ? " — " + verification.note : "");
      }
    } else if (claimState === "manual") {
      title = tr("علّمتها مستلمة بنفسك.");
    }
    return (
      '<span class="status-chip ' +
      cls +
      (isTerminalClaimState(claimState) ? " is-terminal" : "") +
      '"' +
      (title ? ' title="' + esc(title) + '"' : "") +
      ">" +
      esc(text) +
      "</span>"
    );
  }

  function newAttemptId() {
    try {
      if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    } catch (err) {}
    return "a" + Date.now().toString(36) + Math.random().toString(36).slice(2, 12) + Math.random().toString(36).slice(2, 6);
  }

  function claimRetryButtonHtml(offer) {
    return (
      '<button type="button" class="btn btn-primary btn-small btn-smart-claim" data-action="claim-offer" data-id="' +
      esc(offer.id) +
      '" title="' +
      esc(tr("أعد محاولة استلام اللعبة")) +
      '">' +
      icon("refresh") +
      esc(tr("إعادة الاستلام")) +
      "</button>"
    );
  }

  function claimRetryWaitButtonHtml(offer, claim, now) {
    const retryAt = claim && claim.next_retry_at ? claim.next_retry_at : "";
    const t = Date.parse(retryAt || "");
    const remaining = Number.isFinite(t) ? t - now : 0;
    return (
      '<button type="button" class="btn btn-secondary btn-small is-waiting" disabled data-claim-retry="' +
      esc(retryAt) +
      '" data-id="' +
      esc(offer.id) +
      '" title="' +
      esc(tr("إعادة المحاولة التالية: {when}", { when: formatDateTime(retryAt) })) +
      '">' +
      icon("clock") +
      '<span data-claim-retry-label>' +
      esc(retryCountdownLabel(Math.max(0, remaining))) +
      "</span></button>"
    );
  }

  function claimLoginButtonHtml(platform) {
    return (
      '<button type="button" class="btn btn-secondary btn-small" data-action="login" data-platform="' +
      esc(platform || "") +
      '">' +
      icon("login") +
      esc(tr("تسجيل الدخول")) +
      "</button>"
    );
  }

  function claimLoadingButtonHtml(label) {
    return (
      '<button type="button" class="btn btn-primary btn-small is-loading" disabled>' +
      icon("refresh", "refresh-icon") +
      esc(label) +
      "</button>"
    );
  }

  function isAutoClaimed(offer) {
    return !!offer && bridge.autoClaimedIds.has(offer.id);
  }

  function isClaimed(offer) {
    if (!offer) return false;
    const claim = claimForOffer(offer);
    // The ledger is authoritative: only a terminal claim counts. failed,
    // needs_login and pending must stay claimable.
    if (claim) return isTerminalClaimState(claim.state);
    return !!offer.claimed || isAutoClaimed(offer);
  }

  function computeAutoClaimedIds(status) {
    const claimed = new Set();
    if (!status) return claimed;
    const candidates = {};
    SOURCE_ORDER.forEach(function (platform) { candidates[platform] = []; });
    state.offers.forEach(function (offer) {
      const key = storeKey(offer);
      if (candidates[key]) candidates[key].push(offer);
    });
    const mark = function (platform, link, title) {
      const pool = candidates[platform] || [];
      if (!pool.length) return;
      const identity = link ? pageIdentity(link) : "";
      const titleKey = title ? normTitle(title) : "";
      let matches = pool.filter(function (offer) {
        return (identity && pageIdentity(offer.url) === identity) || (titleKey && normTitle(offer.title) === titleKey);
      });
      if (!matches.length && identity) {
        matches = pool.filter(function (offer) { return pageIdentity(offer.url) === identity; });
      }
      matches.forEach(function (offer) { claimed.add(offer.id); });
    };
    (Array.isArray(status.claimHistory) ? status.claimHistory : []).forEach(function (record) {
      const platform = RECORD_PLATFORM_KEYS[record.platform] || null;
      if (platform) mark(platform, record.link, record.title);
    });
    const games = status.games || {};
    SOURCE_ORDER.forEach(function (platform) {
      (Array.isArray(games[platform]) ? games[platform] : []).forEach(function (game) {
        if (game && game.claimed === true) mark(platform, game.link, game.title);
      });
    });
    return claimed;
  }

  function typeLabel(type) {
    return tr(TYPE_LABELS[type] || tr("عرض"));
  }

  function typeCategory(offer) {
    return TYPE_FILTER_CATEGORIES[offer.offer_type] || "other";
  }

  function endTime(offer) {
    const t = Date.parse(offer.ends_at || "");
    return Number.isFinite(t) ? t : Infinity;
  }

  function isLive(offer, now) {
    const current = Number.isFinite(now) ? now : Date.now();
    if (!offer || !offer.active) return false;
    return endTime(offer) > current;
  }

  function effectiveStatus(offer, now) {
    if (isClaimed(offer)) return "claimed";
    return isLive(offer, now) ? "available" : "ended";
  }

  function activeOffers(now) {
    return state.offers.filter((offer) => isLive(offer, now));
  }

  function unclaimedActiveCount(now) {
    return activeOffers(now).filter(function (offer) {
      return !isClaimed(offer) && offer.claimable !== false;
    }).length;
  }

  function libraryCounts(now) {
    let available = 0;
    let claimed = 0;
    let ended = 0;
    state.offers.forEach((offer) => {
      const status = effectiveStatus(offer, now);
      if (status === "available") available += 1;
      else if (status === "claimed") claimed += 1;
      else ended += 1;
    });
    return { all: state.offers.length, available: available, claimed: claimed, ended: ended };
  }

  function storeKey(offer) {
    const source = offer && typeof offer.source === "string" ? offer.source.toLowerCase() : "epic";
    return SOURCE_ORDER.indexOf(source) >= 0 ? source : "epic";
  }

  function sourceLabel(offer) {
    return SOURCE_NAMES[storeKey(offer)] || offer.source_name || tr("متجر");
  }

  function matchesQuery(offer, query) {
    if (!query) return true;
    const haystack = normalize(
      [offer.title, offer.description, offer.developer, offer.type_label, offer.source_name, offer.source]
        .filter(Boolean)
        .join(" ")
    );
    return haystack.includes(query);
  }

  function filteredActiveOffers(now) {
    const f = state.filters;
    const query = normalize(f.query);
    const list = state.offers
      .filter((offer) => isLive(offer, now))
      .filter((offer) => f.stores.has(storeKey(offer)))
      .filter((offer) => f.type === "all" || typeCategory(offer) === f.type)
      .filter((offer) => matchesQuery(offer, query));
    return list.sort((a, b) => {
      if (f.offerSort === "newest") {
        const af = Date.parse(a.fetched_at || a.first_seen || "") || 0;
        const bf = Date.parse(b.fetched_at || b.first_seen || "") || 0;
        if (af !== bf) return bf - af;
      } else if (f.offerSort === "discount") {
        const ad = Number(a.discount_percent) || 0;
        const bd = Number(b.discount_percent) || 0;
        if (ad !== bd) return bd - ad;
      } else if (f.offerSort === "title") {
        const byTitle = String(a.title || "").localeCompare(String(b.title || ""), "ar");
        if (byTitle !== 0) return byTitle;
      } else {
        const ae = endTime(a);
        const be = endTime(b);
        if (ae !== be) return ae - be;
      }
      return String(a.title || "").localeCompare(String(b.title || ""), "ar");
    });
  }

  function filteredLibraryOffers(now) {
    const f = state.filters;
    const query = normalize(f.query);
    const statusRank = { available: 0, claimed: 1, ended: 2 };
    const list = state.offers
      .filter((offer) => f.stores.has(storeKey(offer)))
      .filter((offer) => f.libraryStatus === "all" || effectiveStatus(offer, now) === f.libraryStatus)
      .filter((offer) => matchesQuery(offer, query));
    return list.sort((a, b) => {
      if (f.librarySort === "title") {
        return String(a.title || "").localeCompare(String(b.title || ""), "ar");
      }
      if (f.librarySort === "newest") {
        const af = Date.parse(a.first_seen || a.fetched_at || "") || 0;
        const bf = Date.parse(b.first_seen || b.fetched_at || "") || 0;
        if (af !== bf) return bf - af;
      } else if (f.librarySort === "ending") {
        const ae = endTime(a);
        const be = endTime(b);
        if (ae !== be) return ae - be;
      } else {
        const ar = statusRank[effectiveStatus(a, now)] ?? 3;
        const br = statusRank[effectiveStatus(b, now)] ?? 3;
        if (ar !== br) return ar - br;
        const ae = endTime(a);
        const be = endTime(b);
        if (ae !== be) return ae - be;
      }
      return String(a.title || "").localeCompare(String(b.title || ""), "ar");
    });
  }

  function computeSignature(now) {
    const offers = state.offers
      .map((offer) => offer.id + ":" + effectiveStatus(offer, now))
      .join("|");
    const claims = Object.keys(state.claims || {})
      .sort()
      .map(function (id) {
        const claim = state.claims[id] || {};
        const due = claim.state === "failed" ? (claimRetryDue(claim, now) ? "due" : "wait") : "";
        return id + ":" + (claim.state || "") + ":" + due + ":" + (claim.updated_at || "");
      })
      .join("|");
    return offers + "#" + claims + "#" + (Number(state.event_seq) || 0);
  }

  // ------------------------------------------------------------------ API
  async function api(path, options) {
    const opts = options || {};
    let response;
    try {
      response = await fetch(path, {
        method: opts.method || "GET",
        headers: {
          "X-App-Token": TOKEN,
          ...(opts.body ? { "Content-Type": "application/json" } : {}),
        },
        body: opts.body ? JSON.stringify(opts.body) : undefined,
        cache: "no-store",
      });
    } catch (err) {
      const error = new Error(tr("تعذر الاتصال بواجهة التطبيق. سكّر النافذة وافتح أيقونة غنيمة مرة ثانية."));
      error.isNetwork = true;
      throw error;
    }
    let data = null;
    try {
      data = await response.json();
    } catch (err) {
      data = null;
    }
    if (!response.ok || !data || data.ok === false) {
      const error = new Error(tr((data && data.error) || tr("صار خطأ غير متوقع. جرّب مرة ثانية.")));
      error.status = response.status;
      throw error;
    }
    return data;
  }

  // ------------------------------------------------------------------ notifications
  function notificationsSupported() {
    return typeof window.Notification === "function";
  }

  function notificationsAllowed() {
    return (
      state.settings.notify_claims === true &&
      notificationsSupported() &&
      window.Notification.permission === "granted"
    );
  }

  function showSystemNotification(title, body, tag) {
    if (!notificationsAllowed()) return false;
    try {
      const notice = new window.Notification(title, {
        body: body,
        tag: tag,
        icon: "/static/logo.png",
      });
      notice.onclick = function () {
        try {
          window.focus();
          switchView("activity");
        } catch (err) {
          window.location.reload();
        }
        notice.close();
      };
      return true;
    } catch (err) {
      return false;
    }
  }

  function recentClaimTime(claim) {
    const value = claim && (claim.claimed_at || claim.updated_at);
    const parsed = Date.parse(value || "");
    return Number.isFinite(parsed) ? Date.now() - parsed : Number.POSITIVE_INFINITY;
  }

  function claimNeedsAttention(stateName) {
    return stateName === "failed" || stateName === "needs_login";
  }

  function notifyClaimTransition(previous, current) {
    if (!current || !previous) return;
    const before = previous.state;
    const after = current.state;
    if (!after || before === after) return;
    const title = localizeData(current.title) || tr("عرض مجاني");
    const fromPending = before === "pending";
    const freshEngineClaim =
      (after === "claimed" || after === "verified" || after === "unverified") &&
      current.origin === "engine" &&
      !current.legacy &&
      before !== "claimed" &&
      before !== "verified" &&
      before !== "unverified" &&
      recentClaimTime(current) <= 15 * 60 * 1000;
    if (!fromPending && !freshEngineClaim) return;
    if (claimNeedsAttention(after)) {
      showSystemNotification(
        tr("غنيمة تحتاج انتباهك"),
        tr("تعذّر استلام «{title}». افتح النشاط لمعرفة السبب.", { title: title }),
        "ghanima-claim-" + (current.offer_id || title)
      );
      return;
    }
    if (after === "claimed" || after === "verified" || after === "unverified") {
      showSystemNotification(
        tr("تم استلام «{title}»", { title: title }),
        after === "verified"
          ? tr("المتجر أكد أن اللعبة صارت في حسابك.")
          : tr("افتح النشاط لتفاصيل الاستلام."),
        "ghanima-claim-" + (current.offer_id || title)
      );
    }
  }

  function maybeNotifyClaimChanges(previousClaims, nextClaims) {
    if (!previousClaims || !nextClaims) return;
    Object.keys(nextClaims).forEach(function (offerId) {
      const current = nextClaims[offerId];
      const previous = previousClaims[offerId] || {};
      if (!current || typeof current !== "object") return;
      notifyClaimTransition(Object.assign({ offer_id: offerId }, previous), Object.assign({ offer_id: offerId }, current));
    });
  }

  function healthProblemKeys(health) {
    const keys = [];
    if (!health || typeof health !== "object") return keys;
    SOURCE_ORDER.forEach(function (store) {
      const entry = health[store];
      if (!entry || typeof entry !== "object") return;
      ["check", "claim"].forEach(function (stage) {
        const item = entry[stage];
        if (!item || typeof item !== "object" || !item.problem) return;
        keys.push(
          [store, stage, String(item.problem), String(item.at || ""), String(item.game || "")].join("|")
        );
      });
    });
    return keys;
  }

  function maybeNotifyHealthProblems(health) {
    const keys = healthProblemKeys(health);
    if (notificationUi.healthKeys === null) {
      notificationUi.healthKeys = new Set(keys);
      return;
    }
    const fresh = keys.filter(function (key) { return !notificationUi.healthKeys.has(key); });
    notificationUi.healthKeys = new Set(keys);
    if (!fresh.length || !notificationsAllowed()) return;
    fresh.slice(0, 3).forEach(function (key) {
      const parts = key.split("|");
      const store = SOURCE_NAMES[parts[0]] || parts[0];
      showSystemNotification(
        tr("غنيمة تحتاج انتباهك"),
        tr("{store}: هناك خطوة أمنية أو مشكلة تحتاج تدخلك. افتح النشاط لمعرفة التفاصيل.", { store: store }),
        "ghanima-health-" + key
      );
    });
  }

  function applyServerState(next) {
    if (!next) return;
    const previousClaims = state.loaded ? state.claims || {} : null;
    state.offers = Array.isArray(next.offers) ? next.offers : [];
    state.upcoming = Array.isArray(next.upcoming) ? next.upcoming : [];
    state.settings = Object.assign({}, DEFAULT_SETTINGS, next.settings || {});
    state.last_scan = next.last_scan || null;
    state.last_attempt = next.last_attempt || null;
    state.source_status = next.source_status || {};
    state.claims = next.claims && typeof next.claims === "object" && !Array.isArray(next.claims) ? next.claims : {};
    maybeNotifyClaimChanges(previousClaims, state.claims);
    state.events = Array.isArray(next.events) ? next.events : [];
    state.event_seq = Number(next.event_seq) || 0;
    state.data_dir = next.data_dir || state.data_dir;
    state.loaded = true;
    state.booting = false;
    state.connected = true;
  }

  // Offers listed by the engine itself (GOG, IndieGala) are merged into the
  // local library through the app's own API. The payload only changes when the
  // engine's list changes, so this stays quiet on ordinary status polls.
  const engineSync = { signature: "", inFlight: false, retryAt: 0 };
  const capabilitySync = { signature: "", inFlight: false, retryAt: 0 };

  function engineGamesPayload(status) {
    const games = status && status.games ? status.games : {};
    const lists = status && status.lists ? status.lists : {};
    const payload = {};
    ["gog", "indiegala"].forEach(function (platform) {
      if (lists[platform] !== true) return;
      const items = [];
      (Array.isArray(games[platform]) ? games[platform] : []).forEach(function (game) {
        if (!game || typeof game.link !== "string" || typeof game.title !== "string") return;
        const item = { title: game.title, link: game.link };
        if (typeof game.img === "string") item.img = game.img;
        if (typeof game.description === "string") item.description = game.description;
        if (typeof game.endDate === "string") item.endDate = game.endDate;
        if (typeof game.claimed === "boolean") item.claimed = game.claimed;
        items.push(item);
      });
      payload[platform] = items;
    });
    return payload;
  }

  async function syncEngineOffers(status) {
    if (!state.loaded || engineSync.inFlight || Date.now() < engineSync.retryAt) return;
    const payload = engineGamesPayload(status);
    const platforms = Object.keys(payload);
    if (!platforms.length) return;
    const signature = JSON.stringify(payload);
    // GOG / IndieGala health is owned by the engine sync. A Python scan may
    // report them as "engine_only" (not a failure) and overwrite the healthy
    // status, so re-post when their stored status is missing or not ok.
    const staleHealth = platforms.some(function (platform) {
      const info = state.source_status ? state.source_status[platform] : null;
      return !info || info.ok !== true;
    });
    if (signature === engineSync.signature && !staleHealth) return;
    engineSync.inFlight = true;
    try {
      let latest = null;
      for (let i = 0; i < platforms.length; i += 1) {
        const platform = platforms[i];
        const result = await api("/api/engine-offers", {
          method: "POST",
          body: { platform: platform, games: payload[platform] },
        });
        if (result && result.state) latest = result.state;
      }
      engineSync.signature = signature;
      if (latest) {
        applyServerState(latest);
        bridge.autoClaimedIds = computeAutoClaimedIds(bridge.status);
        updateBridgeUi(true);
      }
    } catch (err) {
      engineSync.retryAt = Date.now() + 8000;
    } finally {
      engineSync.inFlight = false;
    }
  }

  function engineCapabilitiesPayload(status) {
    const games = status && status.games ? status.games : {};
    const lists = status && status.lists ? status.lists : {};
    const payload = {};
    SOURCE_ORDER.forEach(function (platform) {
      if (lists[platform] !== true) return;
      const links = (Array.isArray(games[platform]) ? games[platform] : [])
        .map(function (game) { return game && typeof game.link === "string" ? game.link : null; })
        .filter(Boolean);
      payload[platform] = links;
    });
    return payload;
  }

  async function syncEngineCapabilities(status) {
    if (!state.loaded || capabilitySync.inFlight || Date.now() < capabilitySync.retryAt) return;
    const payload = engineCapabilitiesPayload(status);
    const platforms = Object.keys(payload);
    if (!platforms.length) return;
    const signature = JSON.stringify(payload);
    if (signature === capabilitySync.signature) return;
    capabilitySync.inFlight = true;
    try {
      let latest = null;
      for (let i = 0; i < platforms.length; i += 1) {
        const platform = platforms[i];
        const result = await api("/api/engine-capabilities", {
          method: "POST",
          body: { platform: platform, links: payload[platform] },
        });
        if (result && result.state) latest = result.state;
      }
      capabilitySync.signature = signature;
      if (latest) {
        applyServerState(latest);
        bridge.autoClaimedIds = computeAutoClaimedIds(bridge.status);
        updateBridgeUi(true);
      }
    } catch (err) {
      capabilitySync.retryAt = Date.now() + 8000;
    } finally {
      capabilitySync.inFlight = false;
    }
  }

  // ------------------------------------------------------------------ auto-claim bridge
  function claimRecordKey(record) {
    return [record.platform || "", normTitle(record.title || ""), record.claimedAt || ""].join("|");
  }

  // ------------------------------------------------------------------ claim ledger I/O
  // Every claim-related endpoint returns the full authoritative state; apply it
  // and let the caller re-render. Pending claims live in the bridge object and
  // are never touched by a state update.
  function applyClaimState(next) {
    if (!next) return false;
    applyServerState(next);
    bridge.autoClaimedIds = computeAutoClaimedIds(bridge.status);
    return true;
  }

  async function postClaimResult(offerId, body) {
    if (!offerId) return null;
    try {
      const result = await api("/api/claims/result", {
        method: "POST",
        body: Object.assign({ offer_id: offerId }, body || {}),
      });
      if (result && result.state) applyClaimState(result.state);
      return result;
    } catch (err) {
      // Best effort: the ledger is a record, not a prerequisite for the UI.
      return null;
    }
  }

  // Post a claim outcome at most once per pending attempt. The pending entry is
  // always released after the POST settles (even when it fails) so the offer
  // can never stay stuck in "claiming".
  function settlePendingClaim(offerId, pending, body) {
    if (!pending || pending.settling) return;
    pending.settling = true;
    const finish = function () {
      if (bridge.pendingClaims.get(offerId) === pending) bridge.pendingClaims.delete(offerId);
      updateBridgeUi(true);
    };
    postClaimResult(offerId, Object.assign({ attempt_id: pending.attemptId }, body || {})).then(finish, finish);
  }

  function claimFailureFromEngine(code) {
    const raw = String(code == null ? "" : code).trim();
    const lower = raw.toLowerCase();
    if (lower === "signed-out") return { state: "needs_login", code: "signed-out", message: raw };
    if (lower === "timeout") return { state: "failed", code: "timeout", message: raw };
    if (
      lower === "busy" ||
      lower === "not-listed" ||
      lower === "not-started" ||
      lower === "unavailable" ||
      lower === "invalid-link" ||
      lower === "store-off" ||
      lower === "unknown-platform" ||
      lower === "store-failed"
    ) {
      return { state: "failed", code: lower, message: raw };
    }
    if (
      lower === "network" ||
      lower === "no-bridge" ||
      lower === "empty-response" ||
      lower.indexOf("network") >= 0 ||
      lower.indexOf("failed to fetch") >= 0
    ) {
      return { state: "failed", code: "network", message: raw };
    }
    return { state: "failed", code: "claim_failed", message: raw || "engine-error" };
  }

  function claimAttemptDeniedText(reason, retryAfterS) {
    if (reason === "already_claimed" || reason === "verified") return tr("هذا العرض مستلم من قبل.");
    if (reason === "in_progress") return tr("استلام هذا العرض جارٍ حالياً… انتظر شوي.");
    if (reason === "retry_wait") {
      const seconds = Math.max(1, Math.ceil(Number(retryAfterS) || 0));
      if (IS_EN) {
        if (seconds < 60) return "Try again in " + seconds + " second" + (seconds === 1 ? "" : "s") + ".";
        const minutes = Math.ceil(seconds / 60);
        return "Try again in " + minutes + " minute" + (minutes === 1 ? "" : "s") + ".";
      }
      if (seconds < 60) return tr("جرّب مرة ثانية بعد ") + seconds + tr(" ثانية.");
      return tr("جرّب مرة ثانية بعد ") + Math.ceil(seconds / 60) + tr(" دقيقة.");
    }
    if (reason === "offer_ended") return tr("انتهى هذا العرض.");
    if (reason === "unsupported_offer") return tr("هذا العرض غير مدعوم للاستلام التلقائي. افتح صفحة المتجر واستلمه يدوياً.");
    if (reason === "already_attempted") return tr("هذي المحاولة مسجلة من قبل.");
    return tr("ما نقدر نبدأ استلام هذا العرض حالياً.");
  }

  // Import keys: platform, link, title and claim time identify a history
  // record; the verification verdict is part of the key so a later verified
  // record for the same claim can upgrade an older unverified import.
  function claimHistoryKey(record) {
    const verification = record && record.verification ? record.verification : null;
    return [
      record.platform || "",
      record.link || "",
      record.title || "",
      record.claimedAt || "",
      verification ? (verification.result || "") + ":" + (verification.method || "") : "",
    ].join("|");
  }

  function claimImportRecord(record) {
    const out = { title: record.title, platform: record.platform, claimedAt: record.claimedAt };
    if (typeof record.store === "string") out.store = record.store;
    if (typeof record.link === "string") out.link = record.link;
    if (record.verification && typeof record.verification === "object") {
      out.verification = {
        result: record.verification.result,
        method: record.verification.method,
        checkedAt: record.verification.checkedAt,
        note: record.verification.note,
      };
    }
    return out;
  }

  // The engine's claim history is the source of truth for what it claimed. On
  // the first status import the newest records (up to 200, chunks of 50); on
  // later statuses only records whose key we have not sent yet. Failures retry
  // quietly after a pause and never toast-spam.
  async function importClaimHistory(status) {
    if (!state.loaded || bridge.importing || Date.now() < bridge.importRetryAt) return;
    const history = Array.isArray(status && status.claimHistory) ? status.claimHistory : [];
    if (!bridge.importedKeys) bridge.importedKeys = new Set();
    const pendingRecords = [];
    history.forEach(function (record) {
      if (!record || typeof record !== "object") return;
      const key = claimHistoryKey(record);
      if (bridge.importedKeys.has(key)) return;
      pendingRecords.push({ key: key, record: claimImportRecord(record), at: Date.parse(record.claimedAt || "") || 0 });
    });
    if (!pendingRecords.length) return;
    pendingRecords.sort(function (a, b) { return b.at - a.at; });
    const batch = pendingRecords.slice(0, 200);
    batch.forEach(function (item) { bridge.importedKeys.add(item.key); });
    bridge.importing = true;
    let latestState = null;
    let failed = false;
    try {
      for (let i = 0; i < batch.length; i += 50) {
        const chunk = batch.slice(i, i + 50);
        try {
          const result = await api("/api/claims/import", {
            method: "POST",
            body: { records: chunk.map(function (item) { return item.record; }) },
          });
          if (result && result.state) latestState = result.state;
        } catch (err) {
          failed = true;
          break;
        }
      }
    } finally {
      bridge.importing = false;
    }
    if (failed) {
      // Let a later poll import whatever did not go through.
      batch.forEach(function (item) { bridge.importedKeys.delete(item.key); });
      bridge.importRetryAt = Date.now() + 15000;
    }
    if (latestState) {
      applyClaimState(latestState);
      updateBridgeUi(true);
    }
  }

  function extensionRequest(action, extra) {
    return new Promise(function (resolve) {
      const runtime = window.chrome && window.chrome.runtime ? window.chrome.runtime : null;
      if (!runtime || typeof runtime.sendMessage !== "function" || !EXTENSION_ID) {
        resolve({ ok: false, error: "no-bridge" });
        return;
      }
      let settled = false;
      const timer = setTimeout(function () {
        if (settled) return;
        settled = true;
        resolve({ ok: false, error: "timeout" });
      }, 7000);
      try {
        runtime.sendMessage(
          EXTENSION_ID,
          Object.assign({ action: action, token: BRIDGE_TOKEN }, extra || {}),
          function (reply) {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            const error = runtime.lastError ? runtime.lastError.message : null;
            if (error) resolve({ ok: false, error: error });
            else resolve(reply || { ok: false, error: "empty-response" });
          }
        );
      } catch (err) {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        resolve({ ok: false, error: String(err) });
      }
    });
  }

  function bridgeUiSignature() {
    const st = bridge.status;
    return JSON.stringify({
      available: bridge.available,
      checked: bridge.checked,
      error: bridge.error,
      claiming: !!(st && st.isClaiming) || bridge.triggerInFlight || bridge.pendingStart || bridge.pendingClaims.size > 0,
      pending: Array.from(bridge.pendingClaims.keys()).sort().join(","),
      pendingAuto: bridge.pendingAutoTrigger,
      configured: bridge.configured,
      stores: bridge.stores,
      progress: st ? st.claimProgress : null,
      login: st ? st.login : null,
      active: st ? st.active : null,
      health: st ? st.health : null,
      auto: Array.from(bridge.autoClaimedIds).sort(),
      counter: st ? st.counter : null,
      lastCheckAt: st ? st.lastCheckAt : null,
    });
  }

  function updateBridgeUi(force) {
    if (bridge.pendingStart && !bridge.triggerInFlight && bridge.status && !bridge.status.isClaiming && Date.now() - bridge.claimRequestedAt > 2500) {
      bridge.pendingStart = false;
    }
    const signature = bridgeUiSignature();
    if (!force && signature === bridge.uiSignature) return;
    bridge.uiSignature = signature;
    renderSidebar();
    if (state.loaded) renderActiveView({ preserveScroll: true });
  }

  function bridgeMode(now) {
    if (!bridge.available || !bridge.status) return bridge.checked ? "manual" : "checking";
    const st = bridge.status;
    if (st.isClaiming || bridge.triggerInFlight || bridge.pendingStart || bridge.pendingClaims.size > 0) return "claiming";
    // One signed-in store is enough to start claiming it; other stores can be
    // linked later from their chip or from a card's "استلم" button.
    const anyConnected = SOURCE_ORDER.some(function (platform) {
      return st.login && st.login[platform] === true;
    });
    if (!anyConnected) return "connect";
    return unclaimedActiveCount(now) > 0 ? "ready" : "done";
  }

  async function triggerClaimNow(auto) {
    if (bridge.triggerInFlight) return false;
    if (bridge.pendingClaims.size > 0) {
      if (!auto) showToast(tr("في استلام جارٍ حالياً… انتظر شوي."), "info", 3200);
      return false;
    }
    if (!bridge.available) {
      if (!auto) showToast(tr("محرك الاستلام التلقائي غير متصل. افتح التطبيق من أيقونته على سطح المكتب."), "error", 5000);
      return false;
    }
    if (bridge.status && bridge.status.isClaiming) {
      if (!auto) showToast(tr("الاستلام التلقائي شغال حالياً… انتظر شوي."), "info", 3200);
      return false;
    }
    bridge.triggerInFlight = true;
    updateBridgeUi();
    let reply;
    try {
      reply = await extensionRequest("claimNow");
    } catch (err) {
      reply = { ok: false, error: String(err) };
    }
    bridge.triggerInFlight = false;
    if (!reply || !reply.ok) {
      showToast(tr("تعذر بدء الاستلام التلقائي. جرّب مرة ثانية."), "error", 4500);
      updateBridgeUi();
      return false;
    }
    if (reply.started) {
      bridge.pendingStart = true;
      bridge.claimRequestedAt = Date.now();
      if (!auto) showToast(tr("بدأ الاستلام التلقائي… راح نضيف الألعاب لحسابك."), "info", 4200);
      scheduleBridgePoll(700);
      setTimeout(function () {
        if (bridge.pendingStart) {
          bridge.pendingStart = false;
          updateBridgeUi();
          scheduleBridgePoll(1200);
        }
      }, 8000);
    } else if (reply.busy) {
      bridge.pendingAutoTrigger = true;
      if (!auto) showToast(tr("الاستلام التلقائي شغال حالياً…"), "info", 3200);
    }
    updateBridgeUi();
    return true;
  }

  function processBridgeStatus(status) {
    if (!status || !status.ok) {
      handleBridgeUnavailable(status);
      return;
    }
    bridge.available = true;
    bridge.checked = true;
    bridge.error = null;
    bridge.failures = 0;
    bridge.status = status;
    bridge.stores = status.stores || bridge.stores;
    bridge.autoClaimedIds = computeAutoClaimedIds(status);
    maybeNotifyHealthProblems(status.health);
    void syncEngineOffers(status);
    void syncEngineCapabilities(status);
    void importClaimHistory(status);

    // Settle smart single-offer claims against the ledger. A claim-history /
    // claimed mark ends one; a signed-out session, a fresh store warning or a
    // long silence is recorded as needs_login / failed so it can be retried.
    if (bridge.pendingClaims.size > 0) {
      const pendingNow = Date.now();
      bridge.pendingClaims.forEach(function (pending, offerId) {
        if (!pending || pending.settling) return;
        const offer = state.offers.find(function (item) { return item.id === offerId; });
        if (!offer) {
          bridge.pendingClaims.delete(offerId);
          return;
        }
        const ledgerClaim = claimForOffer(offer);
        if (ledgerClaim && isTerminalClaimState(ledgerClaim.state)) {
          // The imported history already recorded the final state; verified is
          // sticky, so there is nothing left to report.
          bridge.pendingClaims.delete(offerId);
          return;
        }
        if (bridge.autoClaimedIds.has(offerId) || offer.claimed) {
          settlePendingClaim(offerId, pending, {
            state: "claimed",
            code: "engine-confirmed",
            message: "confirmed by the engine",
          });
          return;
        }
        const pendingLogin = (status.login || {})[pending.platform];
        if (pendingLogin === false && pendingNow - pending.startedAt > 700) {
          // The engine discovered the store is signed out (we did not know the
          // login state before). Record it honestly and open that store's login.
          settlePendingClaim(offerId, pending, {
            state: "needs_login",
            code: "signed-out",
            message: "store session signed out",
          });
          openLogin(pending.platform);
          return;
        }
        const claimHealth = status.health && status.health[pending.platform] ? status.health[pending.platform].claim : null;
        const problemAt = claimHealth && claimHealth.at ? Date.parse(claimHealth.at) : 0;
        const problemIsFresh = claimHealth && claimHealth.problem && problemAt && problemAt >= pending.startedAt - 500;
        if (problemIsFresh) {
          const code = problemToClaimCode(claimHealth.problem);
          const copy = claimProblemCopy(claimHealth.problem);
          settlePendingClaim(offerId, pending, {
            state: "failed",
            code: code,
            message: claimHealth.detail || claimHealth.detailKey || code,
          });
          showToast(
            tr("تعذر إكمال استلام «{title}» — {reason}. {hint}", {
              title: pending.title,
              reason: copy[0],
              hint: copy[1],
            }),
            "error",
            6800
          );
          return;
        }
        if (pendingNow - pending.startedAt > 240000) {
          settlePendingClaim(offerId, pending, {
            state: "failed",
            code: "unconfirmed",
            message: "no confirmation from the store",
          });
          showToast(tr("ما وصلنا تأكيد لاستلام «") + pending.title + tr("». جرّب مرة ثانية أو افتح صفحة العرض."), "info", 6200);
        }
      });
    }

    const history = Array.isArray(status.claimHistory) ? status.claimHistory : [];
    const keys = new Set(history.map(claimRecordKey));
    if (bridge.seenClaims === null) {
      bridge.seenClaims = keys;
    } else {
      const fresh = history.filter(function (record) { return !bridge.seenClaims.has(claimRecordKey(record)); });
      bridge.seenClaims = keys;
      if (fresh.length === 1) {
        showToast(tr("تم استلام: ") + (fresh[0].title || tr("عرض مجاني")) + " ✓", "success", 5600);
      } else if (fresh.length > 1) {
      showToast(
        IS_EN
          ? "Claimed " + fresh.length + " new offer" + (fresh.length === 1 ? "" : "s") + " ✓"
          : tr("تم استلام ") + countPhrase(fresh.length, tr("عرض جديد"), tr("عرضين جدد"), tr("عروض جديدة"), tr("عرضاً جديداً")) + " ✓",
        "success",
        5600
      );
      }
    }

    const claiming = status.isClaiming === true;
    if (claiming) bridge.pendingStart = false;
    else if (bridge.pendingStart && Date.now() - bridge.claimRequestedAt > 2500) bridge.pendingStart = false;

    const rawLogin = status.login || {};
    const normalizeLogin = function (value) { return value === true ? true : value === false ? false : null; };
    const login = {};
    SOURCE_ORDER.forEach(function (platform) { login[platform] = normalizeLogin(rawLogin[platform]); });
    const newlySignedIn = SOURCE_ORDER.some(function (platform) {
      return login[platform] === true && bridge.lastLogin[platform] !== true;
    });
    const anyLoggedIn = SOURCE_ORDER.some(function (platform) { return login[platform] === true; });
    const autoAllowed = status.active !== false;
    const shouldInitial = !bridge.initialTriggerDone && anyLoggedIn;
    if (shouldInitial) bridge.initialTriggerDone = true;
    if (autoAllowed && anyLoggedIn && (shouldInitial || newlySignedIn)) {
      if (claiming || bridge.triggerInFlight) bridge.pendingAutoTrigger = true;
      else triggerClaimNow(true);
    } else if (autoAllowed && anyLoggedIn && bridge.pendingAutoTrigger && !claiming) {
      bridge.pendingAutoTrigger = false;
      triggerClaimNow(true);
    }
    bridge.lastLogin = login;
    updateBridgeUi();
  }

  function handleBridgeUnavailable(reply) {
    if (bridge.pendingClaims.size > 0) {
      bridge.pendingClaims.clear();
      showToast(tr("انقطع الاتصال بمحرك الاستلام. راح نعيد المحاولة تلقائياً."), "error", 5200);
    }
    bridge.failures += 1;
    bridge.checked = true;
    bridge.available = false;
    bridge.configured = false;
    bridge.error = (reply && reply.error) || "bridge-unavailable";
    updateBridgeUi();
  }

  function scheduleBridgePoll(delay) {
    if (bridge.timer) clearTimeout(bridge.timer);
    bridge.timer = setTimeout(pollBridge, delay);
  }

  async function pollBridge() {
    if (bridge.polling) return;
    bridge.polling = true;
    let delay = 3000;
    try {
      if (!bridge.configured) {
        // Ask the engine once per page load to enable the dashboard stores
        // (Epic, Steam, GOG, IndieGala). It is idempotent and token-protected.
        const configured = await extensionRequest("configure");
        if (configured && configured.ok) {
          bridge.configured = true;
          bridge.stores = configured.stores || bridge.stores;
        }
      }
      let reply = await extensionRequest("status");
      if (!reply.ok) {
        await new Promise(function (resolve) { setTimeout(resolve, 250); });
        reply = await extensionRequest("status");
      }
      if (reply && reply.ok) {
        processBridgeStatus(reply);
        delay = reply.isClaiming || bridge.pendingClaims.size > 0 ? 1200 : 3000;
      } else {
        handleBridgeUnavailable(reply);
        delay = 5000;
      }
    } catch (err) {
      handleBridgeUnavailable({ error: String(err) });
      delay = 5000;
    } finally {
      bridge.polling = false;
      scheduleBridgePoll(document.hidden ? Math.max(delay, 6000) : delay);
    }
  }

  function startBridgePolling() {
    if (!EXTENSION_ID) {
      bridge.checked = true;
      bridge.available = false;
      updateBridgeUi();
      return;
    }
    pollBridge();
  }

  async function openLogin(platform) {
    if (!bridge.available) {
      showToast(tr("محرك الاستلام التلقائي غير متصل."), "error", 4000);
      return false;
    }
    const reply = await extensionRequest("openLogin", { platform: platform });
    if (!reply || !reply.ok) {
      showToast(tr("تعذر فتح صفحة تسجيل الدخول. تأكد من الاتصال بالإنترنت وجرّب مرة ثانية."), "error", 5200);
      return false;
    }
    const name = SOURCE_NAMES[platform] || tr("المتجر");
    showToast(tr("فتحنا صفحة دخول ") + name + tr(". سجّل دخولك ثم ارجع لغنيمة — راح نكمّل تلقائياً."), "info", 6400);
    scheduleBridgePoll(1500);
    return true;
  }

  async function connectAccounts(button) {
    if (!bridge.available || !bridge.status) return;
    const missing = SOURCE_ORDER.filter(function (platform) {
      return !(bridge.status.login && bridge.status.login[platform] === true);
    });
    if (!missing.length) {
      triggerClaimNow(false);
      return;
    }
    if (button) button.disabled = true;
    try {
      for (let i = 0; i < missing.length; i += 1) {
        const opened = await openLogin(missing[i]);
        if (!opened) break;
        if (i < missing.length - 1) await new Promise(function (resolve) { setTimeout(resolve, 550); });
      }
    } finally {
      if (button) button.disabled = false;
    }
  }

  // Opens a store page in a new window in the same Edge process that runs the
  // dashboard. This avoids the old server-side webbrowser call, which could
  // collide with an unrelated (elevated) Edge instance and open nothing.
  function openExternalTab(url) {
    if (!url) return false;
    let win = null;
    try {
      win = window.open(url, "_blank");
    } catch (err) {
      win = null;
    }
    if (!win) return false;
    try {
      win.opener = null;
    } catch (err) {
      /* the new window is cross-origin already; nothing else to harden */
    }
    return true;
  }

  function storeDeepLink(platform) {
    if (platform === "steam") return "https://store.steampowered.com/";
    if (platform === "gog") return "https://www.gog.com/en";
    if (platform === "indiegala") return "https://freebies.indiegala.com/";
    return "https://store.epicgames.com/en-US/free-games";
  }

  async function openStoreFor(platform, link) {
    const fallback = link || storeDeepLink(platform);
    if (!bridge.available) {
      if (!openExternalTab(fallback)) showToast(tr("المتصفح منع فتح النافذة. جرّب مرة ثانية."), "error", 4200);
      else showToast(tr("فتحنا المتجر في نافذة جديدة."), "info", 2800);
      return;
    }
    const extra = { platform: platform || "epic" };
    if (link) extra.link = link;
    const reply = await extensionRequest("openStore", extra);
    if (reply && reply.ok) {
      showToast(tr("فتحنا المتجر في نافذة جديدة."), "info", 2800);
      return;
    }
    if (!openExternalTab(fallback)) showToast(tr("تعذر فتح المتجر. جرّب مرة ثانية."), "error", 4200);
  }

  // Smart per-offer claim: asks the bundled engine to claim exactly this game
  // through the signed-in store session. The card shows "جاري الاستلام..." and
  // turns into "تم الاستلام تلقائياً" once the engine confirms or a store
  // warning cancels it.
  async function claimOffer(offerId, button) {
    const offer = state.offers.find(function (item) { return item.id === offerId; });
    if (!offer || isClaimed(offer) || bridge.pendingClaims.has(offerId)) return;
    if (offer.claimable === false) {
      showToast(tr("هذا العرض غير مدعوم للاستلام التلقائي. افتح صفحة المتجر واستلمه يدوياً."), "info", 5200);
      return;
    }
    if (!bridge.available || !bridge.status) {
      showToast(tr("محرك الاستلام التلقائي غير متصل. افتح المتجر واستلم يدوياً مؤقتاً."), "error", 5200);
      return;
    }
    if (bridge.status.isClaiming || bridge.triggerInFlight || bridge.pendingStart) {
      showToast(tr("الاستلام التلقائي شغال حالياً… انتظر شوي."), "info", 3400);
      return;
    }
    const platform = storeKey(offer);
    const login = bridge.status.login ? bridge.status.login[platform] : null;
    if (login === false) {
      showToast(tr("سجّل دخولك في ") + SOURCE_NAMES[platform] + tr(" أولاً — فتحنا لك صفحة الدخول."), "info", 5600);
      openLogin(platform);
      return;
    }
    if (button) button.disabled = true;
    // Register the attempt with the ledger first. The backend is the authority
    // on whether a claim may start (terminal, in progress, retry backoff, ended).
    const attemptId = newAttemptId();
    let attempt = null;
    try {
      attempt = await api("/api/claims/attempt", {
        method: "POST",
        body: { offer_id: offerId, attempt_id: attemptId },
      });
    } catch (error) {
      handleError(error);
      updateBridgeUi(true);
      return;
    }
    if (attempt && attempt.state) applyClaimState(attempt.state);
    if (!attempt || attempt.allowed !== true) {
      showToast(claimAttemptDeniedText(attempt && attempt.reason, attempt && attempt.retry_after_s), "info", 5200);
      updateBridgeUi(true);
      return;
    }
    bridge.pendingClaims.set(offerId, {
      title: localizeData(offer.title) || tr("عرض مجاني"),
      platform: platform,
      link: offer.url || "",
      startedAt: Date.now(),
      attemptId: attemptId,
      offerId: offerId,
      settling: false,
    });
    updateBridgeUi(true);
    let reply = null;
    try {
      reply = await extensionRequest("claimOffer", { platform: platform, link: offer.url || "" });
    } catch (err) {
      reply = { ok: false, error: String(err) };
    }
    if (!reply || !reply.ok) {
      const code = String((reply && reply.error) || "claim_failed");
      settlePendingClaim(offerId, bridge.pendingClaims.get(offerId), claimFailureFromEngine(code));
      if (code === "signed-out") {
        showToast(tr("سجّل دخولك في ") + SOURCE_NAMES[platform] + tr(" أولاً — فتحنا لك صفحة الدخول."), "info", 5600);
        openLogin(platform);
      } else if (code === "not-listed") {
        showToast(tr("«{title}» غير مدعوم للاستلام التلقائي (مثل بعض إضافات DLC). افتح صفحة العرض واستلمه يدوياً.", { title: offer.title || tr("العرض") }), "info", 6200);
      } else if (code === "busy") {
        showToast(tr("المحرك مشغول باستلام غيره… جرّب مرة ثانية بعد شوي."), "info", 3600);
      } else {
        const message =
          (code && tr(CLAIM_ERROR_COPY[code])) ||
          tr("تعذر بدء استلام «") + (localizeData(offer.title) || tr("العرض")) + tr("». جرّب مرة ثانية.");
        showToast(message, "error", 5600);
      }
      return;
    }
    if (reply.started) {
      showToast(tr("بدأنا استلام «") + (localizeData(offer.title) || tr("العرض")) + tr("»… راح نضيفها لحسابك."), "info", 4600);
      scheduleBridgePoll(700);
      updateBridgeUi(true);
      return;
    }
    if (reply.busy) {
      settlePendingClaim(offerId, bridge.pendingClaims.get(offerId), {
        state: "failed",
        code: "busy",
        message: "engine busy",
      });
      showToast(tr("المحرك مشغول باستلام غيره… جرّب مرة ثانية بعد شوي."), "info", 3600);
      return;
    }
    if (reply.already) {
      settlePendingClaim(offerId, bridge.pendingClaims.get(offerId), {
        state: "claimed",
        code: "engine-already",
        message: "already claimed by the engine",
      });
      showToast(tr("«{title}» مستلمة من قبل ✓", { title: offer.title || tr("العرض") }), "success", 4200);
      pollBridge();
      return;
    }
    // The bridge answered ok without a known outcome: release the attempt so
    // the offer is not stuck in "claiming" forever.
    bridge.pendingClaims.delete(offerId);
    updateBridgeUi(true);
  }

  // ------------------------------------------------------------------ toast / connection
  function showToast(message, type, timeout) {
    const stack = document.getElementById("toasts");
    if (!stack) return;
    const kind = type === "error" || type === "info" ? type : "success";
    const toast = document.createElement("div");
    toast.className = "toast " + kind;
    toast.setAttribute("role", kind === "error" ? "alert" : "status");
    const iconName = kind === "error" ? "alert" : kind === "info" ? "info" : "check";
    toast.innerHTML =
      '<span class="toast-icon" aria-hidden="true">' +
      icon(iconName) +
      "</span>" +
      '<div class="toast-text"></div>' +
      tr('<button type="button" class="toast-close" data-toast-close aria-label="إغلاق الإشعار">') +
      icon("close") +
      "</button>";
    toast.querySelector(".toast-text").textContent = String(message == null ? "" : message);
    stack.appendChild(toast);
    while (stack.children.length > 4) stack.removeChild(stack.firstElementChild);
    requestAnimationFrame(function () {
      toast.classList.add("is-visible");
    });
    const remove = function () {
      if (!toast.isConnected) return;
      toast.classList.add("is-leaving");
      toast.classList.remove("is-visible");
      setTimeout(function () {
        toast.remove();
      }, 260);
    };
    const closeBtn = toast.querySelector("[data-toast-close]");
    if (closeBtn) closeBtn.addEventListener("click", remove);
    setTimeout(remove, timeout || 5000);
  }

  function setConnectionBanner(message, visible) {
    const banner = document.getElementById("connectionBanner");
    const text = document.getElementById("connectionText");
    if (!banner || !text) return;
    if (visible) {
      text.textContent = message || tr("انقطع الاتصال بواجهة التطبيق.");
      banner.hidden = false;
    } else {
      banner.hidden = true;
    }
  }

  function handleError(error, fallback) {
    const message = (error && error.message) || fallback || tr("صار خطأ غير متوقع. جرّب مرة ثانية.");
    if (error && error.isNetwork) {
      state.connected = false;
      setConnectionBanner(message, true);
    }
    showToast(message, "error", 6500);
    return message;
  }

  // ------------------------------------------------------------------ sidebar
  function renderSidebar() {
    const active = activeOffers();
    const navOffers = document.getElementById("navOffersBadge");
    const navLibrary = document.getElementById("navLibraryBadge");
    if (navOffers) navOffers.textContent = String(active.length);
    if (navLibrary) navLibrary.textContent = String(state.offers.length);
    document.querySelectorAll(".nav-item[data-nav]").forEach(function (button) {
      const isActive = button.dataset.nav === state.view;
      button.classList.toggle("is-active", isActive);
      if (isActive) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });

    const scanEl = document.getElementById("sidebarScan");
    if (!scanEl) return;
    const statuses = Object.entries(state.source_status || {});
    const failed = statuses.filter(function (entry) {
      return entry[1] && !entry[1].ok;
    });
    const allFailed = statuses.length > 0 && failed.length === statuses.length;
    let pulseClass = "is-idle";
    let title = tr("لم يبدأ الفحص");
    let updated = "—";
    if (state.booting) {
      pulseClass = "is-loading";
      title = tr("جاري التجهيز");
      updated = tr("لحظة...");
    } else if (state.scanning) {
      pulseClass = "is-loading";
      title = tr("جاري فحص المتاجر");
      updated = tr("يدور الفحص الآن");
    } else if (statuses.length === 0) {
      title = tr("لم يبدأ الفحص");
      updated = tr("ما صار فحص بعد");
    } else if (allFailed) {
      pulseClass = "is-error";
      title = tr("تعذر الاتصال");
      updated = tr("آخر فحص ") + relativeTime(state.last_scan);
    } else if (failed.length > 0) {
      pulseClass = "is-warn";
      title = tr("تحديث جزئي");
      updated = tr("آخر فحص ") + relativeTime(state.last_scan);
    } else {
      pulseClass = "is-ok";
      title = tr("المتاجر متصلة");
      updated = tr("آخر فحص ") + relativeTime(state.last_scan);
    }
    const sourceRows = SOURCE_ORDER.map(function (source) {
      const info = state.source_status ? state.source_status[source] : null;
      const ok = !!(info && info.ok);
      const dotClass = info ? (ok ? "ok" : "error") : "";
      let resultText = "—";
      if (info) resultText = ok ? offerCount(info.count) : tr("تعذر");
      const errorText = info && !ok ? localizeServerError(info.error) || tr("تعذر الاتصال") : "";
      return (
        '<div class="scan-source" title="' +
        esc(errorText) +
        '"><span class="scan-source-name"><span class="source-dot ' +
        dotClass +
        '" aria-hidden="true"></span>' +
        esc(SOURCE_NAMES[source]) +
        '</span><span class="scan-source-result ' +
        (info && !ok ? "error" : "") +
        '">' +
        esc(resultText) +
        "</span></div>"
      );
    }).join("");
    let autoDot = "";
    let autoText = tr("جاري التجهيز...");
    const engineMode = bridgeMode();
    if (engineMode === "claiming") {
      autoDot = "ok";
      autoText = tr("يستلم الآن...");
    } else if (bridge.available && bridge.status && bridge.status.active === false) {
      autoDot = "warn";
      autoText = tr("متوقف");
    } else if (engineMode === "connect") {
      autoDot = "warn";
      autoText = tr("بانتظار الحسابات");
    } else if (engineMode === "ready" || engineMode === "done") {
      autoDot = "ok";
      autoText = tr("جاهز");
    } else if (engineMode === "manual") {
      autoDot = "error";
      autoText = tr("غير متصل");
    }
    const autoRow =
      tr('<div class="scan-source auto-engine-row" title="محرك الاستلام التلقائي"><span class="scan-source-name"><span class="source-dot ') +
      autoDot +
      tr('" aria-hidden="true"></span>الاستلام التلقائي</span><span class="scan-source-result') +
      (autoDot === "error" ? " error" : "") +
      '">' +
      esc(autoText) +
      "</span></div>";
    const disabled = state.scanning || state.booting;
    const refreshButton =
      '<button type="button" class="btn btn-primary scan-btn' +
      (state.scanning ? " is-loading" : "") +
      tr('" data-action="refresh" data-idle-label="تحديث العروض"') +
      (disabled ? " disabled" : "") +
      ">" +
      icon("refresh", "refresh-icon") +
      '<span data-refresh-label>' +
      (state.scanning ? tr("جاري التحديث...") : tr("تحديث العروض")) +
      "</span></button>";
    scanEl.innerHTML =
      '<div class="scan-head"><span class="scan-title"><span class="scan-pulse ' +
      pulseClass +
      '" aria-hidden="true"></span>' +
      esc(title) +
      '</span><span class="scan-updated">' +
      esc(updated) +
      "</span></div>" +
      '<div class="scan-sources">' +
      sourceRows +
      autoRow +
      "</div>" +
      refreshButton;
  }

  function syncRefreshControls() {
    document.querySelectorAll('[data-action="refresh"]').forEach(function (button) {
      const busy = state.scanning || state.booting;
      button.disabled = busy;
      button.classList.toggle("is-loading", state.scanning);
      const label = button.querySelector("[data-refresh-label]");
      if (label) {
        label.textContent = state.scanning ? tr("جاري التحديث...") : button.dataset.idleLabel || tr("تحديث العروض");
      }
    });
  }

  // ------------------------------------------------------------------ snippets
  function sectionHeading(title, count, note) {
    const countHtml = count === null || count === undefined ? "" : '<span class="section-count">' + esc(String(count)) + "</span>";
    const noteHtml = note ? '<span class="section-note">' + esc(note) + "</span>" : "";
    return (
      '<div class="section-heading"><div class="section-title-wrap"><h2>' +
      esc(title) +
      "</h2>" +
      countHtml +
      "</div>" +
      noteHtml +
      "</div>"
    );
  }

  function statCard(color, iconName, value, label, title) {
    return (
      '<div class="stat-card"' +
      (title ? ' title="' + esc(title) + '"' : "") +
      '><span class="stat-icon ' +
      color +
      '" aria-hidden="true">' +
      icon(iconName) +
      '</span><div class="stat-info"><div class="stat-value">' +
      value +
      '</div><div class="stat-label">' +
      esc(label) +
      "</div></div></div>"
    );
  }

  function chipButton(attribute, label, active, count) {
    const countHtml =
      count === undefined || count === null ? "" : '<span class="chip-count">' + esc(String(count)) + "</span>";
    return (
      '<button type="button" class="chip' +
      (active ? " is-active" : "") +
      '" ' +
      attribute +
      ' aria-pressed="' +
      (active ? "true" : "false") +
      '">' +
      esc(label) +
      countHtml +
      "</button>"
    );
  }

  function storeChips() {
    return SOURCE_ORDER.map(function (source) {
      const active = state.filters.stores.has(source);
      return (
        '<button type="button" class="chip store-chip' +
        (active ? " is-active" : "") +
        '" data-filter-store="' +
        source +
        '" aria-pressed="' +
        (active ? "true" : "false") +
        '"><span class="dot" aria-hidden="true"></span>' +
        esc(SOURCE_NAMES[source]) +
        "</button>"
      );
    }).join("");
  }

  function searchBox(placeholder) {
    const hasQuery = !!state.filters.query;
    return (
      '<div class="search-box">' +
      icon("search", "search-icon") +
      '<input id="searchInput" type="search" autocomplete="off" spellcheck="false" placeholder="' +
      esc(placeholder) +
      '" aria-label="' +
      esc(placeholder) +
      '" value="' +
      esc(state.filters.query) +
      '">' +
      tr('<button type="button" class="clear-search" id="clearSearch" data-action="clear-search" aria-label="مسح البحث"') +
      (hasQuery ? "" : " hidden") +
      ">" +
      icon("close") +
      "</button></div>"
    );
  }

  function offerSortOptions() {
    return [
      ["ending", tr("الأقرب انتهاءً")],
      ["newest", tr("الأحدث")],
      ["discount", tr("الأعلى خصماً")],
      ["title", tr("الاسم أ-ي")],
    ];
  }

  function librarySortOptions() {
    return [
      ["status", tr("حسب الحالة")],
      ["ending", tr("الأقرب انتهاءً")],
      ["newest", tr("الأحدث إضافة")],
      ["title", tr("الاسم أ-ي")],
    ];
  }

  function sortSelectHtml(id, current, options, label) {
    return (
      '<div class="select-wrap sort-select"><select id="' +
      id +
      '" class="select" aria-label="' +
      esc(label) +
      '">' +
      options
        .map(function (entry) {
          return (
            '<option value="' +
            entry[0] +
            '"' +
            (entry[0] === current ? " selected" : "") +
            ">" +
            esc(entry[1]) +
            "</option>"
          );
        })
        .join("") +
      "</select>" +
      icon("chevron") +
      "</div>"
    );
  }

  function offerSortNote() {
    const labels = { ending: tr("مرتبة حسب الأقرب انتهاءً"), newest: tr("مرتبة حسب الأحدث"), discount: tr("مرتبة حسب الخصم"), title: tr("مرتبة حسب الاسم") };
    return labels[state.filters.offerSort] || labels.ending;
  }

  function librarySortNote() {
    const labels = { status: tr("مرتبة حسب الحالة"), ending: tr("مرتبة حسب الأقرب انتهاءً"), newest: tr("مرتبة حسب الأحدث إضافة"), title: tr("مرتبة حسب الاسم") };
    return labels[state.filters.librarySort] || labels.status;
  }

  function emptyState(iconName, title, text, actions, small) {
    return (
      '<div class="empty-state"><div class="empty-icon" aria-hidden="true">' +
      icon(iconName) +
      '</div><h3 class="empty-title">' +
      esc(title) +
      '</h3><p class="empty-text">' +
      esc(text) +
      "</p>" +
      (actions ? '<div class="empty-actions">' + actions + "</div>" : "") +
      (small ? '<div class="empty-small">' + esc(small) + "</div>" : "") +
      "</div>"
    );
  }

  function skeletonList(count) {
    const cards = [];
    for (let i = 0; i < (count || 3); i += 1) {
      cards.push(
        '<div class="offer-card skeleton-card" aria-hidden="true"><div class="sk-lines">' +
          '<div class="sk sk-line sk-chip"></div><div class="sk sk-line sk-title"></div>' +
          '<div class="sk sk-line sk-desc"></div><div class="sk sk-line sk-desc sk-desc-short"></div>' +
          '<div class="sk sk-line sk-tags"></div><div class="sk sk-line sk-price"></div>' +
          '</div><div class="sk sk-media"></div></div>'
      );
    }
    return '<div class="offers-list skeleton-list">' + cards.join("") + "</div>";
  }

  function mediaHtml(image) {
    const safe = safeImage(image);
    return (
      '<div class="media-fallback' +
      (safe ? "" : " is-visible") +
      '" aria-hidden="true">' +
      icon("gamepad") +
      "</div>" +
      (safe
        ? '<img src="' +
          esc(safe) +
          '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-fallback="1">'
        : "") +
      '<div class="media-shade"></div>'
    );
  }

  function bindImages(root) {
    if (!root) return;
    root.querySelectorAll("img[data-fallback]").forEach(function (img) {
      if (img.dataset.fallbackBound === "1") return;
      img.dataset.fallbackBound = "1";
      const fail = function () {
        img.style.display = "none";
        const parent = img.parentElement;
        const fallback = parent ? parent.querySelector(".media-fallback") : null;
        if (fallback) fallback.classList.add("is-visible");
      };
      img.addEventListener("error", fail);
      if (img.complete && img.naturalWidth === 0) fail();
    });
  }

  function deadlineHtml(offer, now) {
    if (!offer.ends_at) {
      return '<span class="deadline">' + icon("clock") + tr("لفترة محدودة</span>");
    }
    const t = Date.parse(offer.ends_at);
    const urgent = Number.isFinite(t) && t > now && t - now <= 6 * 3600 * 1000;
    return (
      '<span class="deadline' +
      (urgent ? " is-urgent" : "") +
      '" title="' +
      esc(formatDateTime(offer.ends_at)) +
      '">' +
      icon("clock") +
      '<span data-deadline="' +
      esc(offer.ends_at) +
      '" data-deadline-kind="end">' +
      esc(deadlineLabel(offer.ends_at, now, "end")) +
      "</span></span>"
    );
  }

  function statusChip(status, autoClaimed) {
    const label = status === "claimed" && autoClaimed ? tr("تم الاستلام تلقائياً") : STATUS_LABELS[status] || tr("عرض");
    return '<span class="status-chip ' + status + '">' + esc(label) + "</span>";
  }

  function sourceNotice() {
    if (!state.loaded || state.scanning) return "";
    const entries = Object.entries(state.source_status || {});
    const failed = entries.filter(function (entry) {
      return entry[1] && !entry[1].ok;
    });
    if (!failed.length) return "";
    const allFailed = failed.length === entries.length;
    const failedNames = failed.map(function (entry) {
      return SOURCE_NAMES[entry[0]] || entry[0];
    });
    const parts = failed.map(function (entry) {
      return (SOURCE_NAMES[entry[0]] || entry[0]) + ": " + (localizeServerError(entry[1].error) || tr("تعذر الاتصال"));
    });
    return (
      '<div class="warning-banner' +
      (allFailed ? " is-error" : "") +
      '" role="status"><span class="banner-icon" aria-hidden="true">' +
      icon(allFailed ? "alert" : "info") +
      '</span><div class="banner-body"><p class="banner-title">' +
      esc(allFailed ? tr("تعذر تحديث المتاجر") : tr("تعذر تحديث ") + joinAnd(failedNames)) +
      '</p><p class="banner-text">' +
      esc(parts.join(" • ")) +
      ". " +
      esc(state.offers.length ? tr("نعرض لك آخر نتيجة محفوظة.") : tr("جرّب التحديث بعد قليل.")) +
      tr('</p></div><button type="button" class="btn btn-secondary btn-small banner-action" data-action="retry">إعادة المحاولة</button></div>')
    );
  }

  // ------------------------------------------------------------------ offers view
  function bridgeStatusPill(mode) {
    const map = {
      checking: ["is-idle", tr("جاري تجهيز المحرك")],
      manual: ["is-error", tr("الاستلام التلقائي غير متصل")],
      connect: ["is-warn", tr("يحتاج ربط الحسابات")],
      claiming: ["is-loading", tr("يستلم الآن")],
      ready: ["is-ok", tr("جاهز للاستلام")],
      done: ["is-ok", tr("كل شي مستلم")],
    };
    const entry = map[mode] || map.checking;
    return (
      '<span class="auto-status-pill ' +
      entry[0] +
      '"><span class="auto-status-dot" aria-hidden="true"></span>' +
      esc(entry[1]) +
      "</span>"
    );
  }

  function accountChipsHtml() {
    if (!bridge.available || !bridge.status) return "";
    const login = bridge.status.login || {};
    return (
      tr('<div class="account-chips" aria-label="حسابات المتاجر">') +
      SOURCE_ORDER.map(function (source) {
        const connected = login[source] === true;
        const name = SOURCE_NAMES[source];
        if (connected) {
          return (
            '<span class="account-chip is-on"><span class="source-dot ok" aria-hidden="true"></span><span class="account-name">' +
            esc(name) +
            '</span><span class="account-state">' +
            icon("check") +
            tr("متصل</span></span>")
          );
        }
        return (
          '<button type="button" class="account-chip is-off" data-action="login" data-platform="' +
          source +
          '"><span class="source-dot" aria-hidden="true"></span><span class="account-name">' +
          esc(name) +
          '</span><span class="account-state">' +
          icon("login") +
          tr("سجّل الدخول</span></button>")
        );
      }).join("") +
      "</div>"
    );
  }

  function claimProgressHtml(mode) {
    if (mode !== "claiming") return "";
    const progress = bridge.status && bridge.status.claimProgress;
    const pending = Array.from(bridge.pendingClaims.values());
    const label = progress
      ? tr("جاري استلام العرض ") + progress.current + tr(" من ") + progress.total
      : pending.length === 1
        ? tr("جاري استلام: ") + pending[0].title
        : pending.length > 1
          ? tr("جاري استلام ") + pending.length + tr(" ألعاب…")
          : tr("جاري فحص المتاجر واستلام المجاني…");
    const fill = progress
      ? '<span class="claim-progress-fill" style="width:' +
        Math.min(100, Math.round((progress.current / progress.total) * 100)) +
        '%"></span>'
      : '<span class="claim-progress-fill is-indeterminate"></span>';
    return (
      '<div class="claim-progress" role="status"><div class="claim-progress-head"><span>' +
      esc(label) +
      tr("</span><span>العملية تكمل بالخلفية</span></div>") +
      '<div class="claim-progress-bar">' +
      fill +
      "</div></div>"
    );
  }

  function extensionNotice() {
    if (!bridge.checked) return "";
    if (!bridge.available) {
      const unauthorized = bridge.error === "unauthorized";
      return (
        '<div class="warning-banner is-error" role="status"><span class="banner-icon" aria-hidden="true">' +
        icon("alert") +
        '</span><div class="banner-body"><p class="banner-title">' +
        (unauthorized ? tr("المحرك رفض اتصال الواجهة") : tr("الاستلام التلقائي غير متصل")) +
        '</p><p class="banner-text">' +
        (unauthorized
          ? tr("توكن الجسر غير متطابق. سكّر نوافذ غنيمة كلها ثم افتحها من أيقونة «غنيمة» على سطح المكتب. تقدر مؤقتاً تفتح العروض وتستلمها يدوياً.")
          : tr("محرك الاستلام المحلي ما اشتغل. سكّر نوافذ غنيمة ثم افتحها من أيقونة «غنيمة» على سطح المكتب. تقدر مؤقتاً تفتح العروض وتستلمها يدوياً.")) +
        "</p></div></div>"
      );
    }
    const status = bridge.status;
    const missingStores = bridge.stores
      ? SOURCE_ORDER.filter(function (source) { return bridge.stores[source] === false; })
      : [];
    const storeNotice = missingStores.length
      ? '<div class="warning-banner" role="status"><span class="banner-icon" aria-hidden="true">' +
        icon("info") +
        tr('</span><div class="banner-body"><p class="banner-title">متاجر غير مفعّلة داخل المحرك</p><p class="banner-text">') +
      esc(joinAnd(missingStores.map(function (source) { return SOURCE_NAMES[source] || source; }))) +
        tr(" — سكّر نوافذ غنيمة كلها ثم افتحها من أيقونة «غنيمة» على سطح المكتب.</p></div></div>")
      : "";
    if (!status || !status.health) return storeNotice;
    const issues = [];
    SOURCE_ORDER.forEach(function (source) {
      ["claim", "check"].forEach(function (stage) {
        const entry = status.health[source] ? status.health[source][stage] : null;
        if (entry && entry.problem) {
          issues.push({ source: source, stage: stage, problem: entry.problem, game: entry.game || null });
        }
      });
    });
    if (!issues.length) return storeNotice;
    const priority = ["captcha", "action", "unfinished", "notFree", "network", "changed"];
    issues.sort(function (a, b) { return priority.indexOf(a.problem) - priority.indexOf(b.problem); });
    const top = issues[0];
    let offerLink = "";
    if (top.stage === "claim" && top.game) {
      const match = state.offers.find(function (offer) {
        return storeKey(offer) === top.source && claimKeyForOffer(offer) === top.game;
      });
      if (match && match.url) offerLink = match.url;
    }
    const copy = claimProblemCopy(top.problem);
    const who = SOURCE_NAMES[top.source] || tr("المتجر");
    const needsStore = top.problem === "captcha" || top.problem === "action" || top.problem === "changed";
    const needsRetry = top.problem !== "changed";
    const actions =
      (needsStore
        ? '<button type="button" class="btn btn-secondary btn-small" data-action="open-store" data-platform="' +
          top.source +
          '" data-link="' +
          esc(offerLink) +
          '">' +
          icon("external") +
          tr("فتح ") +
          esc(who) +
          "</button>"
        : "") +
      (needsRetry
        ? '<button type="button" class="btn btn-secondary btn-small" data-action="claim-now">' +
          icon("refresh") +
          tr("إعادة المحاولة</button>")
        : "");
    return (
      storeNotice +
      '<div class="warning-banner' +
      (top.problem === "network" ? "" : " is-error") +
      '" role="status"><span class="banner-icon" aria-hidden="true">' +
      icon(top.problem === "network" ? "info" : "alert") +
      '</span><div class="banner-body"><p class="banner-title">' +
      esc(copy[0] + " — " + who) +
      '</p><p class="banner-text">' +
      esc(copy[1]) +
      "</p></div>" +
      (actions ? '<div class="banner-actions">' + actions + "</div>" : "") +
      "</div>"
    );
  }

  function onboardingHtml(now) {
    if (!state.loaded || state.settings.onboarding_dismissed) return "";
    const login = bridge.available && bridge.status && bridge.status.login ? bridge.status.login : {};
    const signedIn = bridge.available && SOURCE_ORDER.some(function (source) { return login[source] === true; });
    const manualOnly = bridge.checked && !bridge.available;
    const firstStepDone = signedIn || manualOnly;
    const scanned =
      state.offers.length > 0 ||
      !!state.last_scan ||
      SOURCE_ORDER.some(function (source) {
        const info = state.source_status ? state.source_status[source] : null;
        return !!(info && info.ok);
      });
    const claimed = Object.keys(state.claims || {}).some(function (id) {
      const item = state.claims[id];
      const name = item && item.state;
      return name === "claimed" || name === "verified" || name === "unverified" || name === "manual";
    });
    const claimableUnclaimed = activeOffers(now).some(function (offer) {
      return !isClaimed(offer) && offer.claimable !== false;
    });
    const step = function (done, number, title, text, action) {
      return (
        '<li class="onboarding-step' +
        (done ? " is-done" : "") +
        '"><span class="onboarding-step-num" aria-hidden="true">' +
        (done ? icon("check") : number) +
        '</span><div class="onboarding-step-copy"><strong>' +
        esc(title) +
        "</strong><p>" +
        esc(text) +
        "</p></div>" +
        (action || "") +
        "</li>"
      );
    };
    const connectAction =
      !signedIn && bridge.available
        ? '<button type="button" class="btn btn-primary btn-small" data-action="connect-accounts">' +
          icon("login") +
          tr("تسجيل الدخول</button>")
        : "";
    const scanAction = !scanned
      ? '<button type="button" class="btn btn-secondary btn-small" data-action="refresh">' +
        icon("refresh") +
        tr("فحص العروض</button>")
      : "";
    const claimAction =
      !claimed && claimableUnclaimed && bridge.available
        ? '<button type="button" class="btn btn-primary btn-small" data-action="claim-now">' +
          icon("gift") +
          tr("استلام الكل</button>")
        : "";
    return (
      tr('<section class="onboarding-card" aria-labelledby="onboarding-title">') +
      tr('<div class="onboarding-head"><div><span class="onboarding-kicker">ابدأ هنا</span>') +
      tr('<h2 class="onboarding-title" id="onboarding-title">ثلاث خطوات وتصير جاهز.</h2>') +
      tr('<p class="onboarding-desc">غنيمة تستلم عنك العروض المجانية. خلّص الخطوات مرة وحدة، وبعدها خليها علينا.</p></div>') +
      '<button type="button" class="btn btn-secondary btn-small" data-action="dismiss-onboarding">' +
      icon("close") +
      tr("إخفاء الدليل</button></div>") +
      '<ol class="onboarding-steps">' +
      step(
        firstStepDone,
        "1",
        tr("سجّل دخولك للمتاجر"),
        manualOnly
          ? tr("المحرك غير متصل حالياً؛ تقدر تفتح المتاجر وتستلم يدوياً. جرّب إعادة فتح التطبيق من الاختصار.")
          : tr("سجّل مرة وحدة في المتاجر التي تستخدمها: Epic Games وSteam وGOG وIndieGala. كلمات مرورك لا تمر عبر غنيمة."),
        connectAction
      ) +
      step(
        scanned,
        "2",
        tr("افحص العروض المجانية"),
        tr("اضغط فحص، أو خلي التحديث التلقائي يجيب كل عرض مجاني جديد إلى مكتبتك."),
        scanAction
      ) +
      step(
        claimed,
        "3",
        tr("استلم أول لعبة"),
        claimableUnclaimed
          ? tr("اضغط استلام الكل أو استلم لعبة بعينها من بطاقتها. تقدر تتابع النتيجة في النشاط والسجل.")
          : tr("أول ما يظهر عرض قابل للاستلام اضغط استلم. النتيجة الحقيقية تظهر في مكتبتك ونشاطك."),
        claimAction
      ) +
      tr('</ol><p class="onboarding-note">') +
      icon("info") +
      (state.settings.background_mode
        ? tr("وضع الخلفية مفعّل: تقدر تخفي النافذة أو تسكّرها وتبقى غنيمة شغالة من شريط النظام. للإيقاف الكامل اختر «خروج» من أيقونته.")
        : tr("أبقِ نافذة غنيمة مفتوحة؛ إغلاقها يوقف الاستلام التلقائي.")) +
      "</p></section>"
    );
  }

  function renderOffersView() {
    const now = Date.now();
    const active = activeOffers(now);
    const unclaimed = active.filter(function (offer) { return !isClaimed(offer); });
    const saved = active.reduce(function (total, offer) {
      const value = Number(offer.old_price);
      return total + (Number.isFinite(value) && value > 0 ? value : 0);
    }, 0);
    const counts = libraryCounts(now);
    const mode = bridgeMode(now);
    const scanNote = state.scanning
      ? tr("جاري الفحص الآن...")
      : offerSortNote();
    const openAllDisabled = unclaimed.length === 0 ? " disabled" : "";
    const unsupportedUnclaimed = active.filter(function (offer) {
      return !isClaimed(offer) && offer.claimable === false;
    });
    const refreshDisabled = state.scanning || state.booting ? " disabled" : "";
    const refreshButton =
      '<button type="button" class="btn btn-primary' +
      (state.scanning ? " is-loading" : "") +
      tr('" data-action="refresh" data-idle-label="تحديث العروض"') +
      refreshDisabled +
      ">" +
      icon("refresh", "refresh-icon") +
      '<span data-refresh-label>' +
      (state.scanning ? tr("جاري التحديث...") : tr("تحديث العروض")) +
      "</span></button>";
    let eyebrowText = tr("استلام تلقائي • مباشر");
    let sub = "";
    let actions = "";
    if (mode === "checking") {
      sub = tr("جاري تجهيز محرك الاستلام التلقائي…");
      actions =
        '<button type="button" class="btn btn-primary is-loading" disabled>' +
        icon("refresh", "refresh-icon") +
        tr("جاري التجهيز...</button>");
    } else if (mode === "manual") {
      eyebrowText = tr("اكتشاف • حفظ • استلام يدوي");
      sub = tr("نتابع Epic Games وSteam وGOG وIndieGala ونضيف كل عرض لمكتبتك. محرك الاستلام التلقائي مو متصل حالياً؛ تقدر تستخدم الأزرار اليدوية.");
      actions =
        refreshButton +
        '<button type="button" class="btn btn-secondary" data-action="open-all"' +
        openAllDisabled +
        ">" +
        icon("external") +
        tr("فتح الكل للاستلام</button>");
    } else if (mode === "connect") {
      const login = (bridge.status && bridge.status.login) || {};
      const missing = SOURCE_ORDER.filter(function (source) { return login[source] !== true; }).map(function (source) {
        return SOURCE_NAMES[source];
      });
      sub =
        tr("اربط حساباتك مرة وحدة (") +
        joinAnd(missing) +
        tr("). بعدها غنيمة تستلم كل لعبة تصير مجانية وتضيفها لحسابك بدون ما تفتح شي.");
      actions =
        '<button type="button" class="btn btn-primary" data-action="connect-accounts">' +
        icon("login") +
        tr("سجّل دخولك مرة وحدة</button>");
    } else if (mode === "claiming") {
      sub = tr("لا تسكّر النافذة… غنيمة تفحص المتاجر وتستلم الألعاب المجانية الآن. تقدر تقلّل النافذة وتكمّل شغلك.");
      actions =
        '<button type="button" class="btn btn-primary is-loading" disabled>' +
        icon("refresh", "refresh-icon") +
        tr("جاري الاستلام...</button>");
    } else if (mode === "ready") {
      sub = tr("حساباتك جاهزة. اضغط الزر واستلم المجاني الموجود الآن، أو خليها علينا — نفحص المتاجر تلقائياً على طول.");
      actions =
        tr('<button type="button" class="btn btn-primary" data-action="claim-now" title="استلم كل العروض المجانية النشطة">') +
        icon("gift") +
        tr("استلام الكل (") +
        unclaimed.length +
        ")</button>";
    } else {
      sub = unsupportedUnclaimed.length
        ? tr("ما في عروض مدعومة للاستلام التلقائي حالياً. العروض غير المدعومة تبقى متاحة للفتح والاستلام اليدوي.")
        : tr("كل العروض المجانية الحالية صارت في حسابك. أول ما يظهر عرض جديد راح نستلمه تلقائياً.");
      actions =
        '<button type="button" class="btn btn-secondary" data-action="claim-now">' +
        icon("refresh") +
        tr("فحص مرة ثانية</button>");
    }
    return (
      extensionNotice() +
      (active.length ? sourceNotice() : "") +
      onboardingHtml(now) +
      '<section class="hero hero-auto mode-' +
      mode +
      '"><div class="hero-copy"><div class="hero-topline"><span class="eyebrow">' +
      icon("bolt") +
      esc(eyebrowText) +
      "</span>" +
      bridgeStatusPill(mode) +
      "</div>" +
      tr('<h1>ألعاب مجانية <span class="grad-text">تجيك وحدها.</span></h1>') +
      '<p class="hero-sub">' +
      esc(sub) +
      "</p>" +
      '<div class="hero-actions">' +
      actions +
      "</div>" +
      accountChipsHtml() +
      claimProgressHtml(mode) +
      '</div><div class="hero-visual" aria-hidden="true">' +
      HERO_SVG +
      "</div></section>" +
      tr('<section class="stats-grid" aria-label="ملخص العروض">') +
      statCard("mint", "gamepad", esc(String(active.length)), tr("عروض نشطة الآن")) +
      statCard("gold", "tag", esc(formatMoney(saved) || "$0.00"), tr("قيمة العروض الأصلية"), tr("مجموع الأسعار الأصلية المتوفرة للعروض النشطة. السعر الأصلي لبعض عروض Epic قد يكون غير معلن.")) +
      statCard("blue", "layers", esc(String(state.offers.length)), tr("إجمالي مكتبتك")) +
      statCard("violet", "check", esc(String(counts.claimed)), tr("تم استلامها")) +
      "</section>" +
      buildOffersToolbar(now) +
      '<div id="offersResults">' +
      offersResultsHtml(now, scanNote) +
      "</div>" +
      upcomingHtml(now)
    );
  }

  function buildOffersToolbar(now) {
    const active = activeOffers(now);
    const counts = { all: active.length, game: 0, dlc: 0, other: 0 };
    active.forEach(function (offer) {
      counts[typeCategory(offer)] += 1;
    });
    const typeChips = [
      ["all", tr("الكل")],
      ["game", tr("ألعاب")],
      ["dlc", tr("إضافات")],
      ["other", tr("أخرى")],
    ]
      .map(function (entry) {
        return chipButton('data-filter-type="' + entry[0] + '"', entry[1], state.filters.type === entry[0], counts[entry[0]]);
      })
      .join("");
    return (
      '<div class="toolbar">' +
      searchBox(tr("ابحث باسم اللعبة أو الوصف...")) +
      tr('<div class="filter-groups"><div class="filter-group" role="group" aria-label="نوع العرض">') +
      typeChips +
      tr('</div><div class="filter-group" role="group" aria-label="المتجر">') +
      storeChips() +
      "</div>" +
      sortSelectHtml("offerSortSelect", state.filters.offerSort, offerSortOptions(), tr("ترتيب العروض")) +
      "</div></div>"
    );
  }

  function offersResultsHtml(now, scanNote) {
    const active = activeOffers(now);
    if (state.booting || (state.scanning && active.length === 0)) {
      return (
        sectionHeading(tr("جاري البحث عن العروض"), null, state.scanning ? tr("نتابع المتاجر الآن...") : tr("نفحص المتاجر الآن...")) +
        skeletonList(3)
      );
    }
    if (active.length === 0) {
      const entries = Object.entries(state.source_status || {});
      const allFailed = entries.length > 0 && entries.every(function (entry) {
        return entry[1] && !entry[1].ok;
      });
      const retry = '<button type="button" class="btn btn-primary" data-action="retry">' + icon("refresh") + tr("إعادة الفحص</button>");
      if (allFailed) {
        return emptyState(
          "alert",
          tr("ما قدرنا نتصل بالمتاجر حالياً"),
          tr("تعذر تحديث المتاجر. تأكد من اتصالك بالإنترنت ثم أعد المحاولة. إذا كان عندك عروض محفوظة سابقة، راح تلقاها في مكتبتك."),
          retry + '<button type="button" class="btn btn-secondary" data-nav="library">' + icon("layers") + tr("فتح مكتبتي</button>")
        );
      }
      const oldCount = state.offers.length;
      const text = oldCount
        ? IS_EN
          ? "No active offers right now. " + savedOffersPhrase(oldCount) + " in your library from earlier scans, and a new offer will be added automatically as soon as it appears."
          : tr("ما في عروض نشطة حالياً. ") + savedOffersPhrase(oldCount) + tr(" في مكتبتك من فحوصات سابقة، وأول ما يظهر عرض جديد راح يضاف تلقائياً.")
        : tr("فحصنا المتاجر وما لقينا عروضاً صفرية حالياً. أول ما يظهر عرض مجاني راح يضاف إلى مكتبتك تلقائياً.");
      return emptyState(
        "gift",
        tr("ما في عروض صفرية حالياً"),
        text,
        retry + (oldCount ? '<button type="button" class="btn btn-secondary" data-nav="library">' + icon("layers") + tr("فتح مكتبتي</button>") : ""),
        tr("العروض المجانية الدائمة غير المحدودة لا تُحسب هنا؛ نتابع فقط العروض والخصومات التي تخفض السعر إلى صفر.")
      );
    }
    const list = filteredActiveOffers(now);
    const hasFilters = !!normalize(state.filters.query) || state.filters.type !== "all" || state.filters.stores.size < SOURCE_ORDER.length;
    const heading = sectionHeading(tr("العروض المتاحة"), list.length, scanNote);
    if (!list.length) {
      return (
        heading +
        emptyState(
          "search",
          hasFilters ? tr("ما لقينا عروض مطابقة") : tr("ما في عروض مطابقة"),
          tr("جرّب كلمة بحث ثانية أو وسّع الفلاتر والمتاجر."),
          hasFilters
            ? '<button type="button" class="btn btn-primary" data-action="clear-filters">' + icon("refresh") + tr("مسح كل الفلاتر</button>")
            : ""
        )
      );
    }
    return (
      heading +
      '<div class="offers-list">' +
      list.map(function (offer) { return offerCardHtml(offer, now); }).join("") +
      "</div>"
    );
  }

  function priceHtml(offer) {
    const old = Number(offer.old_price);
    const hasOld = Number.isFinite(old) && old > 0;
    return (
      '<div class="price-block" title="' +
      esc(hasOld ? tr("السعر الأصلي قبل العرض") : tr("السعر الأصلي غير معلن من المتجر")) +
      '">' +
      (hasOld ? '<span class="price-old">' + esc(formatMoney(old)) + "</span>" : "") +
      tr('<span class="price-now">مجاناً') +
      (hasOld ? tr('<span class="save-pill">وفّر 100%</span>') : "") +
      "</span></div>"
    );
  }

  function offerActionButtonsHtml(offer, now, claimed, autoClaimed) {
    const hasBridge = bridge.available && !!bridge.status;
    const live = isLive(offer, now);
    const claim = claimForOffer(offer);
    const claimState = claim ? claim.state : "";
    const platform = storeKey(offer);
    const login = hasBridge && bridge.status.login ? bridge.status.login[platform] : null;
    const openButton = offer.url
      ? '<button type="button" class="btn ' +
        (hasBridge || claimed ? "btn-secondary" : "btn-primary") +
        ' btn-small" data-action="open" data-id="' +
        esc(offer.id) +
        '">' +
        icon("external") +
        (claimed || hasBridge ? tr("فتح الصفحة") : tr("فتح المتجر")) +
        "</button>"
      : "";
    let claimButton = "";
    const busy =
      hasBridge && bridge.status && (bridge.status.isClaiming || bridge.triggerInFlight || bridge.pendingStart);
    const pendingHere = bridge.pendingClaims.has(offer.id);
    const terminalClaim = claimState === "verified" || claimState === "unverified" || claimState === "claimed" || claimState === "manual";
    if (offer.claimable === false && !terminalClaim && !claimed && !autoClaimed) {
      return (
        openButton +
        '<span class="capability-note">' +
        icon("info") +
        tr("استلام يدوي فقط") +
        "</span>"
      );
    }
    if (claimState === "failed") {
      if (hasBridge && live) {
        if (pendingHere) claimButton = claimLoadingButtonHtml(tr("جاري الاستلام..."));
        else if (!claimRetryDue(claim, now)) claimButton = claimRetryWaitButtonHtml(offer, claim, now);
        else if (busy) claimButton = claimLoadingButtonHtml(tr("يستلم الآن..."));
        else if (login === false) claimButton = claimLoginButtonHtml(platform);
        else claimButton = claimRetryButtonHtml(offer);
      }
    } else if (claimState === "needs_login") {
      if (hasBridge && live) {
        if (pendingHere) claimButton = claimLoadingButtonHtml(tr("جاري الاستلام..."));
        else if (busy) claimButton = claimLoadingButtonHtml(tr("يستلم الآن..."));
        else if (login === true) claimButton = claimRetryButtonHtml(offer);
        else claimButton = claimLoginButtonHtml(platform);
      } else if (login !== true) {
        claimButton = claimLoginButtonHtml(platform);
      }
    } else if (claimState === "pending" && hasBridge && live) {
      if (pendingHere || !claimPendingStale(claim, now)) claimButton = claimLoadingButtonHtml(tr("جاري الاستلام..."));
      else claimButton = claimRetryButtonHtml(offer);
    } else if (claimState === "manual") {
      claimButton =
        '<button type="button" class="btn btn-secondary btn-small is-claimed" data-action="claim" data-id="' +
        esc(offer.id) +
        '" data-claimed="true" aria-pressed="true" title="' +
        esc(tr("اضغط لإلغاء تحديد الاستلام")) +
        '">' +
        icon("check") +
        esc(tr("معلّمة يدوياً")) +
        "</button>";
    } else if (claimState === "verified" || claimState === "unverified" || claimState === "claimed") {
      if (autoClaimed && claimState !== "verified") {
        claimButton =
          '<button type="button" class="btn btn-secondary btn-small is-claimed btn-auto-claimed" disabled title="' +
          esc(tr("استلمتها غنيمة تلقائياً")) +
          '">' +
          icon("check") +
          esc(tr("تم الاستلام تلقائياً")) +
          "</button>";
      } else if (claimState === "verified") {
        claimButton =
          '<button type="button" class="btn btn-secondary btn-small is-claimed" disabled title="' +
          esc(tr("المتجر أكد إن اللعبة بمكتبتك")) +
          '">' +
          icon("shield") +
          esc(tr("مؤكدة")) +
          "</button>";
      } else if (hasBridge) {
        claimButton =
          '<button type="button" class="btn btn-secondary btn-small is-claimed" disabled title="' +
          esc(claimState === "unverified" ? tr("المتجر قبل الاستلام، لكن ما تأكدنا إن اللعبة بمكتبتك.") : tr("العرض مستلم")) +
          '">' +
          icon("check") +
          esc(claimState === "unverified" ? tr("مستلمة — غير مؤكدة") : tr("تم الاستلام")) +
          "</button>";
      } else {
        claimButton =
          '<button type="button" class="btn btn-secondary btn-small is-claimed" data-action="claim" data-id="' +
          esc(offer.id) +
          '" data-claimed="true" aria-pressed="true" title="' +
          esc(tr("اضغط لإلغاء تحديد الاستلام")) +
          '">' +
          icon("check") +
          esc(tr("تم الاستلام")) +
          "</button>";
      }
    } else if (autoClaimed) {
      claimButton =
        tr('<button type="button" class="btn btn-secondary btn-small is-claimed btn-auto-claimed" disabled title="استلمتها غنيمة تلقائياً">') +
        icon("check") +
        tr("تم الاستلام تلقائياً</button>");
    } else if (claimed) {
      if (hasBridge) {
        claimButton =
          tr('<button type="button" class="btn btn-secondary btn-small is-claimed" disabled title="العرض مستلم">') +
          icon("check") +
          tr("تم الاستلام</button>");
      } else {
        claimButton =
          '<button type="button" class="btn btn-secondary btn-small is-claimed" data-action="claim" data-id="' +
          esc(offer.id) +
          tr('" data-claimed="true" aria-pressed="true" title="اضغط لإلغاء تحديد الاستلام">') +
          icon("check") +
          tr("تم الاستلام</button>");
      }
    } else if (hasBridge && live) {
      if (bridge.pendingClaims.has(offer.id)) {
        claimButton =
          '<button type="button" class="btn btn-primary btn-small is-loading" disabled>' +
          icon("refresh", "refresh-icon") +
          tr("جاري الاستلام...</button>");
      } else if (busy) {
        claimButton =
          '<button type="button" class="btn btn-primary btn-small is-loading" disabled>' +
          icon("refresh", "refresh-icon") +
          tr("يستلم الآن...</button>");
      } else {
        claimButton =
          '<button type="button" class="btn btn-primary btn-small btn-smart-claim" data-action="claim-offer" data-id="' +
          esc(offer.id) +
          tr('" title="استلم اللعبة الآن وأضفها لحسابك">') +
          icon("gift") +
          tr("استلم</button>");
      }
    } else if (!hasBridge) {
      claimButton =
        '<button type="button" class="btn btn-secondary btn-small" data-action="claim" data-id="' +
        esc(offer.id) +
        tr('" data-claimed="false" aria-pressed="false" title="علّم العرض بعد ما تستلمه من المتجر">') +
        icon("check") +
        tr("تحديد كمستلمة</button>");
    }
    // The smart claim leads when the engine is connected; in the manual
    // fallback the store button leads.
    return hasBridge && claimButton ? claimButton + openButton : openButton + claimButton;
  }

  function offerCardHtml(offer, now) {
    const source = storeKey(offer);
    const claimed = isClaimed(offer);
    const autoClaimed = isAutoClaimed(offer);
    const discount = Math.round(Number(offer.discount_percent) || 100);
    const desc = offer.description
      ? localizeData(offer.description)
      : tr("عرض مجاني لفترة محدودة على ") + sourceLabel(offer) + ".";
    const actionButtons = offerActionButtonsHtml(offer, now, claimed, autoClaimed);
    return (
      '<article class="offer-card' +
      (claimed ? " is-claimed" : "") +
      '" data-offer-id="' +
      esc(offer.id) +
      '">' +
      '<div class="offer-content"><div class="offer-meta"><div class="meta-right">' +
      (claimStateChip(offer, claimForOffer(offer), now) ||
        '<span class="status-chip ' +
          (claimed ? "claimed" : "available") +
          '">' +
          (autoClaimed ? tr("تم الاستلام تلقائياً") : claimed ? tr("تم الاستلام") : tr("متاح الآن")) +
          "</span>") +
      '<span class="tag type">' +
      esc(tr(offer.type_label) || typeLabel(offer.offer_type)) +
      "</span></div>" +
      deadlineHtml(offer, now) +
      "</div>" +
      '<h3 class="offer-title" dir="auto">' +
      esc(localizeData(offer.title) || tr("عرض مجاني")) +
      "</h3>" +
      '<p class="offer-desc" dir="auto">' +
      esc(desc) +
      "</p>" +
      '<div class="offer-tags"><span class="tag">' +
      esc(sourceLabel(offer)) +
      "</span>" +
      (offer.developer ? tr('<span class="tag dev" dir="auto" title="المطور">') + esc(offer.developer) + "</span>" : "") +
      "</div>" +
      '<div class="offer-footer">' +
      priceHtml(offer) +
      '<div class="offer-actions">' +
      actionButtons +
      "</div></div></div>" +
      '<div class="offer-media">' +
      mediaHtml(offer.image) +
      '<span class="discount-badge">-' +
      esc(String(discount)) +
      '%</span><span class="store-badge ' +
      source +
      '">' +
      (source === "steam" ? "STEAM" : source === "gog" ? "GOG" : source === "indiegala" ? "INDIEGALA" : "EPIC GAMES") +
      "</span></div></article>"
    );
  }

  function upcomingHtml(now) {
    if (!state.upcoming || !state.upcoming.length) return "";
    const cards = state.upcoming.map(function (item) {
      const startText = item.starts_at ? tr("يبدأ ") + formatDateTime(item.starts_at) : tr("موعد الإتاحة قريباً");
      const countdown = item.starts_at
        ? '<span class="upcoming-countdown" data-deadline="' +
          esc(item.starts_at) +
          '" data-deadline-kind="start" title="' +
          esc(formatDateTime(item.starts_at)) +
          '">' +
          esc(deadlineLabel(item.starts_at, now, "start")) +
          "</span>"
        : "";
      return (
        '<article class="upcoming-card"><span class="upcoming-icon" aria-hidden="true">' +
        icon("hourglass") +
        '</span><div class="upcoming-body"><span class="upcoming-tag">' +
        icon("sparkles") +
        tr("قريباً على ") +
        esc(sourceLabel(item)) +
        '</span><h3 class="upcoming-title" dir="auto">' +
      esc(localizeData(item.title) || tr("عرض قادم")) +
        '</h3><p class="upcoming-text">' +
        esc(startText) +
        tr(" — نضيفه تلقائياً إلى مكتبتك أول ما يبدأ.</p></div>") +
        countdown +
        "</article>"
      );
    }).join("");
    return (
      tr('<section class="upcoming-section" aria-label="عروض قادمة">') +
      sectionHeading(tr("قادم قريباً"), state.upcoming.length, tr("نضيفه تلقائياً لمكتبتك أول ما يبدأ")) +
      '<div class="upcoming-list">' +
      cards +
      "</div></section>"
    );
  }

  // ------------------------------------------------------------------ library view
  function renderLibraryView() {
    const now = Date.now();
    const counts = libraryCounts(now);
    const notice = state.offers.length ? sourceNotice() : "";
    return (
      notice +
      tr('<div class="page-head"><div class="page-head-copy"><div class="page-eyebrow">مكتبتك</div>') +
      tr("<h1>كل عرض وصل، محفوظ عندك.</h1>") +
      tr("<p>أي عرض مجاني يكتشفه التطبيق ينضاف هنا تلقائياً. إذا ربطت حساباتك، غنيمة تستلمه وتحدّث حالته لحالها — وتبقى محفوظة حتى بعد ما ينتهي العرض.</p></div></div>") +
      tr('<section class="stats-grid library-stats" aria-label="ملخص المكتبة">') +
      statCard("mint", "gift", esc(String(counts.available)), tr("متاحة للاستلام")) +
      statCard("blue", "check", esc(String(counts.claimed)), tr("تم استلامها")) +
      statCard("gray", "hourglass", esc(String(counts.ended)), tr("انتهت دون استلام")) +
      "</section>" +
      buildLibraryToolbar(now) +
      '<div id="libraryResults">' +
      libraryResultsHtml(now) +
      "</div>"
    );
  }

  function buildLibraryToolbar(now) {
    const counts = libraryCounts(now);
    const statusChips = [
      ["all", tr("الكل")],
      ["available", tr("متاحة")],
      ["claimed", tr("مستلمة")],
      ["ended", tr("منتهية")],
    ]
      .map(function (entry) {
        return chipButton(
          'data-filter-status="' + entry[0] + '"',
          entry[1],
          state.filters.libraryStatus === entry[0],
          counts[entry[0]]
        );
      })
      .join("");
    return (
      '<div class="toolbar">' +
      searchBox(tr("ابحث في مكتبتك...")) +
      tr('<div class="filter-groups"><div class="filter-group" role="group" aria-label="حالة العرض">') +
      statusChips +
      tr('</div><div class="filter-group" role="group" aria-label="المتجر">') +
      storeChips() +
      "</div>" +
      sortSelectHtml("librarySortSelect", state.filters.librarySort, librarySortOptions(), tr("ترتيب المكتبة")) +
      "</div></div>"
    );
  }

  function libraryResultsHtml(now) {
    if (state.booting) {
      return sectionHeading(tr("محفوظاتك"), null, tr("جاري التجهيز...")) + skeletonList(2);
    }
    if (state.offers.length === 0) {
      const retry = state.scanning
        ? ""
        : '<button type="button" class="btn btn-primary" data-action="retry">' + icon("refresh") + tr("فحص المتاجر الآن</button>");
      return emptyState(
        "layers",
        tr("مكتبتك جاهزة تستقبل العروض"),
        tr("أول ما نلقى لعبة مجانية أو خصماً 100% راح نضيفها هنا تلقائياً. حتى لو انتهى العرض تبقى محفوظة عندك."),
        retry
      );
    }
    const list = filteredLibraryOffers(now);
    const hasFilters =
      !!normalize(state.filters.query) ||
      state.filters.libraryStatus !== "all" ||
      state.filters.stores.size < SOURCE_ORDER.length;
    const heading = sectionHeading(tr("محفوظاتك"), list.length, librarySortNote());
    if (!list.length) {
      return (
        heading +
        emptyState(
          "search",
          tr("ما لقينا عروض بهذه الفلاتر"),
          tr("جرّب تغيّر كلمة البحث أو حالة العرض أو المتجر."),
          hasFilters
            ? '<button type="button" class="btn btn-primary" data-action="clear-filters">' + icon("refresh") + tr("مسح كل الفلاتر</button>")
            : ""
        )
      );
    }
    return (
      heading +
      '<div class="library-list">' +
      list.map(function (offer) { return libraryRowHtml(offer, now); }).join("") +
      "</div>"
    );
  }

  function libraryWhenText(offer, status) {
    if (IS_EN) {
      if (status === "ended") {
        if (offer.ends_at) return "Ended " + formatDateTime(offer.ends_at);
        if (offer.ended_at) return "Ended " + formatDateTime(offer.ended_at);
        return "Offer ended";
      }
      if (offer.ends_at) return "Ends " + formatDateTime(offer.ends_at);
      return "Limited time";
    }
    if (status === "ended") {
      if (offer.ends_at) return tr("انتهى ") + formatDateTime(offer.ends_at);
      if (offer.ended_at) return tr("انتهى ") + formatDateTime(offer.ended_at);
      return tr("انتهى العرض");
    }
    if (offer.ends_at) return tr("ينتهي ") + formatDateTime(offer.ends_at);
    return tr("لفترة محدودة");
  }

  function libraryRowHtml(offer, now) {
    const status = effectiveStatus(offer, now);
    const claimed = isClaimed(offer);
    const autoClaimed = isAutoClaimed(offer);
    const source = storeKey(offer);
    const discount = Math.round(Number(offer.discount_percent) || 100);
    const added = offer.first_seen ? tr("أُضيفت ") + formatDateTime(offer.first_seen) : "";
    const when = libraryWhenText(offer, status);
    const actionButtons = offerActionButtonsHtml(offer, now, claimed, autoClaimed);
    return (
      '<article class="library-row" data-offer-id="' +
      esc(offer.id) +
      '"><div class="library-info"><div class="offer-meta"><div class="meta-right">' +
      (claimStateChip(offer, claimForOffer(offer), now) || statusChip(status, autoClaimed)) +
      '<span class="tag type">' +
      esc(tr(offer.type_label) || typeLabel(offer.offer_type)) +
      "</span></div></div>" +
      '<h3 class="library-title" dir="auto">' +
      esc(localizeData(offer.title) || tr("عرض مجاني")) +
      "</h3>" +
      '<div class="library-meta-row">' +
      '<span class="library-meta-item"><span class="source-dot ' +
      (status === "ended" ? "" : "ok") +
      '" aria-hidden="true"></span>' +
      esc(sourceLabel(offer)) +
      "</span>" +
      (added ? '<span class="library-meta-item">' + icon("clock") + esc(added) + "</span>" : "") +
      '<span class="library-meta-item">' + icon("hourglass") + esc(when) + "</span>" +
      "</div>" +
      '<div class="library-actions">' +
      actionButtons +
      "</div></div>" +
      '<div class="library-thumb">' +
      mediaHtml(offer.image) +
      '<span class="discount-badge">-' +
      esc(String(discount)) +
      "%</span></div></article>"
    );
  }

  // ------------------------------------------------------------------ activity view
  const ACTIVITY_EVENT_LIMIT = 40;
  const EVENT_VISUALS = {
    claim_requested: { icon: "clock", cls: "event-info" },
    claim_claimed: { icon: "check", cls: "event-claimed" },
    claim_verified: { icon: "shield", cls: "event-success" },
    claim_unverified: { icon: "info", cls: "event-warn" },
    claim_failed: { icon: "alert", cls: "event-error" },
    claim_needs_login: { icon: "login", cls: "event-warn" },
    claim_imported: { icon: "folder", cls: "event-info" },
    manual_claimed: { icon: "check", cls: "event-success" },
    manual_unmarked: { icon: "close", cls: "event-info" },
  };

  function claimStateSummary() {
    const counts = { total: 0, verified: 0, unverified: 0, claimed: 0, failed: 0, needs_login: 0, pending: 0, manual: 0 };
    Object.keys(state.claims || {}).forEach(function (id) {
      const claim = (state.claims || {})[id];
      if (!claim) return;
      counts.total += 1;
      if (Object.prototype.hasOwnProperty.call(counts, claim.state)) counts[claim.state] += 1;
    });
    return counts;
  }

  function sortedClaims() {
    return Object.keys(state.claims || {})
      .map(function (id) { return state.claims[id]; })
      .filter(Boolean)
      .sort(function (a, b) {
        const at = Date.parse(b.updated_at || b.last_result_at || b.last_attempt_at || b.claimed_at || "") || 0;
        const bt = Date.parse(a.updated_at || a.last_result_at || a.last_attempt_at || a.claimed_at || "") || 0;
        if (at !== bt) return at - bt;
        return String(a.title || "").localeCompare(String(b.title || ""), "ar");
      });
  }

  function filteredClaims() {
    const storeFilter = state.filters.claimStore || "all";
    const stateFilter = state.filters.claimState || "all";
    return sortedClaims().filter(function (claim) {
      if (storeFilter !== "all" && String(claim.platform || "") !== storeFilter) return false;
      if (stateFilter !== "all" && claim.state !== stateFilter) return false;
      return true;
    });
  }

  function activityFilterSelect(id, label, options, value) {
    const opts = options
      .map(function (entry) {
        return (
          '<option value="' +
          esc(entry[0]) +
          '"' +
          (entry[0] === value ? " selected" : "") +
          ">" +
          esc(entry[1]) +
          "</option>"
        );
      })
      .join("");
    return (
      '<label class="activity-filter" for="' +
      id +
      '"><span>' +
      esc(label) +
      '</span><span class="select-wrap"><select id="' +
      id +
      '" class="select">' +
      opts +
      "</select>" +
      icon("chevron") +
      "</span></label>"
    );
  }

  function healthFactHtml(label, valueHtml, title) {
    return (
      '<div class="health-fact"' +
      (title ? ' title="' + esc(title) + '"' : "") +
      "><dt>" +
      esc(label) +
      "</dt><dd>" +
      valueHtml +
      "</dd></div>"
    );
  }

  function healthWhenHtml(value) {
    if (!value) return "—";
    return '<span title="' + esc(formatDateTime(value)) + '">' + esc(relativeTime(value)) + "</span>";
  }

  // Store list health comes from the Python scans (source_status); an absent
  // entry stays "unknown" instead of being guessed.
  function storeHealthCardHtml(source, now) {
    const info = state.source_status ? state.source_status[source] : null;
    const name = SOURCE_NAMES[source] || source;
    // "engine_only" means this store's offers come from the browser engine,
    // not that the store is failing.
    const engineOwned = !!(info && info.ok === false && String(info.error_code || "") === "engine_only");
    let pillClass = "idle";
    let pillText = tr("غير معروف");
    if (info && info.ok === true) {
      pillClass = "ok";
      pillText = tr("متصل");
    } else if (engineOwned) {
      pillClass = "idle";
      pillText = tr("من المحرك");
    } else if (info && info.ok === false) {
      pillClass = "error";
      pillText = tr("خطأ");
    }
    const numberOrDash = function (value) {
      if (value === null || value === undefined || value === "") return "—";
      const n = Number(value);
      return Number.isFinite(n) ? '<span class="num">' + esc(String(Math.round(n))) + "</span>" : "—";
    };
    const elapsed =
      info && Number(info.elapsed_ms) > 0
        ? '<span class="num">' + esc(String(Math.round(Number(info.elapsed_ms)))) + " ms</span>"
        : "—";
    const facts =
      healthFactHtml(tr("آخر فحص"), healthWhenHtml(info && info.checked_at)) +
      healthFactHtml(tr("آخر نجاح"), healthWhenHtml(info && info.last_success)) +
      healthFactHtml(tr("زمن الاستجابة"), elapsed) +
      healthFactHtml(tr("المحاولات / الإعادات"), numberOrDash(info && info.attempts) + " / " + numberOrDash(info && info.retries)) +
      healthFactHtml(tr("إخفاقات متتالية"), numberOrDash(info && info.consecutive_failures)) +
      healthFactHtml(tr("إجمالي الإخفاقات"), numberOrDash(info && info.total_failures));
    let extra = "";
    if (!info) {
      extra = '<p class="health-note">' + esc(tr("ما وصلنا حالة لهذا المتجر بعد.")) + "</p>";
    } else if (engineOwned) {
      extra =
        '<p class="health-note">' +
        esc(localizeServerError(info.error) || tr("عروض هذا المتجر تجي من المحرك")) +
        "</p>";
    } else if (info.ok === false) {
      const metaBits = [];
      if (info.error_code) metaBits.push('<code dir="ltr">' + esc(String(info.error_code)) + "</code>");
      if (info.http_status) metaBits.push('<span class="num">HTTP ' + esc(String(info.http_status)) + "</span>");
      const retryLine = info.next_retry_at
        ? '<div class="health-retry">' +
          icon("clock") +
          "<span>" +
          esc(tr("إعادة المحاولة التالية: ")) +
          '<span data-wait-until="' +
          esc(info.next_retry_at) +
          '">' +
          esc(retryEtaText(info.next_retry_at, now)) +
          "</span></span></div>"
        : "";
      extra =
        '<div class="health-error" role="status"><p dir="auto">' +
        esc(localizeServerError(info.error) || tr("تعذر الاتصال بالمتجر")) +
        "</p>" +
        (metaBits.length ? '<div class="health-error-meta">' + metaBits.join("") + "</div>" : "") +
        retryLine +
        "</div>";
    }
    return (
      '<article class="health-card" data-store="' +
      source +
      '"><div class="health-head"><span class="source-logo ' +
      source +
      '" aria-hidden="true">' +
      (STORE_LOGOS[source] || "E") +
      '</span><div class="health-head-copy"><div class="health-title">' +
      esc(name) +
      '</div><div class="health-sub">' +
      esc(tr("فحص قائمة المتجر")) +
      '</div></div><span class="source-pill ' +
      pillClass +
      '">' +
      esc(pillText) +
      '</span></div><dl class="health-facts">' +
      facts +
      "</dl>" +
      extra +
      "</article>"
    );
  }

  function lastClaimAtForPlatform(platform) {
    let latest = 0;
    let latestValue = "";
    Object.keys(state.claims || {}).forEach(function (id) {
      const claim = state.claims[id];
      if (!claim || String(claim.platform || "") !== platform) return;
      [claim.claimed_at, claim.verified_at].forEach(function (value) {
        const t = Date.parse(value || "");
        if (Number.isFinite(t) && t > latest) {
          latest = t;
          latestValue = value;
        }
      });
    });
    return latestValue;
  }

  function engineHealthStageText(entry) {
    if (entry && entry.problem) return claimProblemCopy(entry.problem)[0];
    if (entry && entry.lastOkAt) return tr("سليم");
    return tr("غير معروف");
  }

  function engineAccountHtml(source, status, now) {
    const login = status.login ? status.login[source] : null;
    let pillClass = "idle";
    let pillText = tr("غير معروف");
    if (login === true) {
      pillClass = "ok";
      pillText = tr("متصل");
    } else if (login === false) {
      pillClass = "error";
      pillText = tr("سجل الخروج");
    }
    const health = (status.health && status.health[source]) || {};
    const rows = [];
    ["check", "claim"].forEach(function (stage) {
      const entry = health[stage] || null;
      const labelText = stage === "check" ? tr("الفحص") : tr("الاستلام");
      const when =
        entry && entry.lastOkAt
          ? tr("آخر نجاح {when}", { when: relativeTime(entry.lastOkAt) })
          : tr("ما في نجاح مسجل");
      rows.push(
        '<div class="engine-health-row"><span class="engine-health-stage">' +
          esc(labelText) +
          '</span><span class="engine-health-state' +
          (entry && entry.problem ? " is-problem" : "") +
          '">' +
          esc(engineHealthStageText(entry)) +
          '</span><span class="engine-health-when">' +
          esc(when) +
          "</span></div>"
      );
      if (entry && entry.problem) {
        const copy = claimProblemCopy(entry.problem);
        const detail = entry.detail || entry.detailKey || "";
        rows.push(
          '<div class="engine-problem"><p>' +
            esc(copy[1]) +
            "</p>" +
            (detail ? '<p class="engine-problem-detail" dir="auto">' + esc(String(detail).slice(0, 160)) + "</p>" : "") +
            (entry.game ? '<p class="engine-problem-detail"><code dir="ltr">' + esc(String(entry.game).slice(0, 80)) + "</code></p>" : "") +
            (entry.at ? '<p class="engine-problem-when">' + esc(tr("وقت المشكلة: {when}", { when: relativeTime(entry.at) })) + "</p>" : "") +
            "</div>"
        );
      }
    });
    const lastClaim = lastClaimAtForPlatform(source);
    return (
      '<li class="engine-account" data-platform="' +
      source +
      '"><div class="engine-account-top"><span class="engine-account-name">' +
      esc(SOURCE_NAMES[source] || source) +
      '</span><span class="source-pill ' +
      pillClass +
      '">' +
      esc(pillText) +
      "</span></div>" +
      rows.join("") +
      '<div class="engine-last-claim">' +
      icon("gift") +
      "<span>" +
      esc(tr("آخر استلام مؤكد: ")) +
      (lastClaim
        ? '<span title="' + esc(formatDateTime(lastClaim)) + '">' + esc(relativeTime(lastClaim)) + "</span>"
        : "—") +
      "</span></div></li>"
    );
  }

  // Engine / browser-session health comes from the bridge status only. When
  // the bridge is offline or unchecked we say so instead of showing stale data.
  function engineHealthCardHtml(now) {
    const status = bridge.status;
    let pillClass = "idle";
    let pillText = tr("غير معروف");
    if (bridge.checked && !bridge.available) {
      pillClass = "error";
      pillText = tr("غير متصل");
    } else if (bridge.available && status) {
      if (status.isClaiming) {
        pillClass = "ok";
        pillText = tr("يستلم الآن");
      } else if (status.active === false) {
        pillClass = "idle";
        pillText = tr("متوقف");
      } else {
        pillClass = "ok";
        pillText = tr("متصل");
      }
    } else if (!bridge.checked) {
      pillText = tr("جاري الفحص...");
    }
    let body = "";
    if (!bridge.checked) {
      body = '<p class="health-note">' + esc(tr("لسه ما تحققنا من اتصال محرك الاستلام التلقائي.")) + "</p>";
    } else if (!bridge.available || !status) {
      const unauthorized = bridge.error === "unauthorized";
      body =
        '<p class="health-note">' +
        esc(
          unauthorized
            ? tr("المحرك رفض اتصال الواجهة. توكن الجسر غير متطابق.")
            : tr("محرك الاستلام المحلي مو متصل حالياً. حالة المتاجر أعلاه محفوظة من آخر فحص.")
        ) +
        "</p>";
    } else {
      const progress = status.claimProgress;
      const progressText = progress
        ? '<span class="num">' +
          esc(String(progress.current)) +
          '</span> / <span class="num">' +
          esc(String(progress.total)) +
          "</span>"
        : status.isClaiming
          ? esc(tr("جاري فحص المتاجر واستلام المجاني…"))
          : "—";
      const facts =
        healthFactHtml(tr("آخر فحص للمحرك"), healthWhenHtml(status.lastCheckAt)) +
        healthFactHtml(
          tr("حالة الاستلام"),
          esc(status.isClaiming ? tr("يستلم الآن") : status.active === false ? tr("متوقف") : tr("جاهز"))
        ) +
        healthFactHtml(tr("التقدم"), progressText) +
        healthFactHtml(
          tr("إصدار المحرك"),
          status.version ? '<span class="num">' + esc(String(status.version)) + "</span>" : "—"
        );
      body =
        '<dl class="health-facts engine-facts">' +
        facts +
        '</dl><ul class="engine-accounts">' +
        SOURCE_ORDER.map(function (source) { return engineAccountHtml(source, status, now); }).join("") +
        "</ul>";
    }
    return (
      '<article class="health-card is-engine" data-store="engine"><div class="health-head"><span class="settings-icon gold" aria-hidden="true">' +
      icon("bolt") +
      '</span><div class="health-head-copy"><div class="health-title">' +
      esc(tr("المحرك والجلسات")) +
      '</div><div class="health-sub">' +
      esc(tr("من محرك الاستلام التلقائي داخل المتصفح")) +
      '</div></div><span class="source-pill ' +
      pillClass +
      '">' +
      esc(pillText) +
      "</span></div>" +
      body +
      "</article>"
    );
  }

  function claimActionsHtml(claim, offer, now) {
    if (!claim) return "";
    const hasBridge = bridge.available && !!bridge.status;
    const busy = hasBridge && bridge.status && (bridge.status.isClaiming || bridge.triggerInFlight || bridge.pendingStart);
    const claimState = claim.state;
    const platform = String(claim.platform || (offer ? storeKey(offer) : ""));
    const login = hasBridge && bridge.status.login ? bridge.status.login[platform] : null;
    const pendingHere = !!(offer && bridge.pendingClaims.has(offer.id));
    if (
      offer &&
      offer.claimable === false &&
      (claimState === "failed" || claimState === "needs_login" || claimState === "pending")
    ) {
      return '<span class="capability-note">' + icon("info") + tr("استلام يدوي فقط") + "</span>";
    }
    if (claimState === "failed") {
      // Synthetic engine-history entries have no library offer to retry.
      if (!offer || !isLive(offer, now) || !hasBridge) return "";
      if (pendingHere) return claimLoadingButtonHtml(tr("جاري الاستلام..."));
      if (!claimRetryDue(claim, now)) return claimRetryWaitButtonHtml(offer, claim, now);
      if (busy) return claimLoadingButtonHtml(tr("يستلم الآن..."));
      if (login === false) return claimLoginButtonHtml(platform);
      return claimRetryButtonHtml(offer);
    }
    if (claimState === "needs_login") {
      if (!hasBridge || login !== true) return claimLoginButtonHtml(platform);
      if (!offer || !isLive(offer, now)) return "";
      if (pendingHere) return claimLoadingButtonHtml(tr("جاري الاستلام..."));
      if (busy) return claimLoadingButtonHtml(tr("يستلم الآن..."));
      return claimRetryButtonHtml(offer);
    }
    if (claimState === "pending") {
      if (!offer || !isLive(offer, now) || !hasBridge) return "";
      if (pendingHere) return claimLoadingButtonHtml(tr("جاري الاستلام..."));
      if (claimPendingStale(claim, now)) return claimRetryButtonHtml(offer);
    }
    return "";
  }

  function claimRowHtml(claim, now) {
    const platform = String(claim.platform || "");
    const offer = claim.offer_id
      ? state.offers.find(function (item) { return item.id === claim.offer_id; })
      : null;
    const title = localizeData((offer && offer.title) || claim.title) || tr("عرض مجاني");
    const link = safeLink((offer && offer.url) || claim.link || "");
    const bits = [];
    if (claim.attempts) bits.push(tr("المحاولات: {count}", { count: String(claim.attempts) }));
    if (claim.consecutive_failures) bits.push(tr("إخفاقات متتالية: {count}", { count: String(claim.consecutive_failures) }));
    if (claim.last_attempt_at) bits.push(tr("آخر محاولة: {when}", { when: relativeTime(claim.last_attempt_at) }));
    if (claim.last_result_at) bits.push(tr("آخر نتيجة: {when}", { when: relativeTime(claim.last_result_at) }));
    if (claim.claimed_at) bits.push(tr("تاريخ الاستلام: {when}", { when: relativeTime(claim.claimed_at) }));
    const verification = claim.verification;
    let verifyHtml = "";
    if (verification) {
      verifyHtml =
        '<div class="claim-verify">' +
        icon(verification.result === "verified" ? "shield" : "info") +
        "<span>" +
        esc(tr("طريقة التحقق: {method}", { method: verificationMethodLabel(verification.method) })) +
        (verification.checked_at
          ? " · " + esc(tr("وقت التحقق: {when}", { when: relativeTime(verification.checked_at) }))
          : "") +
        "</span>" +
        (verification.note ? '<span class="claim-note" dir="auto">' + esc(String(verification.note).slice(0, 160)) + "</span>" : "") +
        "</div>";
    }
    let errorHtml = "";
    if (claim.last_error && (claim.state === "failed" || claim.state === "needs_login")) {
      const code = claim.last_error.code ? String(claim.last_error.code) : "";
      errorHtml =
        '<div class="claim-error-box"><span dir="auto">' +
        esc(claimErrorText(claim.last_error)) +
        "</span>" +
        (code ? ' <code class="claim-code" dir="ltr">' + esc(code.slice(0, 64)) + "</code>" : "") +
        "</div>";
    }
    const retryAt = claim.state === "failed" && claim.next_retry_at ? claim.next_retry_at : "";
    const retryHtml = retryAt
      ? '<div class="claim-retry-eta">' +
        icon("clock") +
        "<span>" +
        esc(tr("إعادة المحاولة التالية: ")) +
        '<span data-wait-until="' +
        esc(retryAt) +
        '">' +
        esc(retryEtaText(retryAt, now)) +
        "</span></span></div>"
      : "";
    const actions = claimActionsHtml(claim, offer, now);
    return (
      '<article class="claim-row state-' +
      esc(String(claim.state || "unknown")) +
      '" data-claim-id="' +
      esc(String(claim.offer_id || "")) +
      '" data-claim-state="' +
      esc(String(claim.state || "")) +
      '"><div class="claim-main"><div class="claim-head"><div class="claim-chips">' +
      claimStateChip(offer, claim, now) +
      '<span class="tag">' +
      esc(platformLabel(platform)) +
      '</span></div><div class="claim-dates">' +
      bits.map(function (bit) { return "<span>" + esc(bit) + "</span>"; }).join("") +
      '</div></div><h3 class="claim-title" dir="auto">' +
      (link
        ? '<a class="claim-title-link" href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">' + esc(title) + "</a>"
        : esc(title)) +
      "</h3>" +
      verifyHtml +
      errorHtml +
      retryHtml +
      "</div>" +
      (actions ? '<div class="claim-actions">' + actions + "</div>" : "") +
      "</article>"
    );
  }

  function claimsSectionHtml(now) {
    const all = sortedClaims();
    const list = filteredClaims();
    const platforms = SOURCE_ORDER.slice();
    all.forEach(function (claim) {
      const platform = String(claim.platform || "");
      if (platform && platforms.indexOf(platform) < 0 && PLATFORM_NAMES[platform]) platforms.push(platform);
    });
    const storeOptions = [["all", tr("كل المتاجر")]].concat(
      platforms.map(function (platform) { return [platform, platformLabel(platform)]; })
    );
    const stateOptions = [
      ["all", tr("الكل")],
      ["verified", tr("مؤكدة")],
      ["unverified", tr("مستلمة — غير مؤكدة")],
      ["claimed", tr("تم الاستلام")],
      ["failed", tr("فشل الاستلام")],
      ["needs_login", tr("تحتاج تسجيل دخول")],
      ["pending", tr("جاري الاستلام...")],
      ["manual", tr("معلّمة يدوياً")],
    ];
    const filters =
      '<div class="activity-filters">' +
      activityFilterSelect("claimStoreFilter", tr("المتجر"), storeOptions, state.filters.claimStore || "all") +
      activityFilterSelect("claimStateFilter", tr("الحالة"), stateOptions, state.filters.claimState || "all") +
      "</div>";
    let content;
    if (!all.length) {
      content = emptyState(
        "shield",
        tr("ما في استلامات مسجلة بعد"),
        tr("أول ما يبدأ استلام — تلقائي أو يدوي — راح ينحفظ هنا مع حالته الصادقة.")
      );
    } else if (!list.length) {
      content = emptyState("search", tr("ما لقينا استلامات بهذه الفلاتر"), tr("جرّب تغيّر المتجر أو الحالة."));
    } else {
      content =
        '<div class="claim-list">' +
        list.map(function (claim) { return claimRowHtml(claim, now); }).join("") +
        "</div>";
    }
    return sectionHeading(tr("سجل الاستلامات"), list.length, tr("الأحدث أولاً")) + filters + content;
  }

  function eventHeadline(event) {
    const title = localizeData(event.title) || tr("عرض مجاني");
    const vars = { title: title };
    if (event.type === "claim_requested") return tr("طلب استلام «{title}»", vars);
    if (event.type === "claim_claimed") return tr("تم استلام «{title}» (بانتظار التأكيد)", vars);
    if (event.type === "claim_verified") return tr("تأكد استلام «{title}»", vars);
    if (event.type === "claim_unverified") return tr("استُلمت «{title}» — غير مؤكدة", vars);
    if (event.type === "claim_failed") return tr("فشل استلام «{title}»", vars);
    if (event.type === "claim_needs_login") return tr("استلام «{title}» يحتاج تسجيل دخول", vars);
    if (event.type === "claim_imported") return tr("أُضيف «{title}» من سجل المحرك", vars);
    if (event.type === "manual_claimed") return tr("«{title}» معلّمة كمستلمة يدوياً", vars);
    if (event.type === "manual_unmarked") return tr("أُلغي تحديد استلام «{title}»", vars);
    return tr("حدث استلام على «{title}»", vars);
  }

  function eventItemHtml(event) {
    const visual = EVENT_VISUALS[event.type] || { icon: "info", cls: "event-info" };
    const when = event.at ? relativeTime(event.at) : "—";
    const meta = ['<span class="tag">' + esc(platformLabel(event.platform)) + "</span>"];
    if (event.attempt) {
      meta.push('<span class="event-meta-item">' + esc(tr("المحاولة {n}", { n: String(event.attempt) })) + "</span>");
    }
    if (event.code) meta.push('<code class="event-code" dir="ltr">' + esc(String(event.code).slice(0, 64)) + "</code>");
    if (event.retry_after_s) {
      meta.push(
        '<span class="event-meta-item">' +
          esc(tr("إعادة المحاولة بعد {seconds} ثانية", { seconds: String(event.retry_after_s) })) +
          "</span>"
      );
    }
    let detail = "";
    if (event.verification) {
      const verification = event.verification;
      const verdict = verification.result === "verified" ? CLAIM_STATE_LABELS.verified : tr("غير مؤكدة");
      detail +=
        '<p class="event-detail">' +
        icon("shield") +
        "<span>" +
        esc(tr("طريقة التحقق: {method} ({verdict})", { method: verificationMethodLabel(verification.method), verdict: verdict })) +
        (verification.note ? ' — <span dir="auto">' + esc(String(verification.note).slice(0, 160)) + "</span>" : "") +
        "</span></p>";
    }
    if (event.code || event.message) {
      const text = claimErrorText({ code: event.code, message: event.message });
      if (text) {
        const clipped = text.length > 220 ? text.slice(0, 220) + "…" : text;
        detail += '<p class="event-detail is-error" dir="auto">' + esc(clipped) + "</p>";
      }
    }
    return (
      '<li class="event-item ' +
      visual.cls +
      '" data-event-type="' +
      esc(String(event.type || "")) +
      '"><span class="event-icon" aria-hidden="true">' +
      icon(visual.icon) +
      '</span><div class="event-body"><div class="event-head"><span class="event-title">' +
      esc(eventHeadline(event)) +
      '</span><time class="event-time" datetime="' +
      esc(String(event.at || "")) +
      '" title="' +
      esc(formatDateTime(event.at)) +
      '">' +
      esc(when) +
      "</time></div>" +
      '<div class="event-meta">' +
      meta.join("") +
      "</div>" +
      detail +
      "</div></li>"
    );
  }

  function eventsSectionHtml() {
    const events = (Array.isArray(state.events) ? state.events : [])
      .slice()
      .sort(function (a, b) {
        const seqDiff = (Number(b.seq) || 0) - (Number(a.seq) || 0);
        if (seqDiff) return seqDiff;
        return (Date.parse(b.at || "") || 0) - (Date.parse(a.at || "") || 0);
      });
    const wanted = Number(state.filters.eventLimit) || ACTIVITY_EVENT_LIMIT;
    const limit = Math.max(ACTIVITY_EVENT_LIMIT, Math.min(events.length || ACTIVITY_EVENT_LIMIT, wanted));
    const shown = events.slice(0, limit);
    const remaining = events.length - shown.length;
    const more =
      remaining > 0
        ? '<div class="events-more"><button type="button" class="btn btn-secondary btn-small" data-action="more-events">' +
          icon("chevron") +
          esc(tr("عرض المزيد ({count})", { count: String(remaining) })) +
          "</button></div>"
        : "";
    if (!shown.length) {
      return (
        sectionHeading(tr("سجل الأحداث"), 0, tr("الأحدث أولاً")) +
        emptyState("clock", tr("ما في أحداث بعد"), tr("أول ما تبدأ محاولة استلام راح ينحفظ هنا كل شي صار."))
      );
    }
    return (
      sectionHeading(tr("سجل الأحداث"), events.length, tr("الأحدث أولاً")) +
      '<ol class="event-list">' +
      shown.map(eventItemHtml).join("") +
      "</ol>" +
      more
    );
  }

  function renderActivityView() {
    const now = Date.now();
    const counts = claimStateSummary();
    return (
      '<div class="activity-view">' +
      tr('<div class="page-head"><div class="page-head-copy"><div class="page-eyebrow">النشاط والسجل</div>') +
      tr("<h1>كل استلام، خطوة بخطوة.</h1>") +
      tr("<p>حالة المتاجر والمحرك، وسجل كل محاولة استلام — بالأحدث أولاً وبدون تخمين.</p></div></div>") +
      '<section class="activity-section" aria-label="' +
      esc(tr("ملخص الاستلامات")) +
      '"><div class="stats-grid activity-stats">' +
      statCard("violet", "layers", esc(String(counts.total)), tr("إجمالي الاستلامات")) +
      statCard("mint", "shield", esc(String(counts.verified)), tr("مؤكدة")) +
      statCard("gold", "info", esc(String(counts.unverified)), tr("مستلمة — غير مؤكدة")) +
      statCard("red", "alert", esc(String(counts.failed + counts.needs_login)), tr("تحتاج انتباه")) +
      "</div></section>" +
      '<section class="activity-section" aria-label="' +
      esc(tr("صحة المتاجر والمحرك")) +
      '">' +
      sectionHeading(tr("صحة المتاجر والمحرك"), null, tr("من آخر فحص محفوظ")) +
      '<div class="health-grid">' +
      SOURCE_ORDER.map(function (source) { return storeHealthCardHtml(source, now); }).join("") +
      engineHealthCardHtml(now) +
      "</div></section>" +
      '<section class="activity-section" aria-label="' +
      esc(tr("سجل الاستلامات")) +
      '">' +
      claimsSectionHtml(now) +
      "</section>" +
      '<section class="activity-section" aria-label="' +
      esc(tr("سجل الأحداث")) +
      '">' +
      eventsSectionHtml() +
      "</section>" +
      "</div>"
    );
  }

  // ------------------------------------------------------------------ settings view
  function sourceSettingsRows() {
    return SOURCE_ORDER.map(function (source) {
      const info = state.source_status ? state.source_status[source] : null;
      const ok = !!(info && info.ok);
      let pillClass = "idle";
      let pillText = tr("لم يُفحص");
      let sub = tr("بانتظار أول فحص");
      if (info) {
        if (ok) {
          pillClass = "ok";
          pillText = tr("متصل");
          sub = tr("آخر فحص ") + relativeTime(info.checked_at) + " • " + offerCount(info.count);
        } else {
          pillClass = "error";
          pillText = tr("تعذر الاتصال");
      sub = localizeServerError(info.error) || tr("تعذر الاتصال بالمتجر");
          if (info.last_success) sub += tr(" • آخر نجاح ") + relativeTime(info.last_success);
        }
      }
      const logo = STORE_LOGOS[source] || "E";
      const name = SOURCE_NAMES[source] || source;
      return (
        '<div class="source-row"><div class="source-brand"><span class="source-logo ' +
        source +
        '" aria-hidden="true">' +
        logo +
        '</span><div><div class="source-name">' +
        name +
        '</div><div class="source-sub">' +
        esc(sub) +
        '</div></div></div><span class="source-pill ' +
        pillClass +
        '">' +
        esc(pillText) +
        "</span></div>"
      );
    }).join("");
  }

  function engineAccountRows() {
    return SOURCE_ORDER.map(function (source) {
      const login = bridge.status && bridge.status.login ? bridge.status.login[source] : null;
      const connected = bridge.available && login === true;
      const name = SOURCE_NAMES[source] || source;
      const logo = STORE_LOGOS[source] || "E";
      let sub = tr("المحرك غير متصل حالياً");
      let action = tr('<span class="source-pill idle">غير متصل</span>');
      if (bridge.available) {
        if (bridge.stores && bridge.stores[source] === false) {
          sub = tr("المتجر مو مفعّل داخل المحرك — أعد فتح غنيمة");
          action = tr('<span class="source-pill idle">غير مفعّل</span>');
        } else if (connected) {
          sub = tr("متصل — غنيمة تستلم نيابة عنك");
          action = tr('<span class="source-pill ok">متصل</span>');
        } else {
          sub = tr("سجّل دخولك مرة وحدة داخل هالنافذة");
          action = '<button type="button" class="btn btn-secondary btn-small" data-action="login" data-platform="' + source + '">' + icon("login") + tr("تسجيل الدخول</button>");
        }
      }
      return (
        '<div class="source-row"><div class="source-brand"><span class="source-logo ' +
        source +
        '" aria-hidden="true">' +
        logo +
        '</span><div><div class="source-name">' +
        name +
        '</div><div class="source-sub">' +
        esc(sub) +
        "</div></div></div>" +
        action +
        "</div>"
      );
    }).join("");
  }

  function settingSwitchRow(id, setting, label, help, checked) {
    const helpId = id + "Help";
    return (
      '<div class="setting-row"><div class="setting-copy"><label class="setting-label" for="' +
      id +
      '">' +
      esc(label) +
      '</label><p class="setting-help" id="' +
      helpId +
      '">' +
      esc(help) +
      '</p></div><label class="switch"><input type="checkbox" id="' +
      id +
      '" data-setting="' +
      setting +
      '" aria-describedby="' +
      helpId +
      '" aria-label="' +
      esc(label) +
      '"' +
      (checked ? " checked" : "") +
      '><span class="switch-track" aria-hidden="true"></span></label></div>'
    );
  }

  function notificationPermissionHelp() {
    if (!notificationsSupported()) return tr("هذا المتصفح ما يدعم الإشعارات.");
    if (window.Notification.permission === "granted") return tr("الإشعارات مسموح بها من المتصفح.");
    if (window.Notification.permission === "denied") {
      return tr("الإشعارات مرفوضة من إعدادات المتصفح أو Windows. اسمح بها من هناك ثم أعد تشغيل غنيمة.");
    }
    return tr("أول مرة تفعّل الإشعارات راح يطلب المتصفح الإذن.");
  }

  function updateStatusHtml() {
    if (updateUi.busy) {
      return '<p class="setting-help update-status" role="status">' + esc(tr("جاري فحص التحديثات...")) + "</p>";
    }
    const result = updateUi.result;
    if (!result) return "";
    if (!result.ok) {
      const message = localizeServerError(result.error) || tr("تعذر فحص التحديثات حالياً. جرّب لاحقاً.");
      return '<p class="setting-help update-status is-error" role="status">' + esc(message) + "</p>";
    }
    const link = safeLink(result.release_url) || RELEASES_URL;
    if (result.update_available) {
      return (
        '<p class="setting-help update-status is-available" role="status">' +
        esc(tr("يتوفر إصدار أحدث: {version}", { version: "v" + String(result.latest_version || "") })) +
        ' · <a class="inline-link" href="' +
        esc(link) +
        '" target="_blank" rel="noopener noreferrer">' +
        esc(tr("افتح صفحة الإصدار")) +
        "</a></p>"
      );
    }
    return (
      '<p class="setting-help update-status" role="status">' +
      esc(tr("أنت تستخدم أحدث إصدار متاح ({version}).", { version: "v" + String(result.current_version || VERSION) })) +
      ' · <a class="inline-link" href="' +
      esc(link) +
      '" target="_blank" rel="noopener noreferrer">' +
      esc(tr("صفحة الإصدارات")) +
      "</a></p>"
    );
  }

  function settingsExtrasHtml() {
    const background = state.settings.background_mode === true;
    const notify = state.settings.notify_claims === true;
    const onboardingDismissed = state.settings.onboarding_dismissed === true;
    return (
      tr('<section class="settings-card" aria-label="التشغيل في الخلفية والإشعارات"><div class="settings-head"><span class="settings-icon gold" aria-hidden="true">') +
      icon("bolt") +
      tr('</span><div><h2 class="settings-title">التشغيل في الخلفية والإشعارات</h2><p class="settings-desc">اختر كيف تستمر غنيمة بالعمل وكيف تنبّهك لما يهم.</p></div></div>') +
      '<div class="settings-body">' +
      settingSwitchRow(
        "backgroundModeToggle",
        "background_mode",
        tr("ابقَ شغّالاً في شريط النظام"),
        tr("يبقى المحرك شغّالاً بعد إخفاء النافذة أو إغلاقها، وتقدر تفتح غنيمة أو تخرج من أيقونة شريط النظام."),
        background
      ) +
      (background
        ? '<div class="settings-actions"><button type="button" class="btn btn-secondary btn-small" data-action="hide-to-tray">' +
          icon("bolt") +
          tr("إخفاء النافذة إلى شريط النظام</button></div>")
        : "") +
      settingSwitchRow(
        "notifyClaimsToggle",
        "notify_claims",
        tr("إشعارات الاستلام"),
        notificationPermissionHelp() +
          " " +
          tr("ننبّهك عند اكتمال الاستلام أو عندما يحتاج المتجر إلى تدخلك."),
        notify
      ) +
      (onboardingDismissed
        ? '<div class="settings-actions"><button type="button" class="btn btn-secondary btn-small" data-action="show-onboarding">' +
          icon("sparkles") +
          tr("إظهار دليل البدء مرة ثانية</button></div>")
        : "") +
      "</div></section>" +
      tr('<section class="settings-card" aria-label="التحديثات والتشخيصات"><div class="settings-head"><span class="settings-icon blue" aria-hidden="true">') +
      icon("download") +
      tr('</span><div><h2 class="settings-title">التحديثات والتشخيصات</h2><p class="settings-desc">افحص وجود إصدار جديد، أو جهّز تقريراً تشخيصياً محلياً للمساعدة.</p></div></div>') +
      '<div class="settings-body">' +
      tr('<div class="setting-row"><div class="setting-copy"><span class="setting-label">إصدار Ghanima</span><p class="setting-help">تنسخ الإصلاحات والأمان تلقائياً مع كل إصدار؛ التثبيت التلقائي غير مفعّل قبل توفر إصدارات موقّعة.</p></div><span class="version-pill">v') +
      esc(VERSION) +
      "</span></div>" +
      '<div class="settings-actions">' +
      '<button type="button" class="btn btn-primary btn-small' +
      (updateUi.busy ? " is-loading" : "") +
      '" data-action="check-updates"' +
      (updateUi.busy ? " disabled" : "") +
      ">" +
      icon("refresh", updateUi.busy ? "refresh-icon" : "") +
      esc(updateUi.busy ? tr("جاري فحص التحديثات...") : tr("فحص التحديثات")) +
      "</button>" +
      '<a class="btn btn-secondary btn-small" href="' +
      RELEASES_URL +
      '" target="_blank" rel="noopener noreferrer">' +
      icon("external") +
      tr("فتح صفحة الإصدارات</a>") +
      "</div>" +
      updateStatusHtml() +
      tr('<p class="setting-help">الفحص يطلب صفحة الإصدارات العامة من GitHub فقط، بدون إرسال أي معرف شخصي. لا يقوم بتنزيل أو تثبيت أي ملف.</p>') +
      tr('<div class="setting-row"><div class="setting-copy"><span class="setting-label">تقرير التشخيص</span><p class="setting-help">يشمل إصدار التطبيق وإحصاءات محلية وحالة المتاجر — بدون عناوين العروض أو الروابط أو الجلسات أو الرموز.</p></div></div>') +
      '<div class="settings-actions">' +
      '<button type="button" class="btn btn-secondary btn-small" data-action="diagnostics-copy">' +
      icon("info") +
      tr("نسخ التشخيصات</button>") +
      '<button type="button" class="btn btn-secondary btn-small" data-action="diagnostics-download">' +
      icon("download") +
      tr("تنزيل التشخيصات</button>") +
      "</div></div></section>"
    );
  }

  function renderSettingsView() {
    const autoRefresh = Number(state.settings.auto_refresh_minutes);
    const options = REFRESH_OPTIONS.map(function (entry) {
      return (
        '<option value="' +
        entry[0] +
        '"' +
        (entry[0] === autoRefresh ? " selected" : "") +
        ">" +
        entry[1] +
        "</option>"
      );
    }).join("");
    const dataDir = state.data_dir || "—";
    const engineState = bridge.available && bridge.status
      ? bridge.status.isClaiming ? tr("يستلم الآن") : tr("جاهز")
      : bridge.checked ? tr("غير متصل") : tr("جاري التجهيز");
    const engineVersion = bridge.status && bridge.status.version ? " • Engine " + bridge.status.version : "";
    const enginePill = '<span class="version-pill">Ghanima v' + esc(VERSION) + esc(engineVersion) + "</span>";
    return (
      tr('<div class="page-head"><div class="page-head-copy"><div class="page-eyebrow">الإعدادات</div>') +
      tr("<h1>بسيطة… وكل شي تلقائي.</h1>") +
      tr("<p>حساباتك، وتيرة تحديث العروض، وبياناتك — بمكان واحد.</p></div></div>") +
      '<div class="settings-grid">' +
      tr('<section class="settings-card" aria-label="الاستلام التلقائي"><div class="settings-head"><span class="settings-icon gold" aria-hidden="true">') +
      icon("bolt") +
      tr('</span><div><h2 class="settings-title">الاستلام التلقائي</h2><p class="settings-desc">غنيمة تستخدم جلسات المتصفح الموجودة وتضغط «استلام» عنك. ما تشوف كلمة مرورك أبداً.</p></div></div>') +
      '<div class="settings-body"><div class="source-list">' +
      engineAccountRows() +
      '</div><div class="engine-state-line"><span class="scan-pulse ' +
      (bridge.available ? "is-ok" : bridge.checked ? "is-error" : "is-idle") +
      tr('" aria-hidden="true"></span><span>حالة المحرك: <strong>') +
      esc(engineState) +
      "</strong></span></div></div></section>" +
      tr('<section class="settings-card" aria-label="تحديث قائمة العروض"><div class="settings-head"><span class="settings-icon" aria-hidden="true">') +
      icon("refresh") +
      tr('</span><div><h2 class="settings-title">تحديث قائمة العروض</h2><p class="settings-desc">كم مرة نفحص المتاجر ونجدّد قائمة العروض. الاستلام التلقائي يشتغل حسب جدوله الخاص أيضاً.</p></div></div>') +
      tr('<div class="settings-body"><div class="setting-row"><div class="setting-copy"><label class="setting-label" for="autoRefreshSelect">كل كم نحدّث العروض؟</label><p class="setting-help">التحديث اليدوي شغّال دائماً من زر «تحديث العروض».</p></div>') +
      tr('<div class="select-wrap"><select id="autoRefreshSelect" class="select" aria-label="وتيرة تحديث العروض">') +
      options +
      "</select>" +
      icon("chevron") +
      "</div></div></div></section>" +
      tr('<section class="settings-card" aria-label="كيف تعمل غنيمة؟"><div class="settings-head"><span class="settings-icon violet" aria-hidden="true">') +
      icon("info") +
      tr('</span><div><h2 class="settings-title">كيف تعمل غنيمة؟</h2><p class="settings-desc">ثلاث خطوات بس — والأهم إنك ما تحتاج تفتح المتاجر كل مرة.</p></div></div>') +
      tr('<ol class="steps"><li class="step"><span class="step-num">1</span><div class="step-text"><strong>اربط حساباتك:</strong> سجّل دخولك مرة وحدة في المتاجر اللي تستخدمها (Epic Games وSteam وGOG وIndieGala) من أزرار الحسابات.</div></li>') +
      tr('<li class="step"><span class="step-num">2</span><div class="step-text"><strong>خلّها علينا:</strong> أول ما يصير عرض مجاني، غنيمة تستلمه وتضيفه لحسابك تلقائياً.</div></li>') +
      tr('<li class="step"><span class="step-num">3</span><div class="step-text"><strong>تابع مكتبتك:</strong> كل عرض ينحفظ مع حالة الاستلام، والقادم يوصلك تلقائياً.</div></li></ol>') +
      tr('<div class="note-box" style="margin-top:14px">«مكتبتي» تعرض العروض اللي اكتشفها التطبيق وحالة استلامها. أحياناً المتجر يطلب تحقق أمان أو موافقة — نعرض لك تنبيه ونفتح الصفحة لإكمالها.</div></section>') +
      '<section class="settings-card" aria-label="' + tr("اللغة") + '"><div class="settings-head"><span class="settings-icon blue" aria-hidden="true">' +
      icon("globe") +
      '</span><div><h2 class="settings-title">' + tr("اللغة") + '</h2><p class="settings-desc">' + tr("اختر لغة واجهة غنيمة. ينطبق التغيير فوراً.") + '</p></div></div>' +
      '<div class="settings-body"><div class="lang-switch is-wide" role="group" aria-label="' + tr("اللغة") + '">' +
      '<button type="button" class="lang-btn' + (LANG === "ar" ? " is-active" : "") + '" data-lang="ar" lang="ar" aria-pressed="' + (LANG === "ar") + tr('">العربية</button>') +
      '<button type="button" class="lang-btn' + (LANG === "en" ? " is-active" : "") + '" data-lang="en" lang="en" aria-pressed="' + (LANG === "en") + '">English</button>' +
      '</div><p class="setting-help">' + tr("اللغة المختارة تنحفظ وتنطبق في المرة الجاية أيضاً.") + '</p></div></section>' +
      settingsExtrasHtml() +
      tr('<section class="settings-card" aria-label="البيانات والخصوصية"><div class="settings-head"><span class="settings-icon blue" aria-hidden="true">') +
      icon("shield") +
      tr('</span><div><h2 class="settings-title">البيانات والخصوصية</h2><p class="settings-desc">كل شي محلي على جهازك: مكتبة العروض داخل library.json، وجلسات المتاجر داخل ملف تعريف Edge الخاص بغنيمة. ما نطلب كلمة مرورك ولا نرسلها لأي طرف.</p></div></div>') +
      '<div class="settings-body"><div class="path-box">' +
      icon("folder") +
      '<code class="path-code">' +
      esc(dataDir) +
      "</code></div>" +
      '<div class="settings-actions"><button type="button" class="btn btn-secondary btn-small" data-action="open-data-folder">' +
      icon("folder") +
      tr("فتح مجلد البيانات</button>") +
      '<button type="button" class="btn btn-secondary btn-small" data-action="sessions-clear">' +
      icon("shield") +
      tr("تسجيل الخروج من المتاجر</button>") +
      "</div>" +
      tr('<p class="setting-help">تسجيل الخروج يحذف ملفات تعريف الارتباط وبيانات تسجيل الدخول من ملف تعريف غنيمة، ثم يعيد فتح النافذة. مكتبتك وإعداداتك تبقى، وقد تحتاج لإعادة اختيار اللغة.</p>') +
      tr('<p class="setting-help">لا تشارك مجلد data مع أحد: ملف تعريف المتصفح بداخله جلسات دخول متاجرك.</p>') +
      '<div class="version-row">' +
      enginePill +
      "</div></div></section>" +
      tr('<section class="settings-card settings-about" aria-label="حول البرنامج">') +
      '<div class="about-brand"><img class="about-logo" src="/static/logo.png" alt="" width="64" height="64"><div>' +
      tr('<h2 class="settings-title">غنيمة — Ghanima</h2>') +
      tr('<p class="settings-desc">استلام تلقائي للألعاب المجانية من Epic Games وSteam وGOG وIndieGala.</p></div></div>') +
      '<div class="about-meta">' +
      tr('<div class="about-row"><span>المطور</span><strong>مصطفى سعد متشر النفيعي</strong></div>') +
      tr('<div class="about-row"><span>البلد</span><strong>العراق</strong></div>') +
      tr('<div class="about-row"><span>الإصدار</span><strong>v') +
      esc(VERSION) +
      "</strong></div>" +
      tr('<div class="about-row"><span>الرخصة</span><strong>GPL-3.0</strong></div></div>') +
      tr('<p class="setting-help">© 2026 Mustafa Saad Mutashar Al-Nafaai (العراق). محرك الاستلام فرع من مشروع Free Game Claimer المفتوح المصدر (GPL-3.0) باسم وشعار غنيمة، والحقوق الأصلية لأصحابها. راجع docs/legal/AUTHORS.md وdocs/legal/THIRD-PARTY-NOTICES.md.</p>') +
      "</section>" +
      "</div>"
    );
  }

  function bootErrorHtml() {
    return (
      '<div style="padding-top:36px">' +
      emptyState(
        "alert",
        tr("ما قدرنا نفتح واجهة التطبيق"),
        (state.connectionError || tr("تعذر الاتصال بخدمة التطبيق المحلية.")) + tr(" جرّب تعيد المحاولة، وإذا استمرت المشكلة سكّر النافذة وافتح أيقونة غنيمة من سطح المكتب."),
        '<button type="button" class="btn btn-primary" data-action="retry">' + icon("refresh") + tr("إعادة المحاولة</button>")
      ) +
      "</div>"
    );
  }

  // ------------------------------------------------------------------ rendering root
  function renderActiveView(options) {
    const opts = options || {};
    const main = document.getElementById("main");
    const view = document.getElementById("view");
    if (!main || !view) return;
    const previousMainScroll = main.scrollTop;
    const previousWindowScroll = window.scrollY;
    if (!state.loaded && !state.booting) {
      view.innerHTML = bootErrorHtml();
      bindImages(view);
      if (!opts.preserveScroll) main.scrollTop = 0;
      return;
    }
    let html;
    if (state.view === "library") html = renderLibraryView();
    else if (state.view === "settings") html = renderSettingsView();
    else if (state.view === "activity") html = renderActivityView();
    else html = renderOffersView();
    view.innerHTML = html;
    bindImages(view);
    state.liveSignature = computeSignature(Date.now());
    if (opts.preserveScroll) {
      main.scrollTop = previousMainScroll;
      if (window.scrollY !== previousWindowScroll) window.scrollTo(0, previousWindowScroll);
    } else {
      main.scrollTop = 0;
    }
    syncRefreshControls();
  }

  function renderListOnly() {
    const now = Date.now();
    if (state.view === "offers") {
      const container = document.getElementById("offersResults");
      if (container) {
        const note = state.scanning ? tr("جاري الفحص الآن...") : offerSortNote();
        container.innerHTML = offersResultsHtml(now, note);
        bindImages(container);
      }
    } else if (state.view === "library") {
      const container = document.getElementById("libraryResults");
      if (container) {
        container.innerHTML = libraryResultsHtml(now);
        bindImages(container);
      }
    }
  }

  // ------------------------------------------------------------------ scanning
  async function refreshAll(options) {
    const opts = options || {};
    if (state.scanning || state.booting) return;
    const firstScan = !state.last_scan;
    state.scanning = true;
    state.lastRefreshAttempt = Date.now();
    renderSidebar();
    syncRefreshControls();
    if (state.view === "offers" && activeOffers().length === 0) {
      renderActiveView({ preserveScroll: true });
    }
    let completed = false;
    let hadFailure = false;
    try {
      const result = await api("/api/refresh", { method: "POST", body: {} });
      applyServerState(result.state);
      state.scanning = false;
      state.connected = true;
      state.heartbeatFailures = 0;
      setConnectionBanner("", false);
      renderSidebar();
      renderActiveView({ preserveScroll: true });
      const newCount = Number(result.new_count) || 0;
      const autoOpened = Array.isArray(result.auto_opened) ? result.auto_opened.length : 0;
      const failedSources = Object.entries(state.source_status || {}).filter(function (entry) {
        return entry[1] && !entry[1].ok;
      });
      hadFailure = failedSources.length > 0;
      if (newCount > 0) {
        showToast(newOffersMessage(newCount), "success", 5200);
      } else if (!opts.auto || firstScan) {
        if (hadFailure) {
          const names = failedSources.map(function (entry) { return SOURCE_NAMES[entry[0]] || entry[0]; });
      showToast(tr("تم الفحص، لكن تعذر تحديث ") + joinAnd(names) + tr(". راح نعرض آخر بيانات محفوظة."), "error", 6500);
        } else {
          showToast(firstScan ? tr("تم الفحص — ما في عروض صفرية حالياً.") : tr("تم تحديث القائمة — ما في عروض جديدة."), "info", 4200);
        }
      } else if (hadFailure) {
        const names = failedSources.map(function (entry) { return SOURCE_NAMES[entry[0]] || entry[0]; });
      showToast(tr("تعذر تحديث ") + joinAnd(names) + tr(" أثناء الفحص التلقائي."), "error", 6000);
      }
      if (autoOpened > 0) {
        showToast(tr("تم فتح ") + pagesPhrase(autoOpened) + tr(" تلقائياً في المتصفح."), "info", 6000);
      }
      completed = true;
    } catch (error) {
      state.scanning = false;
      handleError(error);
      if (error && error.isNetwork) renderSidebar();
      renderActiveView({ preserveScroll: true });
    } finally {
      state.scanning = false;
      syncRefreshControls();
      if (timersStarted) scheduleAutoRefresh();
    }
    return completed;
  }

  // Runs synchronously inside the click so the browser treats it as a user
  // gesture, and opens in the dashboard's own Edge profile/process.
  async function openOffer(offerId) {
    if (!offerId) return;
    const offer = state.offers.find(function (item) { return item.id === offerId; });
    if (!offer || !offer.url) {
      showToast(tr("رابط العرض غير متوفر."), "error", 3600);
      return;
    }
    if (bridge.available) {
      // The engine opens a real tab in the same Edge process/profile, so the
      // store session is shared and popup blocking does not apply.
      const reply = await extensionRequest("openStore", { platform: storeKey(offer), link: offer.url });
      if (reply && reply.ok) {
        showToast(tr("فتحنا صفحة العرض في المتجر."), "info", 3000);
        return;
      }
    }
    if (!openExternalTab(offer.url)) {
      showToast(tr("المتصفح منع فتح النافذة. جرّب مرة ثانية."), "error", 4200);
      return;
    }
    if (bridge.available) showToast(tr("فتحنا صفحة العرض في المتجر."), "info", 3000);
    else showToast(tr("فتحنا صفحة العرض. سجّل دخولك واضغط استلام في المتجر، وبعدها علّمها «تحديد كمستلمة» هنا."), "info", 6500);
  }

  function openAllAvailable(button) {
    const offers = activeOffers(Date.now()).filter(function (offer) {
      return !isClaimed(offer) && offer.url;
    });
    if (!offers.length) {
      showToast(tr("ما في عروض نشطة غير مستلمة حالياً."), "info", 4500);
      return;
    }
    const max = 8;
    let opened = 0;
    offers.slice(0, max).forEach(function (offer) {
      if (openExternalTab(offer.url)) opened += 1;
    });
    if (opened === 0) {
      showToast(tr("المتصفح منع فتح النوافذ. افتح كل عرض من زر «فتح المتجر»."), "error", 5200);
      return;
    }
    let message = tr("فتحنا ") + pagesPhrase(opened) + tr(" في المتجر. سجّل دخولك واضغط استلام لكل عرض.");
    if (offers.length > max) message += tr(" فتحنا أول ") + max + tr(" فقط.");
    showToast(message, "info", 7000);
  }

  async function toggleClaim(offerId, claimed, button) {
    if (!offerId) return;
    if (button) button.disabled = true;
    try {
      const result = await api("/api/claim", { method: "POST", body: { id: offerId, claimed: claimed } });
      applyServerState(result.state);
      renderSidebar();
      renderActiveView({ preserveScroll: true });
      showToast(claimed ? tr("تم تحديد العرض كمستلم.") : tr("رجعنا العرض لغير مستلم."), claimed ? "success" : "info", 3000);
    } catch (error) {
      if (button) button.disabled = false;
      handleError(error);
    }
  }

  async function openDataFolder(button) {
    if (button) button.disabled = true;
    try {
      await api("/api/open-data-folder", { method: "POST", body: {} });
      showToast(tr("فتحنا مجلد بيانات التطبيق."), "info", 3200);
    } catch (error) {
      handleError(error);
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function copyTextToClipboard(text) {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (err) {
      // Fall back to a temporary textarea below.
    }
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.inset = "0";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const copied = document.execCommand("copy");
      area.remove();
      return copied;
    } catch (err) {
      return false;
    }
  }

  async function setOnboardingDismissed(dismissed, button) {
    if (button) button.disabled = true;
    try {
      const result = await api("/api/settings", {
        method: "POST",
        body: { settings: { onboarding_dismissed: dismissed } },
      });
      applyServerState(result.state);
      if (!dismissed) state.view = "offers";
      renderSidebar();
      renderActiveView({ preserveScroll: dismissed });
      showToast(
        dismissed
          ? tr("أخفينا دليل البدء. تقدر ترجّعه من الإعدادات.")
          : tr("رجّعنا دليل البدء."),
        "success",
        3000
      );
    } catch (error) {
      if (button) button.disabled = false;
      handleError(error);
    }
  }

  async function checkForUpdates(button) {
    if (updateUi.busy) return;
    updateUi.busy = true;
    updateUi.result = null;
    renderActiveView({ preserveScroll: true });
    try {
      const result = await api("/api/update-check", { method: "POST", body: { force: true } });
      updateUi.result =
        result && typeof result === "object"
          ? result
          : { ok: false, error: tr("تعذر فحص التحديثات حالياً. جرّب لاحقاً.") };
    } catch (error) {
      updateUi.result = { ok: false, error: error && error.message ? error.message : tr("تعذر فحص التحديثات حالياً. جرّب لاحقاً.") };
    } finally {
      updateUi.busy = false;
      renderActiveView({ preserveScroll: true });
    }
  }

  async function fetchDiagnosticsText() {
    const result = await api("/api/diagnostics");
    if (!result || !result.ok || !result.report) {
      throw new Error(tr("تعذر تجهيز تقرير التشخيصات."));
    }
    return JSON.stringify(result.report, null, 2);
  }

  async function copyDiagnostics(button) {
    if (button) button.disabled = true;
    try {
      const text = await fetchDiagnosticsText();
      const copied = await copyTextToClipboard(text);
      showToast(
        copied ? tr("تم نسخ تقرير التشخيصات.") : tr("تعذر النسخ التلقائي. نزّل التقرير بدلاً منه."),
        copied ? "success" : "info",
        4200
      );
    } catch (error) {
      handleError(error, tr("تعذر تجهيز تقرير التشخيصات."));
    } finally {
      if (button && button.isConnected) button.disabled = false;
    }
  }

  async function downloadDiagnostics(button) {
    if (button) button.disabled = true;
    try {
      const text = await fetchDiagnosticsText();
      const blob = new Blob([text], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "ghanima-diagnostics-" + VERSION + ".json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
      showToast(tr("نزّلنا تقرير التشخيصات."), "success", 3200);
    } catch (error) {
      handleError(error, tr("تعذر تجهيز تقرير التشخيصات."));
    } finally {
      if (button && button.isConnected) button.disabled = false;
    }
  }

  async function hideToTray(button) {
    if (button) button.disabled = true;
    try {
      await api("/api/background/hide", { method: "POST", body: {} });
    } catch (error) {
      if (button) button.disabled = false;
      handleError(error, tr("تعذر إخفاء النافذة إلى شريط النظام."));
    }
  }

  async function clearStoreSessions(button) {
    const confirmed = window.confirm(
      tr("رح نسكّر نوافذ غنيمة مؤقتاً ونحذف ملفات تعريف الارتباط وبيانات تسجيل الدخول من ملف تعريفها، ثم نعيد فتح النافذة. مكتبتك تبقى، لكن المتاجر راح تطلب منك تسجيل الدخول من جديد. نكمّل؟")
    );
    if (!confirmed) return;
    if (button) button.disabled = true;
    try {
      await api("/api/sessions/clear", { method: "POST", body: { confirm: true } });
      showToast(tr("بدأ تسجيل الخروج… راح نعيد فتح غنيمة بعد لحظات."), "info", 4200);
    } catch (error) {
      if (button) button.disabled = false;
      handleError(error, tr("تعذر تسجيل الخروج من المتاجر حالياً."));
    }
  }

  async function setNotificationsEnabled(enabled, control) {
    if (!enabled) {
      await saveSettings({ notify_claims: false }, control);
      return;
    }
    if (!notificationsSupported()) {
      if (control) control.checked = false;
      showToast(tr("هذا المتصفح ما يدعم الإشعارات."), "info", 3600);
      return;
    }
    if (window.Notification.permission === "denied") {
      if (control) control.checked = false;
      showToast(tr("الإشعارات مرفوضة من إعدادات المتصفح أو Windows."), "info", 4200);
      renderActiveView({ preserveScroll: true });
      return;
    }
    if (window.Notification.permission === "default") {
      let permission = "denied";
      try {
        permission = await window.Notification.requestPermission();
      } catch (err) {
        permission = "denied";
      }
      if (permission !== "granted") {
        if (control) control.checked = false;
        showToast(tr("ما انمنح إذن الإشعارات."), "info", 3600);
        renderActiveView({ preserveScroll: true });
        return;
      }
    }
    await saveSettings({ notify_claims: true }, control);
  }

  async function saveSettings(patch, control) {
    if (control) control.disabled = true;
    try {
      const result = await api("/api/settings", { method: "POST", body: { settings: patch } });
      applyServerState(result.state);
      scheduleAutoRefresh();
      renderSidebar();
      renderActiveView({ preserveScroll: true });
      showToast(tr("تم حفظ الإعدادات."), "success", 2800);
    } catch (error) {
      if (control) control.disabled = false;
      handleError(error);
      renderActiveView({ preserveScroll: true });
    }
  }

  // ------------------------------------------------------------------ actions / events
  function switchView(view) {
    if (view !== "offers" && view !== "library" && view !== "activity" && view !== "settings") return;
    if (state.view === view) return;
    state.view = view;
    state.filters.query = "";
    state.filters.type = "all";
    state.filters.libraryStatus = "all";
    state.filters.stores = new Set(SOURCE_ORDER);
    state.filters.claimStore = "all";
    state.filters.claimState = "all";
    state.filters.eventLimit = ACTIVITY_EVENT_LIMIT;
    renderSidebar();
    renderActiveView();
  }

  function clearFilters() {
    state.filters.query = "";
    state.filters.type = "all";
    state.filters.libraryStatus = "all";
    state.filters.stores = new Set(SOURCE_ORDER);
    state.filters.claimStore = "all";
    state.filters.claimState = "all";
    state.filters.eventLimit = ACTIVITY_EVENT_LIMIT;
    renderActiveView({ preserveScroll: true });
  }

  async function onDocumentClick(event) {
    const languageButton = event.target.closest(".lang-btn[data-lang]");
    if (languageButton) {
      const next = languageButton.dataset.lang;
      if (next === LANG) return;
      rememberLanguage(next);
      window.location.reload();
      return;
    }
    const closeToast = event.target.closest("[data-toast-close]");
    if (closeToast) {
      const toast = closeToast.closest(".toast");
      if (toast) toast.remove();
      return;
    }
    const navButton = event.target.closest("[data-nav]");
    if (navButton) {
      switchView(navButton.dataset.nav);
      return;
    }
    const actionButton = event.target.closest("[data-action]");
    if (actionButton) {
      const action = actionButton.dataset.action;
      if (action === "refresh") {
        if (!state.loaded) bootApp();
        else refreshAll({ auto: false });
        return;
      }
      if (action === "retry") {
        if (!state.loaded) bootApp();
        else refreshAll({ auto: false });
        return;
      }
      if (action === "open-all") {
        openAllAvailable(actionButton);
        return;
      }
      if (action === "connect-accounts") {
        connectAccounts(actionButton);
        return;
      }
      if (action === "claim-offer") {
        claimOffer(actionButton.dataset.id, actionButton);
        return;
      }
      if (action === "claim-now") {
        triggerClaimNow(false);
        return;
      }
      if (action === "login") {
        openLogin(actionButton.dataset.platform);
        return;
      }
      if (action === "open-store") {
        openStoreFor(actionButton.dataset.platform, actionButton.dataset.link || "");
        return;
      }
      if (action === "open") {
        openOffer(actionButton.dataset.id);
        return;
      }
      if (action === "claim") {
        toggleClaim(actionButton.dataset.id, actionButton.dataset.claimed !== "true", actionButton);
        return;
      }
      if (action === "open-data-folder") {
        openDataFolder(actionButton);
        return;
      }
      if (action === "dismiss-onboarding") {
        setOnboardingDismissed(true, actionButton);
        return;
      }
      if (action === "show-onboarding") {
        setOnboardingDismissed(false, actionButton);
        return;
      }
      if (action === "check-updates") {
        checkForUpdates(actionButton);
        return;
      }
      if (action === "diagnostics-copy") {
        copyDiagnostics(actionButton);
        return;
      }
      if (action === "diagnostics-download") {
        downloadDiagnostics(actionButton);
        return;
      }
      if (action === "hide-to-tray") {
        hideToTray(actionButton);
        return;
      }
      if (action === "sessions-clear") {
        clearStoreSessions(actionButton);
        return;
      }
      if (action === "clear-search") {
        state.filters.query = "";
        renderActiveView({ preserveScroll: true });
        const input = document.getElementById("searchInput");
        if (input) input.focus();
        return;
      }
      if (action === "clear-filters") {
        clearFilters();
        return;
      }
      if (action === "more-events") {
        state.filters.eventLimit = (Number(state.filters.eventLimit) || ACTIVITY_EVENT_LIMIT) + ACTIVITY_EVENT_LIMIT;
        renderActiveView({ preserveScroll: true });
        return;
      }
    }
    const typeChip = event.target.closest("[data-filter-type]");
    if (typeChip) {
      state.filters.type = typeChip.dataset.filterType;
      renderActiveView({ preserveScroll: true });
      return;
    }
    const statusChip = event.target.closest("[data-filter-status]");
    if (statusChip) {
      state.filters.libraryStatus = statusChip.dataset.filterStatus;
      renderActiveView({ preserveScroll: true });
      return;
    }
    const storeChip = event.target.closest("[data-filter-store]");
    if (storeChip) {
      const store = storeChip.dataset.filterStore;
      if (state.filters.stores.has(store) && state.filters.stores.size === 1) {
        showToast(tr("لازم تبقي متجر واحد على الأقل مفعّل."), "info", 3200);
        return;
      }
      if (state.filters.stores.has(store)) state.filters.stores.delete(store);
      else state.filters.stores.add(store);
      renderActiveView({ preserveScroll: true });
    }
  }

  function onDocumentInput(event) {
    const target = event.target;
    if (!target || target.id !== "searchInput") return;
    state.filters.query = target.value;
    const clearButton = document.getElementById("clearSearch");
    if (clearButton) clearButton.hidden = target.value.length === 0;
    renderListOnly();
  }

  function onDocumentChange(event) {
    const target = event.target;
    if (!target) return;
    const settingKey = target.dataset ? target.dataset.setting : "";
    if (settingKey) {
      if (settingKey === "notify_claims") setNotificationsEnabled(target.checked, target);
      else saveSettings({ [settingKey]: target.checked }, target);
      return;
    }
    if (target.id === "autoRefreshSelect") {
      saveSettings({ auto_refresh_minutes: Number(target.value) }, target);
    } else if (target.id === "claimStoreFilter") {
      state.filters.claimStore = target.value;
      renderActiveView({ preserveScroll: true });
    } else if (target.id === "claimStateFilter") {
      state.filters.claimState = target.value;
      renderActiveView({ preserveScroll: true });
    } else if (target.id === "offerSortSelect") {
      if (["ending", "newest", "discount", "title"].includes(target.value)) {
        state.filters.offerSort = target.value;
        try { localStorage.setItem("gh-sort-offers", target.value); } catch (err) {}
        renderListOnly();
      }
    } else if (target.id === "librarySortSelect") {
      if (["status", "ending", "newest", "title"].includes(target.value)) {
        state.filters.librarySort = target.value;
        try { localStorage.setItem("gh-sort-library", target.value); } catch (err) {}
        renderListOnly();
      }
    }
  }

  function bindEvents() {
    document.addEventListener("click", onDocumentClick);
    document.addEventListener("input", onDocumentInput);
    document.addEventListener("change", onDocumentChange);
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) return;
      heartbeat();
      pollBridge();
      tick();
      maybeAutoRefreshIfDue();
    });
  }

  // ------------------------------------------------------------------ timers / heartbeat
  function scheduleAutoRefresh() {
    if (autoRefreshTimer) {
      clearInterval(autoRefreshTimer);
      autoRefreshTimer = null;
    }
    const minutes = Number(state.settings.auto_refresh_minutes);
    if (!Number.isFinite(minutes) || minutes <= 0) return;
    autoRefreshTimer = setInterval(function () {
      if (!document.hidden) refreshAll({ auto: true });
    }, minutes * 60 * 1000);
  }

  function maybeAutoRefreshIfDue() {
    const minutes = Number(state.settings.auto_refresh_minutes);
    if (!Number.isFinite(minutes) || minutes <= 0) return;
    if (Date.now() - state.lastRefreshAttempt >= minutes * 60 * 1000) {
      refreshAll({ auto: true });
    }
  }

  async function heartbeat() {
    if (!timersStarted) return;
    try {
      await api("/api/heartbeat", { method: "POST", body: {} });
      state.heartbeatFailures = 0;
      if (!state.connected) {
        state.connected = true;
        setConnectionBanner("", false);
      }
    } catch (error) {
      state.heartbeatFailures += 1;
      if (error && error.isNetwork && state.heartbeatFailures >= 2) {
        state.connected = false;
        setConnectionBanner(error.message, true);
      }
    }
  }

  function tick() {
    const now = Date.now();
    // Live countdowns for retry waits and store-health next-retry lines.
    document.querySelectorAll("[data-wait-until]").forEach(function (el) {
      const value = el.dataset.waitUntil;
      if (!value) return;
      el.textContent = retryEtaText(value, now);
    });
    document.querySelectorAll("[data-claim-retry-label]").forEach(function (label) {
      const button = label.closest("[data-claim-retry]");
      if (!button) return;
      const t = Date.parse(button.dataset.claimRetry || "");
      if (Number.isFinite(t)) label.textContent = retryCountdownLabel(Math.max(0, t - now));
    });
    document.querySelectorAll("[data-deadline]").forEach(function (el) {
      const value = el.dataset.deadline;
      const kind = el.dataset.deadlineKind || "end";
      const t = Date.parse(value || "");
      if (!Number.isFinite(t)) return;
      el.textContent = deadlineLabel(value, now, kind);
      if (kind === "end") {
        const parent = el.closest(".deadline");
        if (parent) parent.classList.toggle("is-urgent", t > now && t - now <= 6 * 3600 * 1000);
      }
    });
    if (state.loaded) {
      const signature = computeSignature(now);
      if (signature !== state.liveSignature) {
        state.liveSignature = signature;
        renderSidebar();
        renderActiveView({ preserveScroll: true });
      }
    }
  }

  function startTimers() {
    if (!timersStarted) {
      timersStarted = true;
      setInterval(heartbeat, 5000);
      setInterval(tick, 30000);
      heartbeat();
      startBridgePolling();
    }
    scheduleAutoRefresh();
  }

  // ------------------------------------------------------------------ boot
  // Static text and attributes written directly in index.html are translated
  // once at startup; everything else is rendered through tr().
  function applyStaticTranslations() {
    if (!IS_EN) return;
    document.title = "Ghanima — Automatic Free Game Claimer";
    const brand = document.querySelector(".brand-name");
    if (brand) brand.textContent = "Ghanima";
    const skip = "script, style, .lang-switch, noscript";
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
      acceptNode: function (node) {
        const parent = node.parentElement;
        if (!parent || parent.closest(skip)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(function (node) {
      const value = node.nodeValue || "";
      const translated = tr(value);
      if (translated !== value) node.nodeValue = translated;
    });
    document.querySelectorAll("[aria-label], [title], [placeholder]").forEach(function (el) {
      ["aria-label", "title", "placeholder"].forEach(function (name) {
        if (!el.hasAttribute(name)) return;
        const value = el.getAttribute(name);
        const translated = tr(value);
        if (translated !== value) el.setAttribute(name, translated);
      });
    });
  }

  function bindLanguageSwitch() {
    document.querySelectorAll(".lang-btn[data-lang]").forEach(function (button) {
      const active = button.dataset.lang === LANG;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  // localStorage is per port and the local server picks a new port each run, so
  // the choice is also stored in a cookie (cookies are per host, not per port).
  function rememberLanguage(lang) {
    try {
      window.localStorage.setItem("gh-lang", lang);
    } catch (err) {}
    try {
      document.cookie = "gh-lang=" + lang + "; path=/; max-age=31536000; SameSite=Lax";
    } catch (err) {}
  }

  async function bootApp() {
    if (bootInFlight) return;
    bootInFlight = true;
    state.booting = true;
    state.connectionError = "";
    renderSidebar();
    renderActiveView();
    try {
      const result = await api("/api/state");
      applyServerState(result.state);
      state.connectionError = "";
      state.lastRefreshAttempt = 0;
      setConnectionBanner("", false);
      renderSidebar();
      renderActiveView();
      startTimers();
      const lastScanMs = state.last_scan ? Date.parse(state.last_scan) : 0;
      if (!Number.isFinite(lastScanMs) || Date.now() - lastScanMs > 30000) {
        await refreshAll({ auto: true });
      }
    } catch (error) {
      state.booting = false;
      state.loaded = false;
      state.connectionError = error && error.message ? error.message : tr("تعذر الاتصال بالتطبيق.");
      if (error && error.isNetwork) state.connected = false;
      setConnectionBanner(state.connectionError, true);
      renderSidebar();
      renderActiveView();
    } finally {
      bootInFlight = false;
    }
  }

  function init() {
    applyStaticTranslations();
    bindLanguageSwitch();
    try {
      const offerSort = localStorage.getItem("gh-sort-offers");
      if (["ending", "newest", "discount", "title"].includes(offerSort)) state.filters.offerSort = offerSort;
      const librarySort = localStorage.getItem("gh-sort-library");
      if (["status", "ending", "newest", "title"].includes(librarySort)) state.filters.librarySort = librarySort;
    } catch (err) {}
    bindEvents();
    state.booting = true;
    renderSidebar();
    renderActiveView();
    bootApp();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
