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
  function markClaimed(platform, title, verification) {
    const names = { gog: "GOG", indiegala: "IndieGala", epic: "Epic Games", steam: "Steam" };
    for (const g of games[platform] || []) {
      if (title !== undefined && g.title !== title) continue;
      if (g.claimed) continue;
      g.claimed = true;
      const record = { platform: names[platform], title: g.title, link: g.link, claimedAt: iso() };
      if (verification) record.verification = verification;
      history.push(record);
    }
  }
  window.__ghMock.markClaimed = markClaimed;
  window.__ghMock.pushHistory = (record) => history.push(record);
  window.__ghMock.history = history;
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
          }, typeof st.claimDelayMs === "number" ? st.claimDelayMs : 600);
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


def seed_activity(lab):
    """Seed the real Store behind the Activity page through its public API.

    Source health gets real counters (Epic succeeds with a measured response
    time, Steam fails with a 429), 25 manual mark/unmark cycles create 50
    events, a failed Epic claim has an elapsed backoff, a Steam claim needs
    sign-in, and two synthetic engine-history entries are imported (one
    verified, one unverified).
    """
    now = datetime.now(timezone.utc)
    scan = dict(lab.scan)
    scan["sources"] = {
        "epic": {"ok": True, "count": 1, "elapsed_ms": 412, "attempts": 2, "retries": 1},
        "steam": {
            "ok": False,
            "count": 0,
            "error": "المتجر رد بخطأ (429)",
            "error_code": "rate_limited",
            "http_status": 429,
            "retry_after_s": 30,
            "elapsed_ms": 812,
            "attempts": 3,
            "retries": 2,
        },
    }
    lab.store.apply_scan(scan)
    for _ in range(25):
        lab.store.set_claimed("epic:control", True)
        lab.store.set_claimed("epic:control", False)
    lab.store.claim_attempt("epic:control", "ui-failed-attempt")
    failed = lab.store.claim_result(
        "epic:control",
        "failed",
        attempt_id="ui-failed-attempt",
        code="network",
        message="connection reset",
        now=now - timedelta(minutes=5),
    )
    assert failed["applied"], failed
    lab.store.claim_attempt("steam:752590", "ui-login-attempt")
    login = lab.store.claim_result(
        "steam:752590",
        "needs_login",
        attempt_id="ui-login-attempt",
        code="signed-out",
        message="session expired",
        now=now,
    )
    assert login["applied"], login
    lab.store.import_claims(
        [
            {
                "title": "Old Verified Game",
                "platform": "GOG",
                "link": "https://www.gog.com/en/game/old_verified",
                "claimedAt": iso_z(now - timedelta(days=2)),
                "verification": {
                    "result": "verified",
                    "method": "gog-status",
                    "checkedAt": iso_z(now - timedelta(days=2)),
                },
            },
            {
                "title": "Old Unconfirmed Game",
                "platform": "Epic Games",
                "link": "https://store.epicgames.com/en-US/p/old_unconfirmed",
                "claimedAt": iso_z(now - timedelta(days=3)),
            },
        ]
    )


