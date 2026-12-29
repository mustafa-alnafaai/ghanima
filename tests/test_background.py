# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ghanima.background import BackgroundManager  # noqa: E402
from ghanima import browser as gh_browser  # noqa: E402
from ghanima.browser import clear_store_sessions  # noqa: E402


class FakeTray:
    def __init__(self, *, tooltip="", icon_path="", on_open=None, on_quit=None):
        self.tooltip = tooltip
        self.icon_path = icon_path
        self.on_open = on_open
        self.on_quit = on_quit
        self.available = True
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True
        self.available = False


class BackgroundManagerTests(unittest.TestCase):
    def make_manager(self, *, enabled=True, start=True):
        calls = {"host": 0, "open": 0, "visible": 0, "close_browser": 0, "clear": 0, "close_host": 0, "hide": 0, "quit": 0}
        tray_box = {}

        def tray_factory(**kwargs):
            tray = FakeTray(**kwargs)
            tray_box["tray"] = tray
            return tray

        def launch_host(url, profile):
            calls["host"] += 1
            return True

        def open_window(url, profile):
            calls["open"] += 1
            return True

        def launch_visible(url, profile):
            calls["visible"] += 1
            return True

        def close_browser(profile):
            calls["close_browser"] += 1
            return True

        def clear_sessions(profile):
            calls["clear"] += 1
            return ["Default/Network/Cookies"]

        def close_host():
            calls["close_host"] += 1
            return 1

        def hide_windows():
            calls["hide"] += 1
            return 1

        def on_quit():
            calls["quit"] += 1

        manager = BackgroundManager(
            url="http://127.0.0.1:1234/",
            profile_dir=PROJECT_ROOT / "tests" / ".tmp-bg-profile",
            icon_path=PROJECT_ROOT / "assets" / "icon.ico",
            enabled=enabled,
            on_quit=on_quit,
            tray_factory=tray_factory,
            launch_host=launch_host,
            open_window=open_window,
            launch_visible=launch_visible,
            close_browser=close_browser,
            clear_sessions=clear_sessions,
            close_host=close_host,
            hide_windows=hide_windows,
            host_start_delay=0.0,
            use_tray=start,
        )
        return manager, calls, tray_box

    def test_start_with_background_mode_starts_tray_and_host(self) -> None:
        manager, calls, tray_box = self.make_manager(enabled=True)
        self.assertTrue(manager.start())
        time.sleep(0.1)
        self.assertTrue(tray_box["tray"].started)
        self.assertEqual(calls["host"], 1)
        self.assertTrue(manager.keep_alive())
        manager.stop(close_browser=False)
        self.assertTrue(tray_box["tray"].stopped)
        self.assertEqual(calls["close_host"], 1)

    def test_disabled_mode_does_not_start_host_until_enabled(self) -> None:
        manager, calls, _tray = self.make_manager(enabled=False)
        self.assertTrue(manager.start())
        time.sleep(0.08)
        self.assertEqual(calls["host"], 0)
        self.assertFalse(manager.keep_alive())
        manager.set_enabled(True)
        self.assertEqual(calls["host"], 1)
        self.assertTrue(manager.keep_alive())
        manager.set_enabled(False)
        self.assertEqual(calls["close_host"], 1)
        self.assertFalse(manager.keep_alive())
        manager.stop(close_browser=False)

    def test_hide_reports_success_only_when_a_window_was_hidden(self) -> None:
        manager, calls, _tray = self.make_manager(enabled=True)
        manager.start()
        self.assertTrue(manager.hide_ui())
        self.assertEqual(calls["hide"], 1)
        manager._hide_windows = lambda: 0
        self.assertFalse(manager.hide_ui())
        manager.stop(close_browser=False)

    def test_tray_open_and_quit_callbacks(self) -> None:
        manager, calls, tray_box = self.make_manager(enabled=True)
        manager.start()
        tray_box["tray"].on_open()
        self.assertEqual(calls["open"], 1)
        tray_box["tray"].on_quit()
        self.assertEqual(calls["close_browser"], 1)
        self.assertEqual(calls["quit"], 1)
        self.assertTrue(manager._stopping)
        manager.stop(close_browser=False)

    def test_reset_sessions_closes_browser_clears_and_reopens(self) -> None:
        manager, calls, _tray = self.make_manager(enabled=True)
        manager.start()
        done = threading.Event()
        original_visible = manager._launch_visible

        def visible(url, profile):
            result = original_visible(url, profile)
            done.set()
            return result

        manager._launch_visible = visible
        self.assertTrue(manager.reset_sessions_async(delay=0.01))
        self.assertFalse(manager.reset_sessions_async(delay=0.01))  # already running
        self.assertTrue(done.wait(3))
        time.sleep(0.05)
        self.assertEqual(calls["close_browser"], 1)
        self.assertEqual(calls["clear"], 1)
        self.assertEqual(calls["visible"], 1)
        self.assertEqual(calls["host"], 2)  # initial host + host restored after reset
        manager.stop(close_browser=False)

    def test_background_disabled_without_tray(self) -> None:
        manager, calls, _tray = self.make_manager(enabled=True, start=False)
        self.assertFalse(manager.start())
        self.assertFalse(manager.enabled)
        self.assertFalse(manager.keep_alive())
        self.assertEqual(calls["host"], 0)
        manager.stop(close_browser=False)


