"""Bilingual UI test for Ghanima: English + Arabic, language persistence, bridge mock.

Run from the repository root:

    python tests/ui/i18n_ui_test.py

It starts a real local Ghanima server on a random loopback port with a temporary
data folder and deterministic sample offers (no network), mocks only the browser
extension bridge in the page, and drives Microsoft Edge through Playwright.

Optional environment variables:
    GHANIMA_EDGE=C:\\path\\to\\msedge.exe   use a specific Edge executable
    GHANIMA_EDGE_CHANNEL=msedge            use Playwright's installed Edge channel (CI)
    GHANIMA_UI_SHOTS=<directory>           save screenshots there
    GHANIMA_PLAYWRIGHT_PATH=<directory>    extra sys.path entry for Playwright deps

Requires: Microsoft Edge and `python -m pip install playwright`. No browser
download is needed when using the installed Edge / the msedge channel.
"""
import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

# GitHub Actions on Windows may use a legacy code page for stdout; the test
# prints checkmarks and Arabic/English UI text. Force UTF-8 on both streams.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parents[1]
WS = ROOT
sys.path.insert(0, str(ROOT))
_EXTRA_DEPS = os.environ.get("GHANIMA_PLAYWRIGHT_PATH")
if _EXTRA_DEPS:
    sys.path.insert(0, _EXTRA_DEPS)

from playwright.sync_api import sync_playwright  # noqa: E402

from ghanima import __version__  # noqa: E402
from ghanima.controller import Controller  # noqa: E402
from ghanima.server import AppServer, RequestHandler  # noqa: E402
from ghanima.store import Store  # noqa: E402

SHOTS = Path(os.environ.get("GHANIMA_UI_SHOTS") or (Path(tempfile.gettempdir()) / "ghanima-ui-test"))

