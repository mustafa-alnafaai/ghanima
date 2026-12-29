"""UI checks for the roadmap features (capability, onboarding, settings, notifications).

Run from the repository root:
    python tests/ui/roadmap_ui_test.py

Uses only the local test server, deterministic sample offers and a mocked
extension bridge; no external network is used. Playwright + Microsoft Edge are
required, like the main bilingual UI test.
"""
from __future__ import annotations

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

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parents[1]
sys.path.insert(0, str(ROOT))
_EXTRA_DEPS = os.environ.get("GHANIMA_PLAYWRIGHT_PATH")
if _EXTRA_DEPS:
    sys.path.insert(0, _EXTRA_DEPS)

from playwright.sync_api import sync_playwright  # noqa: E402

from ghanima import __version__  # noqa: E402
from ghanima.controller import Controller  # noqa: E402
from ghanima.server import AppServer, RequestHandler  # noqa: E402
from ghanima.store import Store  # noqa: E402

SHOTS = Path(os.environ.get("GHANIMA_UI_SHOTS") or (Path(tempfile.gettempdir()) / "ghanima-roadmap-ui"))
RELEASE_TAG = "v99.0.0"

MOCK = r"""
(() => {
  const expected = () => {
    const m = document.querySelector('meta[name="gh-bridge-token"]');
    return m ? m.content : "";
  };
  const iso = () => new Date().toISOString();
  const games = {
    epic: [{title: "Zeta Epic Game", link: "https://store.epicgames.com/en-US/p/zeta-epic-game", claimed: false}],
    steam: [{title: "Alpha Supported", link: "https://store.steampowered.com/app/100/Alpha_Supported/", claimed: false}],
    gog: [],
    indiegala: [],
  };
  const history = [];
  const clean = () => ({check: {problem: null}, claim: {problem: null}});
  const st = {
    isClaiming: false,
    claimProgress: null,
    active: false,
    version: "4.4.2",
    login: {epic: true, steam: true, gog: true, indiegala: true},
    stores: {epic: true, steam: true, gog: true, indiegala: true},
    games: games,
    lists: {epic: true, steam: true, gog: true, indiegala: true},
    health: {epic: clean(), steam: clean(), gog: clean(), indiegala: clean()},
    lastCheckAt: iso(),
  };
  window.__ghMock = {calls: [], badToken: 0};
  window.__ghMock.state = st;
  function markClaimed(platform, title) {
    const names = {gog: "GOG", indiegala: "IndieGala", epic: "Epic Games", steam: "Steam"};
    for (const g of games[platform] || []) {
      if (title !== undefined && g.title !== title) continue;
      if (g.claimed) continue;
      g.claimed = true;
      history.push({platform: names[platform], title: g.title, link: g.link, claimedAt: iso()});
    }
  }
  window.__ghMock.markClaimed = markClaimed;
  window.__ghMock.history = history;
  window.chrome = window.chrome || {};
  window.chrome.runtime = {
    lastError: null,
    sendMessage(extensionId, message, callback) {
      window.__ghMock.calls.push({action: message && message.action, token: message && message.token});
      const reply = (obj) => setTimeout(() => callback(obj), 20);
      if (!message || !expected() || message.token !== expected()) {
        window.__ghMock.badToken += 1;
        reply({ok: false, error: "unauthorized"});
        return;
      }
      const status = () => ({ok: true, ...st, claimHistory: history.slice(), counter: history.length, lastCheckAt: iso()});
      switch (message.action) {
        case "configure": reply({ok: true, stores: st.stores}); break;
        case "ping": reply({ok: true, version: st.version}); break;
        case "status": reply(status()); break;
        case "claimNow":
          if (st.isClaiming) { reply({ok: true, started: false, busy: true}); break; }
          st.isClaiming = true;
          reply({ok: true, started: true, busy: false});
          setTimeout(() => {
            markClaimed("epic"); markClaimed("steam");
            st.isClaiming = false;
          }, 350);
          break;
        case "claimOffer": {
          if (st.isClaiming) { reply({ok: true, started: false, busy: true}); break; }
          const platform = message.platform;
          const game = (games[platform] || []).find(
            (g) => g.link.replace(/\/$/, "") === String(message.link || "").replace(/\/$/, "")
          );
          if (!game) { reply({ok: false, error: "not-listed"}); break; }
          st.isClaiming = true;
          reply({ok: true, started: true, busy: false});
          setTimeout(() => {
            markClaimed(platform, game.title);
            st.isClaiming = false;
          }, 220);
          break;
        }
        case "openStore": reply({ok: true, opened: true}); break;
        case "openLogin": reply({ok: true, opened: true}); break;
        default: reply({ok: false, error: "unknown-action"});
      }
    },
  };
})();
"""