def wait_claim_state(page, offer_id, states, timeout=20000):
    page.wait_for_function(
        """(args) => {
            const row = document.querySelector('.claim-row[data-claim-id="' + args.id + '"]');
            return !!row && args.states.includes(row.getAttribute('data-claim-state'));
        }""",
        arg={"id": offer_id, "states": list(states)},
        timeout=timeout,
    )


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
            check(
                [n.strip() for n in nav] == ["Home", "My Library", "Activity & history", "Settings"],
                "English navigation labels include the Activity page",
            )
            check(page.locator(".nav-item[data-nav]").count() == 4, "sidebar has four navigation buttons")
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
                    const chip = c && c.querySelector('.status-chip');
                    return c && c.innerText.includes('Auto-claimed') && !c.querySelector('[data-action="claim-offer"]') && chip && chip.innerText.includes('Claimed');
                }""",
                timeout=15000,
            )
            print("PASS: GOG card turned into Auto-claimed in English")
            gog_claims = [c for c in lab_a.store.state["claims"].values() if c.get("platform") == "gog"]
            check(
                len(gog_claims) == 1 and gog_claims[0]["state"] in ("claimed", "unverified", "verified"),
                "the GOG smart claim was recorded in the real Store claim ledger",
            )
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
            page.wait_for_function(
                """() => {
                    const chips = Array.from(document.querySelectorAll('article.offer-card .status-chip'));
                    return chips.length === 4 && chips.every((c) => /^(Claimed|Verified)/.test((c.innerText || '').trim()));
                }""",
                timeout=20000,
            )
            cards_chips = [t.strip() for t in page.locator("article.offer-card .status-chip").all_inner_texts()]
            print("claim chips:", cards_chips)
            check(
                len(cards_chips) == 4 and all(t.startswith("Claimed") or t == "Verified" for t in cards_chips),
                "all four cards show a terminal ledger chip in English (Claimed / Claimed — unverified / Verified)",
            )
            check(page.locator("article.offer-card .btn-auto-claimed").count() == 4, "all four cards show the Auto-claimed marker in English")
            wait_toast(page, "Claimed 3 new offers")
            print("PASS: English multi-claim toast (Claimed 3 new offers)")
            ledger_platforms = {c.get("platform") for c in lab_a.store.state["claims"].values()}
            check(
                {"epic", "steam", "gog", "indiegala"} <= ledger_platforms,
                "claim all + history import recorded every store in the ledger",
            )
            terminal = {"claimed", "verified", "unverified", "manual"}
            terminal_states = {c["offer_id"]: c["state"] for c in lab_a.store.state["claims"].values() if c.get("platform") in {"epic", "steam", "gog", "indiegala"}}
            check(all(state in terminal for state in terminal_states.values()), "all four store claims are terminal in the ledger")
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
            for needle in ["Simple… and fully automatic.", "Auto-claim", "Refresh offer list", "How does Ghanima work?", "Language", "Data & privacy", "Choose the language of the Ghanima interface. The change applies immediately.", "Mustafa Saad Mutashar Al-Nafaai", "GPL-3.0", "License", "Version"]:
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

            # ================= Activity & history (English, real seeded ledger) =================
            lab_d = Lab("d")
            labs.append(lab_d)
            seed_activity(lab_d)
            page_d = context.new_page()
            page_d.on("pageerror", lambda exc: errors.append("activity: " + str(exc)))
            page_d.on("console", lambda msg: console_errors.append("activity: " + msg.text) if msg.type == "error" else None)
            page_d.goto(lab_d.url, wait_until="domcontentloaded")
            wait_boot(page_d)
            page_d.evaluate("window.__ghMock.state.login.steam = false")
            activity_nav = page_d.locator('.nav-item[data-nav="activity"]')
            check(activity_nav.count() == 1, "sidebar exposes the Activity nav button")
            activity_nav.click()
            page_d.wait_for_function("() => document.querySelector('.activity-view') !== null", timeout=10000)
            check(activity_nav.get_attribute("aria-current") == "page", "Activity nav carries aria-current after navigating")
            check("is-active" in (activity_nav.get_attribute("class") or ""), "Activity nav is highlighted")
            page_d.wait_for_function(
                "() => { const el = document.querySelector('.health-card[data-store=\"engine\"]'); return el && el.innerText.includes('Signed out'); }",
                timeout=12000,
            )
            body_d = page_d.locator("#view").inner_text()
            for needle in [
                "Activity & history", "Store & engine health", "Store list check", "Response time",
                "412 ms", "812 ms", "2 / 1", "3 / 2", "Consecutive failures", "Total failures",
                "The store returned an error (429)", "rate_limited", "HTTP 429", "Next retry:",
                "Claims ledger", "Event log", "Needs attention", "4.4.0", "Signed out",
            ]:
                check(needle in body_d, f"English Activity view contains: {needle}")
            epic_health_text = page_d.locator('.health-card[data-store="epic"]').inner_text()
            check(
                "Connected" in epic_health_text and "412 ms" in epic_health_text and "2 / 1" in epic_health_text,
                "Epic store health shows the seeded response time and attempts/retries",
            )
            steam_health_text = page_d.locator('.health-card[data-store="steam"]').inner_text()
            check(
                "Error" in steam_health_text and "812 ms" in steam_health_text and "3 / 2" in steam_health_text,
                "Steam store health shows the seeded error timing and attempts/retries",
            )
            check("The store returned an error (429)" in steam_health_text, "Steam store error text is localized from the backend Arabic message")
            check("rate_limited" in steam_health_text and "HTTP 429" in steam_health_text, "Steam store health shows error_code and HTTP status")
            check("Next retry:" in steam_health_text, "a failing store shows its next retry time")
            gog_health_text = page_d.locator('.health-card[data-store="gog"]').inner_text()
            check(
                "Connected" in gog_health_text and "0 ms" not in gog_health_text and "—" in gog_health_text,
                "engine-synced store health does not invent a response time",
            )
            engine_text = page_d.locator('.health-card[data-store="engine"]').inner_text()
            check("4.4.0" in engine_text and "Signed out" in engine_text, "engine card shows the bridge version and signed-out session")
            check(page_d.locator('.health-card[data-store="engine"] .engine-account').count() == 4, "engine card lists all four store sessions")
            check("Connected" in page_d.locator('.engine-account[data-platform="epic"]').inner_text(), "engine card shows connected sessions")

            # --- claims ledger ----------------------------------------------------------
            check(page_d.locator(".claim-row").count() == 4, "Activity lists the seeded claims (failed, needs_login, verified, unverified)")
            chip_texts = [t.strip() for t in page_d.locator(".claim-row .status-chip").all_inner_texts()]
            print("ledger chips:", chip_texts)
            check(
                any(t.startswith("Claim failed") for t in chip_texts)
                and "Needs sign-in" in chip_texts
                and "Verified" in chip_texts
                and "Claimed — unverified" in chip_texts,
                "ledger chips use distinct honest states (failed / needs sign-in / verified / claimed — unverified)",
            )
            epic_row = page_d.locator('.claim-row[data-claim-id="epic:control"]')
            epic_text = epic_row.inner_text()
            check(epic_row.get_attribute("data-claim-state") == "failed", "failed claim state is shown in the ledger")
            check("Claim failed" in epic_text and "Connection failed" in epic_text, "failed chip shows a short localized reason")
            check("Couldn't reach the store." in epic_text and "network" in epic_text, "failed claim shows the localized error and code")
            check("Next retry:" in epic_text, "failed claim shows its next retry time")
            epic_retry = epic_row.locator('[data-action="claim-offer"]')
            check(epic_retry.count() == 1 and epic_retry.is_enabled(), "an elapsed backoff offers an enabled Retry claim button")
            check("Retry claim" in epic_retry.inner_text(), "retry button is labelled in English")
            steam_row = page_d.locator('.claim-row[data-claim-id="steam:752590"]')
            steam_text = steam_row.inner_text()
            check(steam_row.get_attribute("data-claim-state") == "needs_login", "needs_login claim state is shown in the ledger")
            check("Needs sign-in" in steam_text, "needs_login row shows the Needs sign-in chip")
            check("The account is not signed in to the store." in steam_text and "signed-out" in steam_text, "needs_login row localizes its error code")
            check(
                steam_row.locator('[data-action="login"][data-platform="steam"]').count() == 1,
                "needs_login row offers a Sign in button for its platform when signed out",
            )
            verified_text = page_d.locator(".claim-row", has_text="Old Verified Game").inner_text()
            check(
                "Verified" in verified_text and "GOG status" in verified_text and "Old Verified Game" in verified_text,
                "verified synthetic engine-history claim renders with its verification method",
            )
            unverified_text = page_d.locator(".claim-row", has_text="Old Unconfirmed Game").inner_text()
            check(
                "Claimed — unverified" in unverified_text and "Engine history" in unverified_text,
                "unverified imported claim is shown honestly as unverified",
            )

            # --- filters ----------------------------------------------------------------
            page_d.select_option("#claimStateFilter", "verified")
            page_d.wait_for_function("() => document.querySelectorAll('.claim-row').length === 1", timeout=8000)
            check("Old Verified Game" in page_d.locator(".claim-row").inner_text(), "state filter narrows the ledger to verified claims")
            page_d.select_option("#claimStateFilter", "all")
            page_d.select_option("#claimStoreFilter", "steam")
            page_d.wait_for_function(
                "() => { const rows = document.querySelectorAll('.claim-row'); return rows.length === 1 && rows[0].getAttribute('data-claim-id') === 'steam:752590'; }",
                timeout=8000,
            )
            print("PASS: store filter narrows the ledger")
            page_d.select_option("#claimStoreFilter", "all")
            page_d.wait_for_function("() => document.querySelectorAll('.claim-row').length === 4", timeout=8000)

            # --- needs_login -> sign-in -> retry ----------------------------------------
            steam_row.locator('[data-action="login"]').click()
            page_d.wait_for_function(
                "() => (window.__ghMock.calls || []).some(c => c.action === 'openLogin')",
                timeout=8000,
            )
            check(
                page_d.evaluate("window.__ghMock.calls.filter(c => c.action === 'openLogin').length") >= 1,
                "Sign in calls the existing openLogin bridge action",
            )
            page_d.evaluate("window.__ghMock.state.login.steam = true")
            page_d.wait_for_function(
                """() => {
                    const row = document.querySelector('.claim-row[data-claim-id="steam:752590"]');
                    return row && row.getAttribute('data-claim-state') === 'needs_login' && row.querySelector('[data-action="claim-offer"]');
                }""",
                timeout=12000,
            )
            print("PASS: needs_login row turns into a retry action once the store session is signed in")

            # --- failed -> retry claim (real /api/claims/attempt + result) --------------
            page_d.locator('.claim-row[data-claim-id="epic:control"] [data-action="claim-offer"]').click()
            wait_toast(page_d, "Claimed: Control")
            print("PASS: retrying a failed claim goes through the engine and toasts")
            wait_claim_state(page_d, "epic:control", ("claimed", "unverified", "verified"))
            check(
                page_d.locator('.claim-row[data-claim-id="epic:control"] .status-chip').inner_text().startswith("Claimed"),
                "retried claim turns terminal in the ledger",
            )
            epic_claim = lab_d.store.state["claims"]["epic:control"]
            check(
                epic_claim["state"] in ("claimed", "unverified", "verified") and epic_claim["attempts"] == 2,
                "ledger recorded the second attempt through /api/claims/attempt",
            )

            # --- needs_login after sign-in -> retry claim -------------------------------
            page_d.locator('.claim-row[data-claim-id="steam:752590"] [data-action="claim-offer"]').click()
            wait_toast(page_d, "Claimed: A Plague Tale: Innocence")
            wait_claim_state(page_d, "steam:752590", ("claimed", "unverified", "verified"))
            print("PASS: retrying a needs_login claim after sign-in succeeds")

            # --- bridge claim history with verification upgrades the claim -------------
            page_d.evaluate(
                """() => window.__ghMock.pushHistory({
                    platform: "Steam",
                    title: "A Plague Tale: Innocence",
                    link: "https://store.steampowered.com/app/752590/",
                    claimedAt: new Date().toISOString(),
                    verification: {result: "verified", method: "steam-library", note: "In library"}
                })"""
            )
            wait_claim_state(page_d, "steam:752590", ("verified",))
            steam_verified = page_d.locator('.claim-row[data-claim-id="steam:752590"]').inner_text()
            check(
                "Verified" in steam_verified and "Steam library" in steam_verified and "In library" in steam_verified,
                "verified claim history from the bridge upgrades the claim and shows method/note",
            )
            print("PASS: bridge claim history with verification was imported through /api/claims/import")
            page_d.locator('.nav-item[data-nav="offers"]').click()
            page_d.wait_for_function("() => document.querySelector('article.offer-card') !== null", timeout=8000)
            steam_card = page_d.locator("article.offer-card", has_text="A Plague Tale: Innocence")
            check(steam_card.locator(".status-chip").inner_text().strip() == "Verified", "verified ledger claim shows the Verified chip on the offer card")
            check(steam_card.locator('[data-action="claim-offer"]').count() == 0, "terminal verified offer has no claim button on the card")
            page_d.locator('.nav-item[data-nav="activity"]').click()
            page_d.wait_for_function("() => document.querySelector('.activity-view') !== null", timeout=10000)

            # --- verified is sticky -----------------------------------------------------
            downgrade = lab_d.store.claim_result("steam:752590", "failed", code="network", message="should be ignored")
            check(
                downgrade["applied"] is False and downgrade["reason"] == "protected",
                "backend refuses to downgrade a verified claim (protected)",
            )
            lab_d.store.import_claims(
                [
                    {
                        "title": "A Plague Tale: Innocence",
                        "platform": "Steam",
                        "link": "https://store.steampowered.com/app/752590/",
                        "claimedAt": iso_z(datetime.now(timezone.utc) - timedelta(days=4)),
                    }
                ]
            )
            check(lab_d.store.state["claims"]["steam:752590"]["state"] == "verified", "verified claim stays verified after an unverified history record")
            verified_epic = lab_d.store.verify_claim("epic:control", "verified", "library-check", note="Confirmed in library")
            check(verified_epic["applied"] is True, "backend verify upgrades a claimed result and logs claim_verified")
            page_d.reload(wait_until="domcontentloaded")
            wait_boot(page_d)
            page_d.locator('.nav-item[data-nav="activity"]').click()
            page_d.wait_for_function(
                "() => document.querySelector('.claim-row[data-claim-id=\"steam:752590\"]') !== null",
                timeout=10000,
            )
            page_d.wait_for_function(
                "() => document.querySelector('.claim-row[data-claim-id=\"epic:control\"]') && document.querySelector('.claim-row[data-claim-id=\"epic:control\"]').getAttribute('data-claim-state') === 'verified'",
                timeout=10000,
            )
            check(
                page_d.locator('.claim-row[data-claim-id="steam:752590"]').get_attribute("data-claim-state") == "verified"
                and page_d.locator('.claim-row[data-claim-id="epic:control"]').get_attribute("data-claim-state") == "verified",
                "verified state survives a reload and stays sticky in the UI",
            )
            page_d.screenshot(path=str(SHOTS / "en-activity.png"), full_page=True)

            # --- event log --------------------------------------------------------------
            current_events = len(lab_d.store.state["events"])
            check(current_events > 40, f"the seeded ledger has more than 40 events ({current_events})")
            check(page_d.locator(".event-item").count() == 40, "event log starts with the latest 40 entries")
            more_events = page_d.locator('[data-action="more-events"]')
            check(more_events.count() == 1, "event log offers a Show more toggle")
            more_events.click()
            page_d.wait_for_function(
                "(n) => document.querySelectorAll('.event-item').length === Math.min(n, 80)",
                arg=current_events,
                timeout=8000,
            )
            check(page_d.locator(".event-item").count() == min(current_events, 80), "Show more reveals older events (up to 80)")
            event_types = page_d.evaluate("Array.from(document.querySelectorAll('.event-item')).map(e => e.dataset.eventType)")
            for event_type in (
                "claim_requested", "claim_failed", "claim_needs_login", "claim_verified",
                "claim_imported", "manual_claimed", "manual_unmarked",
            ):
                check(event_type in event_types, f"event log includes {event_type} entries")
            event_text = page_d.locator(".event-list").inner_text()
            for needle in [
                "Claim requested for “Control”", "Claim failed for “Control”",
                "Verified claim of “Control”", "“Old Verified Game” imported from engine history",
                "“Old Unconfirmed Game” imported from engine history",
                "marked as claimed manually", "unmarked as claimed",
            ]:
                check(needle in event_text, f"event log renders localized human text: {needle}")

            # --- pending claim + fresh engine health problem -> failed (captcha) ----------
            page_d.locator('.nav-item[data-nav="offers"]').click()
            page_d.wait_for_function("() => document.querySelectorAll('article.offer-card').length === 4", timeout=10000)
            page_d.evaluate("window.__ghMock.state.claimDelayMs = 15000")
            indie_card = page_d.locator("article.offer-card", has_text="My Darkest Witch").first
            indie_card.locator('[data-action="claim-offer"]').click()
            page_d.wait_for_function(
                """() => {
                    const c = Array.from(document.querySelectorAll('article.offer-card')).find(el => (el.textContent || '').includes('My Darkest Witch'));
                    return c && c.querySelector('.is-loading');
                }""",
                timeout=8000,
            )
            page_d.evaluate(
                """() => {
                    window.__ghMock.state.health.indiegala.claim = {
                        problem: "captcha", at: new Date().toISOString(), detail: "solve captcha", detailKey: null, game: null
                    };
                }"""
            )
            wait_toast(page_d, "Security check required")
            print("PASS: a fresh engine health problem produces a specific localized failure toast")
            page_d.wait_for_function(
                """() => {
                    const c = Array.from(document.querySelectorAll('article.offer-card')).find(el => (el.textContent || '').includes('My Darkest Witch'));
                    return c && c.innerText.includes('Claim failed') && c.querySelector('[data-claim-retry]');
                }""",
                timeout=15000,
            )
            indie_id = next(o["id"] for o in lab_d.store.state["library"].values() if o.get("source") == "indiegala")
            indie_claim = lab_d.store.state["claims"].get(indie_id)
            check(
                indie_claim is not None and indie_claim["state"] == "failed" and indie_claim["last_error"]["code"] == "captcha",
                "a fresh captcha health problem settles the pending claim as failed/captcha in the ledger",
            )
            indie_card_text = page_d.locator("article.offer-card", has_text="My Darkest Witch").first.inner_text()
            check("Claim failed" in indie_card_text and "Verification needed" in indie_card_text, "failed card chip shows the short localized reason")
            check("Retry in" in indie_card_text, "failed card shows a disabled retry countdown until next_retry_at")
            check(
                page_d.locator("article.offer-card", has_text="My Darkest Witch").first.locator('[data-action="claim-offer"]').count() == 0,
                "the retry action is withheld while the backoff is still active",
            )
            check(
                page_d.locator("article.offer-card", has_text="My Darkest Witch").first.locator("[data-claim-retry-label]").inner_text().startswith("Retry in"),
                "countdown button carries the English retry label",
            )
            page_d.locator('.nav-item[data-nav="activity"]').click()
            page_d.wait_for_function(
                "(id) => { const row = document.querySelector('.claim-row[data-claim-id=\"' + id + '\"]'); return row && row.getAttribute('data-claim-state') === 'failed'; }",
                arg=indie_id,
                timeout=10000,
            )
            indie_row_text = page_d.locator('.claim-row[data-claim-id="' + indie_id + '"]').inner_text()
            check("Claim failed" in indie_row_text and "Verification needed" in indie_row_text, "Activity shows the new failed claim with its reason")
            check("Next retry:" in indie_row_text and "captcha" in indie_row_text, "Activity shows the retry ETA and the error code")
            check(
                page_d.locator('.claim-row[data-claim-id="' + indie_id + '"] [data-claim-retry]').count() == 1,
                "Activity offers a disabled countdown button while the retry backoff is active",
            )
            page_d.evaluate("window.__ghMock.state.claimDelayMs = 600")

            no_arabic(page_d, "English Activity view")
            page_d.screenshot(path=str(SHOTS / "en-activity.png"), full_page=True)
            for width in (1100, 820, 430):
                page_d.set_viewport_size({"width": width, "height": 900})
                page_d.wait_for_timeout(300)
                sizes = page_d.evaluate("({scroll: document.documentElement.scrollWidth, width: window.innerWidth})")
                check(sizes["scroll"] <= sizes["width"] + 1, f"no horizontal overflow at {width}px in the English Activity view ({sizes})")
            page_d.set_viewport_size({"width": 1320, "height": 900})

            # --- switch to Arabic inside the settings view ------------------------------
            # The settings view can be re-rendered by a background status poll while
            # Playwright waits for the button to become stable. Dispatch the click to the
            # button itself so this language-behaviour check is not timing-sensitive.
            page.locator('.lang-switch.is-wide .lang-btn[data-lang="ar"]').dispatch_event("click")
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
            page_b.locator(".sidebar-footer .lang-btn[data-lang='en']").dispatch_event("click")
            page_b.wait_for_function("() => document.documentElement.lang === 'en' && document.querySelectorAll('.nav-text').length === 4", timeout=15000)
            page_b.wait_for_function("() => Array.from(document.querySelectorAll('.nav-text')).some(el => el.innerText.trim() === 'Home')", timeout=15000)
            check("gh-lang=en" in page_b.evaluate("document.cookie"), "switching back to English stores the cookie")
            page_c = context.new_page()
            page_c.on("pageerror", lambda exc: errors.append("page_c: " + str(exc)))
            page_c.goto(lab_c.url, wait_until="domcontentloaded")
            page_c.wait_for_function("() => Array.from(document.querySelectorAll('.nav-text')).some(el => el.innerText.trim() === 'Home')", timeout=15000)
            check(page_c.evaluate("document.documentElement.lang") == "en", "English choice also carries over to another new port")
            check(page_c.evaluate("localStorage.getItem('gh-lang')") is None, "third port read the language from the cookie")

            # --- Arabic default for ar-IQ browsers --------------------------------------
            # A fresh lab keeps the default (unclaimed) offers view; lab_d below
            # covers the Arabic Activity page with a populated claim ledger.
            lab_e = Lab("e")
            labs.append(lab_e)
            context_ar = browser.new_context(viewport={"width": 1320, "height": 900}, locale="ar-IQ")
            context_ar.add_init_script(MOCK)
            page_ar = context_ar.new_page()
            page_ar.on("pageerror", lambda exc: errors.append("ar: " + str(exc)))
            page_ar.on("console", lambda msg: console_errors.append("ar: " + msg.text) if msg.type == "error" else None)
            page_ar.goto(lab_e.url, wait_until="domcontentloaded")
            page_ar.wait_for_function(
                "() => document.querySelectorAll('article.offer-card').length >= 4 && document.querySelector('.auto-status-pill') && document.querySelector('.auto-status-pill').innerText.includes('جاهز للاستلام')",
                timeout=20000,
            )
            check(page_ar.evaluate("document.documentElement.lang") == "ar" and page_ar.evaluate("document.documentElement.dir") == "rtl", "Arabic is the default for an ar-IQ browser")
            check(page_ar.title() == "غنيمة — Ghanima", "Arabic default page title")
            body_ar = page_ar.locator("body").inner_text()
            for needle in ["الرئيسية", "مكتبتي", "النشاط والسجل", "الإعدادات", "ألعاب مجانية", "استلم", "استلام الكل", "جاهز للاستلام"]:
                check(needle in body_ar, f"Arabic default view contains: {needle}")
            check(page_ar.locator("article.offer-card").count() == 4, "four offers render in Arabic")
            check("لعبة" in page_ar.locator("article.offer-card .tag.type").all_inner_texts(), "Arabic type labels still render")
            page_ar.screenshot(path=str(SHOTS / "ar-default.png"), full_page=True)
            for width in (1100, 820, 430):
                page_ar.set_viewport_size({"width": width, "height": 900})
                page_ar.wait_for_timeout(300)
                sizes = page_ar.evaluate("({scroll: document.documentElement.scrollWidth, width: window.innerWidth})")
                check(sizes["scroll"] <= sizes["width"] + 1, f"no horizontal overflow at {width}px in Arabic ({sizes})")

            # --- Arabic Activity view (empty ledger on the fresh lab) -------------------
            page_ar.set_viewport_size({"width": 1320, "height": 900})
            page_ar.wait_for_timeout(250)
            ar_activity_nav = page_ar.locator('.nav-item[data-nav="activity"]')
            ar_activity_nav.click()
            page_ar.wait_for_function("() => document.querySelector('.activity-view') !== null", timeout=10000)
            check(ar_activity_nav.get_attribute("aria-current") == "page", "Arabic Activity nav carries aria-current")
            body_ar_activity = page_ar.locator("#view").inner_text()
            for needle in ["النشاط والسجل", "صحة المتاجر والمحرك", "سجل الاستلامات", "سجل الأحداث", "صحة المتاجر", "الاستلامات"]:
                check(needle in body_ar_activity, f"Arabic Activity view contains: {needle}")
            check(page_ar.locator(".health-card").count() == 5, "Arabic Activity shows four store cards plus the engine card")
            check(page_ar.locator(".claim-row").count() == 0, "fresh lab has no ledger rows")
            check("ما في استلامات مسجلة بعد" in body_ar_activity and "ما في أحداث بعد" in body_ar_activity, "Arabic empty states are honest")
            page_ar.screenshot(path=str(SHOTS / "ar-activity-empty.png"), full_page=True)
            for width in (1100, 820, 430):
                page_ar.set_viewport_size({"width": width, "height": 900})
                page_ar.wait_for_timeout(300)
                sizes = page_ar.evaluate("({scroll: document.documentElement.scrollWidth, width: window.innerWidth})")
                check(sizes["scroll"] <= sizes["width"] + 1, f"no horizontal overflow at {width}px in the empty Arabic Activity view ({sizes})")

            # --- Arabic Activity view with the populated ledger (lab_d) -----------------
            page_ar2 = context_ar.new_page()
            page_ar2.on("pageerror", lambda exc: errors.append("ar2: " + str(exc)))
            page_ar2.on("console", lambda msg: console_errors.append("ar2: " + msg.text) if msg.type == "error" else None)
            page_ar2.goto(lab_d.url, wait_until="domcontentloaded")
            page_ar2.wait_for_function("() => document.querySelectorAll('.nav-item[data-nav]').length === 4", timeout=15000)
            check(page_ar2.evaluate("document.documentElement.lang") == "ar" and page_ar2.evaluate("document.documentElement.dir") == "rtl", "second Arabic context page defaults to Arabic RTL")
            page_ar2.locator('.nav-item[data-nav="activity"]').click()
            page_ar2.wait_for_function("() => document.querySelectorAll('.claim-row').length >= 4", timeout=10000)
            check(page_ar2.locator('.nav-item[data-nav="activity"]').get_attribute("aria-current") == "page", "Arabic Activity nav is current on the populated ledger")
            body_ar_ledger = page_ar2.locator("#view").inner_text()
            for needle in ["النشاط والسجل", "صحة المتاجر والمحرك", "سجل الاستلامات", "سجل الأحداث", "مؤكدة", "مستلمة — غير مؤكدة", "فشل الاستلام", "التحقق"]:
                check(needle in body_ar_ledger, f"Arabic Activity ledger contains: {needle}")
            check(page_ar2.locator(".claim-row").count() >= 4, "Arabic Activity lists the real ledger claims")
            check(page_ar2.locator(".event-item").count() > 0, "Arabic Activity renders the event log")
            check("Verified" not in page_ar2.locator(".claim-row").first.inner_text(), "Arabic ledger chips stay Arabic")
            page_ar2.screenshot(path=str(SHOTS / "ar-activity.png"), full_page=True)
            for width in (1100, 820, 430):
                page_ar2.set_viewport_size({"width": width, "height": 900})
                page_ar2.wait_for_timeout(300)
                sizes = page_ar2.evaluate("({scroll: document.documentElement.scrollWidth, width: window.innerWidth})")
                check(sizes["scroll"] <= sizes["width"] + 1, f"no horizontal overflow at {width}px in the Arabic Activity view ({sizes})")
            page_ar2.screenshot(path=str(SHOTS / "ar-activity.png"), full_page=True)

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