MOCK = r"""
(() => {
  const expected = () => {
    const m = document.querySelector('meta[name="gh-bridge-token"]');
    return m ? m.content : "";
  };
  const iso = () => new Date().toISOString();
  const games = {
    epic: [{ title: "Control", link: "https://store.epicgames.com/en-US/p/control", claimed: false }],
    steam: [{ title: "A Plague Tale: Innocence", link: "https://store.steampowered.com/app/752590/", claimed: false }],
    gog: [{ title: "Test GOG Giveaway", link: "https://www.gog.com/en/game/test_giveaway", img: "", description: "Free for a limited time", endDate: "2027-01-05T12:00:00Z", claimed: false }],
    indiegala: [{ title: "My Darkest Witch", link: "https://freebies.indiegala.com/my-darkest-witch", img: "", description: "", claimed: false }],
  };
  const history = [];
  const clean = () => ({ check: { problem: null }, claim: { problem: null } });
  const st = {
    isClaiming: false,
    claimProgress: null,
    active: false,
    version: "4.4.0",
    login: { epic: true, steam: true, gog: true, indiegala: true },
    stores: { epic: true, steam: true, gog: true, indiegala: true },
    games: games,
    lists: { gog: true, indiegala: true },
    health: { epic: clean(), steam: clean(), gog: clean(), indiegala: clean() },
    lastCheckAt: iso(),
  };
  window.__ghMock = { calls: [], badToken: 0 };
  window.__ghMock.state = st;
  function markClaimed(platform, title) {
    const names = { gog: "GOG", indiegala: "IndieGala", epic: "Epic Games", steam: "Steam" };
    for (const g of games[platform] || []) {
      if (title !== undefined && g.title !== title) continue;
      if (g.claimed) continue;
      g.claimed = true;
      history.push({ platform: names[platform], title: g.title, link: g.link, claimedAt: iso() });
    }
  }
  window.chrome = window.chrome || {};
  window.chrome.runtime = {
    lastError: null,
    sendMessage(extensionId, message, callback) {
      window.__ghMock.calls.push({ action: message && message.action, token: message && message.token });
      const reply = (obj) => setTimeout(() => callback(obj), 20);
      if (!message || !expected() || message.token !== expected()) {
        window.__ghMock.badToken += 1;
        reply({ ok: false, error: "unauthorized" });
        return;
      }
      const status = () => ({ ok: true, ...st, claimHistory: history.slice(), counter: history.length, lastCheckAt: iso() });
      switch (message.action) {
        case "configure": reply({ ok: true, stores: st.stores }); break;
        case "ping": reply({ ok: true, version: st.version }); break;
        case "status": reply(status()); break;
        case "claimNow":
          if (st.isClaiming) { reply({ ok: true, started: false, busy: true }); break; }
          st.isClaiming = true;
          st.claimProgress = { current: 1, total: 3 };
          reply({ ok: true, started: true, busy: false });
          setTimeout(() => {
            markClaimed("epic"); markClaimed("steam"); markClaimed("indiegala");
            st.isClaiming = false;
            st.claimProgress = null;
          }, 1300);
          break;
        case "claimOffer": {
          if (st.isClaiming) { reply({ ok: true, started: false, busy: true }); break; }
          const platform = message.platform;
          const game = (games[platform] || []).find((g) => g.title === (message.title || g.title) && g.link.replace(/\/$/, "") === String(message.link || "").replace(/\/$/, ""));
          if (!game) { reply({ ok: false, error: "not-listed" }); break; }
          st.isClaiming = true;
          st.claimProgress = { current: 1, total: 1 };
          reply({ ok: true, started: true, busy: false });
          setTimeout(() => {
            markClaimed(platform, game.title);
            st.isClaiming = false;
            st.claimProgress = null;
          }, 600);
          break;
        }
        case "openStore": reply({ ok: true, opened: true }); break;
        case "openLogin": reply({ ok: true, opened: true }); break;
        default: reply({ ok: false, error: "unknown-action" });
      }
    },
  };
})();
"""


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def iso_z(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def seed_scan(now):
    ends = iso_z(now + timedelta(days=3))
    ends_steam = iso_z(now + timedelta(days=5))
    starts = iso_z(now + timedelta(days=2))
    fetched = iso_z(now)
    return {
        "fetched_at": fetched,
        "sources": {"epic": {"ok": True, "count": 1}, "steam": {"ok": True, "count": 1}},
        "offers": [
            {
                "id": "epic:control",
                "source": "epic",
                "source_name": "Epic Games Store",
                "source_id": "control",
                "title": "Control",
                "description": "لعبة مدفوعة أصبحت مجانية لفترة محدودة على Epic Games Store.",
                "url": "https://store.epicgames.com/en-US/p/control",
                "image": "",
                "offer_type": "game",
                "type_label": "لعبة",
                "developer": "Remedy Entertainment",
                "old_price": 39.99,
                "currency": "USD",
                "discount_percent": 100,
                "starts_at": None,
                "ends_at": ends,
                "fetched_at": fetched,
            },
            {
                "id": "steam:752590",
                "source": "steam",
                "source_name": "Steam",
                "source_id": "752590",
                "title": "A Plague Tale: Innocence",
                "description": "A brother and sister fight for survival in a plague-ravaged world.",
                "url": "https://store.steampowered.com/app/752590/",
                "image": "",
                "offer_type": "game",
                "type_label": "لعبة",
                "developer": "Asobo Studio",
                "old_price": 39.99,
                "currency": "USD",
                "discount_percent": 100,
                "starts_at": None,
                "ends_at": ends_steam,
                "fetched_at": fetched,
            },
        ],
        "upcoming": [
            {
                "id": "epic:upcoming-1",
                "source": "epic",
                "source_name": "Epic Games Store",
                "title": "Upcoming Epic Game",
                "description": "عرض قادم على Epic Games Store — سنضيفه تلقائياً إلى مكتبتك عند إتاحته.",
                "url": "https://store.epicgames.com/en-US/p/upcoming-game",
                "image": "",
                "offer_type": "game",
                "type_label": "لعبة",
                "developer": "Some Studio",
                "old_price": 29.99,
                "currency": "USD",
                "discount_percent": 100,
                "starts_at": starts,
                "ends_at": None,
                "fetched_at": fetched,
            }
        ],
    }


class Lab:
    def __init__(self, name):
        self.data = Path(tempfile.mkdtemp(prefix="ghanima-ui-" + name + "-"))
        self.store = Store(self.data)
        self.scan = seed_scan(datetime.now(timezone.utc))
        self.store.apply_scan(self.scan)
        self.controller = Controller(self.store, block_external=True, fetcher=lambda: self.scan)
        self.server = AppServer(
            ("127.0.0.1", 0),
            RequestHandler,
            controller=self.controller,
            static_dir=ROOT / "web",
            favicon_path=ROOT / "assets" / "icon.ico",
            token=secrets.token_urlsafe(24),
            version=__version__,
            bridge_token=secrets.token_urlsafe(24),
        )
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/"

    def close(self):
        try:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)
        except Exception:
            pass
        shutil.rmtree(self.data, ignore_errors=True)