NOTIFICATION_AND_CLIPBOARD_MOCK = r"""
(() => {
  window.__notifications = [];
  window.__copiedText = null;
  class FakeNotification {
    static permission = "granted";
    static requestPermission() { return Promise.resolve("granted"); }
    constructor(title, options) {
      this.title = title;
      this.body = (options && options.body) || "";
      this.tag = (options && options.tag) || "";
      this.onclick = null;
      this.closed = false;
      window.__notifications.push(this);
    }
    close() { this.closed = true; }
  }
  window.Notification = FakeNotification;
  try {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {
        writeText(text) { window.__copiedText = text; return Promise.resolve(); },
      },
    });
  } catch (err) {}
})();
"""


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message, flush=True)


def iso_z(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def seed_scan(now):
    ends = iso_z(now + timedelta(days=3))
    fetched = iso_z(now)

    def offer(key, source, title, url, offer_type, discount, price):
        return {
            "id": f"{source}:{key}",
            "source": source,
            "source_name": "Steam" if source == "steam" else "Epic Games Store",
            "source_id": key,
            "title": title,
            "description": "A deterministic test offer.",
            "url": url,
            "image": "",
            "offer_type": offer_type,
            "type_label": "DLC" if offer_type == "dlc" else "Game",
            "developer": "Test Studio",
            "old_price": price,
            "currency": "USD",
            "discount_percent": discount,
            "starts_at": None,
            "ends_at": ends,
            "fetched_at": fetched,
        }

    return {
        "fetched_at": fetched,
        "sources": {"epic": {"ok": True, "count": 1}, "steam": {"ok": True, "count": 2}},
        "offers": [
            offer("zeta", "epic", "Zeta Epic Game", "https://store.epicgames.com/en-US/p/zeta-epic-game", "game", 100, 39.99),
            offer("100", "steam", "Alpha Supported", "https://store.steampowered.com/app/100/Alpha_Supported/", "game", 100, 19.99),
            offer("200", "steam", "Beta DLC", "https://store.steampowered.com/app/200/Beta_DLC/", "dlc", 100, 9.99),
        ],
        "upcoming": [],
    }


class FakeBackground:
    def __init__(self):
        self.enabled = True
        self.hidden = 0
        self.resets = 0
        self.settings = []

    def keep_alive(self):
        return True

    def hide_ui(self):
        self.hidden += 1
        return True

    def reset_sessions_async(self):
        self.resets += 1
        return True

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.settings.append(bool(enabled))


class Lab:
    def __init__(self, name):
        self.data = Path(tempfile.mkdtemp(prefix="ghanima-roadmap-" + name + "-"))
        self.store = Store(self.data)
        self.scan = seed_scan(datetime.now(timezone.utc))
        self.store.apply_scan(self.scan)
        self.store.update_settings({"background_mode": True, "notify_claims": True})
        self.controller = Controller(
            self.store,
            block_external=True,
            fetcher=lambda: self.scan,
            release_fetcher=lambda: {
                "tag": RELEASE_TAG,
                "name": "Ghanima 99.0.0",
                "url": "https://github.com/mustafa-alnafaai/ghanima/releases/tag/" + RELEASE_TAG,
                "published_at": "2027-01-01T00:00:00Z",
            },
        )
        self.server = AppServer(
            ("127.0.0.1", 0),
            RequestHandler,
            controller=self.controller,
            static_dir=ROOT / "web",
            favicon_path=ROOT / "assets" / "icon.ico",
            token=secrets.token_urlsafe(24),
            version=__version__,
            bridge_token=secrets.token_urlsafe(24),
            idle_timeout=3600,
            first_client_timeout=3600,
        )
        self.background = FakeBackground()
        self.server.background = self.background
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


def wait_boot(page):
    page.wait_for_function("() => document.querySelector('.nav-item[data-nav]') !== null", timeout=15000)
    page.wait_for_function("() => document.querySelector('.offer-card') !== null", timeout=20000)
    page.wait_for_function("() => window.__ghMock && window.__ghMock.calls.length > 0", timeout=10000)


def run():
    labs = []
    errors = []
    console_errors = []
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        lab = Lab("roadmap")
        labs.append(lab)
        browser = p.chromium.launch(channel=os.environ.get("GHANIMA_EDGE_CHANNEL", "msedge"), headless=True)
        context = browser.new_context(locale="en-US", viewport={"width": 1320, "height": 950})
        context.add_init_script(MOCK)
        context.add_init_script(NOTIFICATION_AND_CLIPBOARD_MOCK)
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        try:
            page.goto(lab.url, wait_until="domcontentloaded")
            wait_boot(page)

            # --- capability: unsupported DLC has no Claim button -----------------------------
            page.wait_for_function(
                """() => {
                    const card = document.querySelector('.offer-card[data-offer-id="steam:200"]');
                    return card && !card.querySelector('[data-action="claim-offer"]') && !!card.querySelector('.capability-note');
                }""",
                timeout=15000,
            )
            dlc = page.locator('.offer-card[data-offer-id="steam:200"]')
            check(dlc.locator(".capability-note").inner_text().strip() == "Manual claim only", "unsupported DLC shows the manual-only note")
            check(dlc.locator('[data-action="claim-offer"]').count() == 0, "unsupported DLC has no automatic Claim button")
            page.wait_for_function(
                "() => document.querySelector('.offer-card[data-offer-id=\"steam:100\"] [data-action=\"claim-offer\"]') !== null",
                timeout=15000,
            )
            check(
                page.locator('.offer-card[data-offer-id="steam:100"] [data-action="claim-offer"]').count() == 1,
                "supported Steam game keeps its Claim button",
            )
            check(
                page.locator('.offer-card[data-offer-id="steam:200"] [data-action="open"]').count() == 1,
                "unsupported offer still has Open page",
            )
            page.screenshot(path=str(SHOTS / "capability.png"), full_page=True)

            # --- onboarding -----------------------------------------------------------------
            onboarding = page.locator(".onboarding-card")
            check(onboarding.count() == 1, "first-run onboarding guide is visible")
            guide = onboarding.inner_text()
            for needle in ("Three steps and you are ready.", "Sign in to your stores", "Scan for free offers", "Claim your first game", "Background mode is on"):
                check(needle in guide, f"onboarding contains: {needle}")
            done_steps = onboarding.locator(".onboarding-step.is-done").count()
            check(done_steps >= 1, "signed-in state marks the first onboarding step done")
            onboarding.locator('[data-action="dismiss-onboarding"]').click()
            page.wait_for_function("() => document.querySelector('.onboarding-card') === null", timeout=10000)
            check(lab.store.get_settings()["onboarding_dismissed"] is True, "dismissing onboarding is persisted on the server")

            # --- sorting ---------------------------------------------------------------------
            titles_before = page.locator(".offer-title").all_inner_texts()
            check(len(titles_before) == 3, "three active offers are rendered")
            page.select_option("#offerSortSelect", "title")
            page.wait_for_function(
                "() => Array.from(document.querySelectorAll('.offer-title')).map(e => e.innerText).join('|') === ['Alpha Supported','Beta DLC','Zeta Epic Game'].join('|')",
                timeout=8000,
            )
            check(True, "offer sort by name reorders the list")
            check("Sorted by name" in page.locator(".section-heading").first.inner_text(), "sort note reflects the selected order")
            page.select_option("#offerSortSelect", "ending")
            page.wait_for_timeout(200)

            # --- skip link + keyboard focus ---------------------------------------------------
            page.reload(wait_until="domcontentloaded")
            wait_boot(page)
            page.evaluate("() => window.scrollTo(0, 0)")
            page.keyboard.press("Tab")
            focused = page.evaluate("() => ({tag: document.activeElement && document.activeElement.tagName, cls: document.activeElement && document.activeElement.className})")
            check(focused["tag"] == "A" and "skip-link" in focused["cls"], "first Tab reaches the skip link")
            page.keyboard.press("Enter")
            page.wait_for_timeout(150)
            check(page.evaluate("() => document.activeElement && document.activeElement.id") == "view", "skip link moves focus to the main view")
            unnamed = page.evaluate(
                """() => {
                    const name = (el) => (el.getAttribute('aria-label') || el.getAttribute('title') || el.innerText || '').trim();
                    return Array.from(document.querySelectorAll('button, a[href]')).filter((el) => !name(el)).map((el) => el.outerHTML.slice(0, 120));
                }"""
            )
            check(unnamed == [], f"every button/link has an accessible name (missing: {unnamed})")

            # --- update check + diagnostics in Settings --------------------------------------
            page.locator('.nav-item[data-nav="settings"]').click()
            page.wait_for_function("() => document.querySelector('.settings-grid') !== null", timeout=10000)
            body = page.locator("#view").inner_text()
            for needle in ("Background mode and notifications", "Keep running in the system tray", "Claim notifications", "Updates and diagnostics", "Check for updates", "Copy diagnostics", "Download diagnostics", "Sign out of stores"):
                check(needle in body, f"settings contains: {needle}")
            check(page.locator("#backgroundModeToggle").is_checked(), "background mode toggle reflects the enabled default")
            check(page.locator("#notifyClaimsToggle").is_checked(), "notification toggle reflects the enabled setting")
            check(page.locator('[data-action="hide-to-tray"]').count() == 1, "hide-to-tray action is available when background mode is on")

            page.locator('[data-action="hide-to-tray"]').click()
            page.wait_for_timeout(300)
            check(lab.background.hidden == 1, "Hide to system tray calls the background manager")

            page.locator('[data-action="check-updates"]').click()
            page.wait_for_function("() => document.querySelector('.update-status') && document.querySelector('.update-status').innerText.includes('v99.0.0')", timeout=10000)
            update_text = page.locator(".update-status").inner_text()
            check("A newer version is available" in update_text and "Open release page" in update_text, "update check shows a newer version and a release link")
            check(page.locator('[data-action="check-updates"]').count() == 1, "update check does not install anything automatically")

            page.locator('[data-action="diagnostics-copy"]').click()
            page.wait_for_function("() => typeof window.__copiedText === 'string' && window.__copiedText.length > 20", timeout=10000)
            diagnostics = json.loads(page.evaluate("() => window.__copiedText"))
            check(diagnostics.get("report_version") == 1, "diagnostics report carries a version")
            blob = json.dumps(diagnostics, ensure_ascii=False)
            for secret in ("Alpha Supported", "Beta DLC", "Zeta Epic Game", "store.steampowered.com", "store.epicgames.com", str(lab.data)):
                check(secret not in blob, f"diagnostics omits sensitive/local content: {secret}")

            with page.expect_download() as download_info:
                page.locator('[data-action="diagnostics-download"]').click()
            download = download_info.value
            check(download.suggested_filename == f"ghanima-diagnostics-{__version__}.json", "diagnostics download has a versioned filename")

            # --- store sign-out (fake manager) ----------------------------------------------
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator('[data-action="sessions-clear"]').click()
            page.wait_for_timeout(400)
            check(lab.background.resets == 1, "sign out of stores calls the session reset manager")

            # --- background toggle -----------------------------------------------------------
            page.locator("#backgroundModeToggle").uncheck(force=True)
            page.wait_for_function("() => !document.querySelector('[data-action=\"hide-to-tray\"]')", timeout=8000)
            check(lab.store.get_settings()["background_mode"] is False, "turning background mode off is persisted")
            check(lab.background.settings and lab.background.settings[-1] is False, "background manager is told to stop keeping a host")
            page.locator("#backgroundModeToggle").check(force=True)
            page.wait_for_function("() => document.querySelector('[data-action=\"hide-to-tray\"]') !== null", timeout=8000)
            check(lab.store.get_settings()["background_mode"] is True, "background mode can be turned on again")

            # --- show onboarding again --------------------------------------------------------
            page.locator('[data-action="show-onboarding"]').click()
            page.wait_for_selector(".onboarding-card", timeout=10000)
            check(page.locator('.nav-item[data-nav="offers"]').get_attribute("aria-current") == "page", "showing onboarding returns to the offers view")

            # --- claim notification -----------------------------------------------------------
            supported = page.locator('.offer-card[data-offer-id="steam:100"]')
            supported.locator('[data-action="claim-offer"]').click()
            page.wait_for_function("() => Array.isArray(window.__notifications) && window.__notifications.length > 0", timeout=20000)
            notifications = page.evaluate("() => window.__notifications.map(n => ({title: n.title, body: n.body, tag: n.tag}))")
            check(any("Alpha Supported" in n["title"] for n in notifications), f"claim completion raises a notification: {notifications}")
            check(all("Alpha Supported" in n["title"] or "Alpha Supported" in n["body"] or "attention" in n["title"].lower() for n in notifications[:1]), "notification names the claimed game")
            page.evaluate("() => { const n = window.__notifications[0]; if (n && n.onclick) n.onclick(); }")
            page.wait_for_function("() => document.querySelector('.activity-view') !== null", timeout=10000)
            check(page.locator('.nav-item[data-nav="activity"]').get_attribute("aria-current") == "page", "clicking a notification opens Activity")

            page.screenshot(path=str(SHOTS / "after.png"), full_page=True)
            check(errors == [], f"no uncaught page errors: {errors}")
            check(console_errors == [], f"no console errors: {console_errors}")
            print("ROADMAP_UI_OK", flush=True)
        finally:
            context.close()
            browser.close()
            for item in labs:
                item.close()


def main():
    try:
        run()
        return 0
    except Exception:
        traceback.print_exc()
        print("ROADMAP_UI_FAILED", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