class SessionFileTests(unittest.TestCase):
    def test_clear_store_sessions_removes_only_auth_data(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory(prefix=".tmp-sessions-", dir=PROJECT_ROOT / "tests") as tmp:
            profile = Path(tmp) / ".browser-profile"
            default = profile / "Default"
            (default / "Network").mkdir(parents=True)
            (default / "Local Storage" / "leveldb").mkdir(parents=True)
            (default / "IndexedDB").mkdir(parents=True)
            (default / "Local Extension Settings" / "ext").mkdir(parents=True)
            (default / "Network" / "Cookies").write_bytes(b"cookie")
            (default / "Network" / "Cookies-journal").write_bytes(b"journal")
            (default / "Login Data").write_bytes(b"login")
            (default / "Preferences").write_text("{}", encoding="utf-8")
            (default / "Local Storage" / "leveldb" / "0001.log").write_bytes(b"site")
            (default / "IndexedDB" / "site.db").write_bytes(b"db")
            (default / "Local Extension Settings" / "ext" / "0001.log").write_bytes(b"extension")
            removed = clear_store_sessions(profile)
            self.assertIn("Default/Network/Cookies", removed)
            self.assertIn("Default/Login Data", removed)
            self.assertFalse((default / "Network" / "Cookies").exists())
            self.assertFalse((default / "Login Data").exists())
            self.assertFalse((default / "Local Storage").exists())
            self.assertFalse((default / "IndexedDB").exists())
            self.assertTrue((default / "Preferences").exists())
            self.assertTrue((default / "Local Extension Settings" / "ext" / "0001.log").exists())


class BrowserLaunchTests(unittest.TestCase):
    def test_launch_app_window_uses_browser_and_minimized_flag(self) -> None:
        with tempfile.TemporaryDirectory(prefix=".tmp-browser-", dir=PROJECT_ROOT / "tests") as tmp:
            calls = []

            class FakeProcess:
                pid = 1234

            def fake_popen(args, **kwargs):
                calls.append((args, kwargs))
                return FakeProcess()

            with mock.patch.object(gh_browser, "find_app_browser", return_value=Path("C:/fake/msedge.exe")), \
                    mock.patch.object(gh_browser, "find_bundled_extension", return_value=None), \
                    mock.patch.object(gh_browser.subprocess, "Popen", side_effect=fake_popen):
                launched = gh_browser.launch_app_window(
                    "http://127.0.0.1:9999/engine-host.html", Path(tmp) / "profile", minimized=True
                )
            self.assertTrue(launched)
            self.assertEqual(len(calls), 1)
            args, kwargs = calls[0]
            self.assertIn("--app=http://127.0.0.1:9999/engine-host.html", args)
            self.assertIn("--start-minimized", args)
            self.assertTrue(any(str(part).startswith("--user-data-dir=") for part in args))
            self.assertTrue(kwargs.get("close_fds"))

    def test_window_title_helpers_are_safe_on_windows(self) -> None:
        self.assertIsInstance(gh_browser.titled_windows({"definitely-not-a-real-window-title"}), list)


if __name__ == "__main__":
    unittest.main()