ARABIC_TEXT_JS = r"""
() => {
  const out = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const text = node.nodeValue || "";
    if (!/[\u0600-\u06FF]/.test(text)) continue;
    const parent = node.parentElement;
    if (!parent || parent.closest(".lang-switch, [lang='ar'], script, style, noscript")) continue;
    const style = window.getComputedStyle(parent);
    if (style.display === "none" || style.visibility === "hidden") continue;
    out.push(text.trim().slice(0, 100));
  }
  return out;
}
"""

ARABIC_ATTR_JS = r"""
() => {
  const out = [];
  document.querySelectorAll("[title],[aria-label],[placeholder]").forEach((el) => {
    if (el.closest(".lang-switch, [lang='ar']")) return;
    for (const name of ["title", "aria-label", "placeholder"]) {
      const value = el.getAttribute(name) || "";
      if (/[\u0600-\u06FF]/.test(value)) out.push(name + "=" + value.slice(0, 90));
    }
  });
  return out;
}
"""


def no_arabic(page, label):
    text = page.evaluate(ARABIC_TEXT_JS)
    check(not text, f"{label}: no Arabic text left outside the language switches (found {text[:3]})")
    attrs = page.evaluate(ARABIC_ATTR_JS)
    check(not attrs, f"{label}: no Arabic attributes left outside the language switches (found {attrs[:3]})")


def wait_toast(page, needle, timeout=12.0):
    """Poll the visible toast texts from Python (simple, independent of page JS polling)."""
    deadline = time.time() + timeout
    seen = []
    while time.time() < deadline:
        seen = page.locator(".toast-text").all_inner_texts()
        if any(needle in text for text in seen):
            return seen
        page.wait_for_timeout(120)
    raise AssertionError(f"toast containing {needle!r} did not appear; saw {seen}")


def wait_boot(page):
    page.wait_for_function(
        "() => document.querySelectorAll('article.offer-card').length >= 4 && document.querySelector('.auto-status-pill') && document.querySelector('.auto-status-pill').innerText.includes('Ready to claim')",
        timeout=20000,
    )


def launch_browser(p):
    """Prefer the installed Microsoft Edge; CI can force the msedge channel."""
    channel = os.environ.get("GHANIMA_EDGE_CHANNEL", "").strip()
    if channel:
        return p.chromium.launch(channel=channel, headless=True)
    candidates = [
        os.environ.get("GHANIMA_EDGE", ""),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return p.chromium.launch(executable_path=candidate, headless=True)
    raise RuntimeError(
        "Microsoft Edge was not found. Set GHANIMA_EDGE to msedge.exe, or "
        "GHANIMA_EDGE_CHANNEL=msedge, or install a Playwright browser."
    )


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    print("Screenshots:", SHOTS)
    labs = []
    browser = None
    errors = []
    console_errors = []
    code = 1
    try:
        lab_a = Lab("a")
        lab_b = Lab("b")
        lab_c = Lab("c")
        labs = [lab_a, lab_b, lab_c]
        with sync_playwright() as p:
            browser = launch_browser(p)
            context = browser.new_context(viewport={"width": 1320, "height": 900}, locale="en-US")
            context.add_init_script(MOCK)
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.goto(lab_a.url, wait_until="domcontentloaded")
            wait_boot(page)

            check(page.evaluate("document.documentElement.lang") == "en", "English is chosen for an en-US browser")
            check(page.evaluate("document.documentElement.dir") == "ltr", "English switches the page to LTR")
            check(page.title() == "Ghanima — Automatic Free Game Claimer", "English page title")
            check(page.locator(".brand-name").inner_text().strip() == "Ghanima", "English brand name")
            nav = page.locator(".nav-text").all_inner_texts()
            print("nav:", [n.strip() for n in nav])
            check([n.strip() for n in nav] == ["Home", "My Library", "Settings"], "English navigation labels")
            check("Automatic free-game claiming" in page.locator(".brand-tagline").inner_text(), "English brand tagline")
            check(page.locator(".nav-label").inner_text().strip() == "Menu", "English sidebar menu label")
            body = page.locator("body").inner_text()
            for needle in ["Free games", "come to you automatically.", "Refresh offers", "Claim all", "Open page", "Active offers right now", "Ready to claim", "Claimed"]:
                check(needle in body, f"English offers view contains: {needle}")
            check(page.locator(".account-chips").get_attribute("aria-label") == "Store accounts", "English store accounts aria-label")
            hero = page.locator("h1").first.inner_text()
            check("Free games" in hero and "come to you automatically." in hero, "English hero headline")
            check(page.locator(".offer-card").count() == 4, "four store offers render in English (Epic, Steam, GOG, IndieGala)")
            types = [t.strip() for t in page.locator(".offer-card .tag.type").all_inner_texts()]
            print("type labels:", types)
            check(all(t == "Game" for t in types), "backend Arabic type_label is shown as Game in English")
            check("A paid game, free for a limited time on the Epic Games Store." in body, "backend Arabic offer description is shown in English")
            check("Coming soon" in body and "Upcoming Epic Game" in body, "English upcoming section")
            check(page.locator(".upcoming-section").get_attribute("aria-label") == "Upcoming offers", "English upcoming section aria-label")
            check("Last scan" in page.locator("#sidebarScan").inner_text(), "English sidebar scan status")
            check(page.evaluate("window.__ghMock.badToken") == 0, "every mocked bridge call carried the page token")
            calls = page.evaluate("window.__ghMock.calls.map(c => c.action)")
            check("configure" in calls and "status" in calls, "bridge configure + status were called")
            no_arabic(page, "English offers view (before claiming)")
            page.screenshot(path=str(SHOTS / "en-offers.png"), full_page=True)

            # --- smart claim one offer ------------------------------------------------
            gog_card = page.locator("article.offer-card", has_text="Test GOG Giveaway").first
            gog_card.locator('[data-action="claim-offer"]').click()
            wait_toast(page, "Claimed: Test GOG Giveaway")
            print("PASS: English success toast for the GOG smart claim")
            page.wait_for_function(
                """() => {
                    const c = Array.from(document.querySelectorAll('article.offer-card')).find(el => (el.textContent || '').includes('Test GOG Giveaway'));
                    return c && c.innerText.includes('Auto-claimed') && !c.querySelector('[data-action="claim-offer"]');
                }""",
                timeout=15000,
            )
            print("PASS: GOG card turned into Auto-claimed in English")
            messages = page.locator(".toast-text").all_inner_texts()
            print("toasts:", messages)
            check(any("Started claiming" in m and "Test GOG Giveaway" in m for m in messages), "English start-claim message is composed correctly")
            check(page.locator("article.offer-card", has_text="Test GOG Giveaway").locator('[data-action="open"]').count() == 1, "open-page button is still offered in English")
            no_arabic(page, "English offers view (after single claim)")

            # --- claim all --------------------------------------------------------------
            page.locator('[data-action="claim-now"]').click()
            page.wait_for_function(
                "() => { const p = document.querySelector('.claim-progress'); return p && (p.innerText || '').includes('Claiming offer 1 of 3') && (p.innerText || '').includes('This continues in the background'); }",
                timeout=8000,
            )
            print("PASS: English claim-all progress (1 of 3)")
            page.wait_for_function(
                "() => { const p = document.querySelector('.auto-status-pill'); return p && (p.innerText || '').includes('Everything is claimed'); }",
                timeout=20000,
            )
            print("PASS: English status pill shows Everything is claimed")
            check(page.locator("article.offer-card .status-chip", has_text="Auto-claimed").count() == 4, "all four cards show Auto-claimed in English")
            wait_toast(page, "Claimed 3 new offers")
            print("PASS: English multi-claim toast (Claimed 3 new offers)")
            no_arabic(page, "English offers view (after claim all)")
            page.screenshot(path=str(SHOTS / "en-claimed.png"), full_page=True)

            # --- library ----------------------------------------------------------------
            page.locator('.nav-item[data-nav="library"]').click()
            page.wait_for_function("() => document.querySelectorAll('.library-row').length === 4", timeout=15000)
            body = page.locator("body").inner_text()
            for needle in ["Your library", "Every offer that arrived, saved for you."]:
                check(needle in body, f"English library view contains: {needle}")
            check("Claimed" in body and "Auto-claimed" in body, "English library status labels")
            no_arabic(page, "English library view")
            page.screenshot(path=str(SHOTS / "en-library.png"), full_page=True)

            # --- settings ---------------------------------------------------------------
            page.locator('.nav-item[data-nav="settings"]').click()
            page.wait_for_function("() => document.querySelector('.settings-grid') !== null", timeout=10000)
            body = page.locator("body").inner_text()
            for needle in ["Simple… and fully automatic.", "Auto-claim", "Refresh offer list", "How does Ghanima work?", "Language", "Data & privacy", "Choose the language of the Ghanima interface. The change applies immediately.", "Mustafa S.AL-Nafaai", "GPL-3.0", "License", "Version"]:
                check(needle in body, f"English settings view contains: {needle}")
            check(page.locator(".settings-about").get_attribute("aria-label") == "About", "English about card aria-label")
            settings_buttons = page.locator(".lang-switch.is-wide .lang-btn")
            check(settings_buttons.count() == 2, "settings has both language buttons")
            check(settings_buttons.nth(1).get_attribute("aria-pressed") == "true", "English language button is active in settings")
            side_buttons = page.locator(".sidebar-footer .lang-btn")
            check(side_buttons.nth(1).get_attribute("aria-pressed") == "true", "English language button is active in the sidebar")
            no_arabic(page, "English settings view")
            page.screenshot(path=str(SHOTS / "en-settings.png"), full_page=True)

            # --- responsive overflow in English ----------------------------------------
            for width in (1100, 820, 430):
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(350)
                sizes = page.evaluate("({scroll: document.documentElement.scrollWidth, width: window.innerWidth})")
                check(sizes["scroll"] <= sizes["width"] + 1, f"no horizontal overflow at {width}px in English ({sizes})")
            page.set_viewport_size({"width": 1320, "height": 900})
            page.wait_for_timeout(250)

            # --- switch to Arabic inside the settings view ------------------------------
            page.locator('.lang-switch.is-wide .lang-btn[data-lang="ar"]').click()
            page.wait_for_function("() => document.documentElement.lang === 'ar' && document.documentElement.dir === 'rtl'", timeout=15000)
            page.wait_for_function("() => Array.from(document.querySelectorAll('.nav-text')).some(el => el.innerText.trim() === 'الرئيسية')", timeout=15000)
            check(page.title() == "غنيمة — Ghanima", "Arabic page title after switching")
            check("غنيمة" in page.locator(".brand-name").inner_text(), "Arabic brand name after switching")
            check("ألعاب مجانية" in page.locator("h1").first.inner_text(), "Arabic hero headline after switching")
            check("الرئيسية" in page.locator(".nav-text").all_inner_texts()[0], "Arabic navigation after switching")
            state = page.evaluate("({ls: localStorage.getItem('gh-lang'), cookie: document.cookie})")
            check(state["ls"] == "ar", "language choice is stored in localStorage")
            check("gh-lang=ar" in state["cookie"], "language choice is stored in a cookie for the next run (new port)")
            page.screenshot(path=str(SHOTS / "ar-offers.png"), full_page=True)
            side_ar = page.locator(".sidebar-footer .lang-btn[data-lang='ar']")
            check("is-active" in (side_ar.get_attribute("class") or ""), "Arabic button is active after switching")

            # --- cookie survives a new local port (new run) -----------------------------
            page_b = context.new_page()
            page_b.on("pageerror", lambda exc: errors.append("page_b: " + str(exc)))
            page_b.goto(lab_b.url, wait_until="domcontentloaded")
            page_b.wait_for_function("() => Array.from(document.querySelectorAll('.nav-text')).some(el => el.innerText.trim() === 'الرئيسية')", timeout=15000)
            check(page_b.evaluate("document.documentElement.lang") == "ar" and page_b.evaluate("document.documentElement.dir") == "rtl", "saved Arabic choice carries over to a new port (new run)")
            check(page_b.evaluate("localStorage.getItem('gh-lang')") is None, "the new port had no localStorage yet (came from the cookie)")
            page_b.locator('.sidebar-footer .lang-btn[data-lang="en"]').click()
            page_b.wait_for_function("() => document.documentElement.lang === 'en' && document.querySelectorAll('.nav-text').length === 3", timeout=15000)
            page_b.wait_for_function("() => Array.from(document.querySelectorAll('.nav-text')).some(el => el.innerText.trim() === 'Home')", timeout=15000)
            check("gh-lang=en" in page_b.evaluate("document.cookie"), "switching back to English stores the cookie")
            page_c = context.new_page()
            page_c.on("pageerror", lambda exc: errors.append("page_c: " + str(exc)))
            page_c.goto(lab_c.url, wait_until="domcontentloaded")
            page_c.wait_for_function("() => Array.from(document.querySelectorAll('.nav-text')).some(el => el.innerText.trim() === 'Home')", timeout=15000)
            check(page_c.evaluate("document.documentElement.lang") == "en", "English choice also carries over to another new port")
            check(page_c.evaluate("localStorage.getItem('gh-lang')") is None, "third port read the language from the cookie")

            # --- Arabic default for ar-IQ browsers --------------------------------------
            context_ar = browser.new_context(viewport={"width": 1320, "height": 900}, locale="ar-IQ")
            context_ar.add_init_script(MOCK)
            page_ar = context_ar.new_page()
            page_ar.on("pageerror", lambda exc: errors.append("ar: " + str(exc)))
            page_ar.on("console", lambda msg: console_errors.append("ar: " + msg.text) if msg.type == "error" else None)
            page_ar.goto(lab_a.url, wait_until="domcontentloaded")
            page_ar.wait_for_function(
                "() => document.querySelectorAll('article.offer-card').length >= 4 && document.querySelector('.auto-status-pill') && document.querySelector('.auto-status-pill').innerText.includes('جاهز للاستلام')",
                timeout=20000,
            )
            check(page_ar.evaluate("document.documentElement.lang") == "ar" and page_ar.evaluate("document.documentElement.dir") == "rtl", "Arabic is the default for an ar-IQ browser")
            check(page_ar.title() == "غنيمة — Ghanima", "Arabic default page title")
            body_ar = page_ar.locator("body").inner_text()
            for needle in ["الرئيسية", "مكتبتي", "الإعدادات", "ألعاب مجانية", "استلم", "استلام الكل", "جاهز للاستلام"]:
                check(needle in body_ar, f"Arabic default view contains: {needle}")
            check(page_ar.locator("article.offer-card").count() == 4, "four offers render in Arabic")
            check("لعبة" in page_ar.locator("article.offer-card .tag.type").all_inner_texts(), "Arabic type labels still render")
            page_ar.screenshot(path=str(SHOTS / "ar-default.png"), full_page=True)
            for width in (1100, 820, 430):
                page_ar.set_viewport_size({"width": width, "height": 900})
                page_ar.wait_for_timeout(300)
                sizes = page_ar.evaluate("({scroll: document.documentElement.scrollWidth, width: window.innerWidth})")
                check(sizes["scroll"] <= sizes["width"] + 1, f"no horizontal overflow at {width}px in Arabic ({sizes})")

            context_ar.close()
            browser.close()
            browser = None
            check(not errors, f"no uncaught page errors: {errors}")
            check(not console_errors, f"no console errors: {console_errors}")
            code = 0
            print("UI_I18N_OK")
    except Exception:
        print("UI_I18N_FAILED")
        traceback.print_exc()
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
    finally:
        for lab in labs:
            lab.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
