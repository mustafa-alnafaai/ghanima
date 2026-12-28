# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ghanima.controller import Controller  # noqa: E402
from ghanima.store import Store  # noqa: E402
from tests.test_store import make_offer, make_scan  # noqa: E402


class ControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-controller-", dir=PROJECT_ROOT / "tests")
        self.store = Store(self._tmp.name)
        self.opened: list[str] = []
        self.scans: list[dict] = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def fetcher(self) -> dict:
        return self.scans.pop(0)

    def test_auto_open_only_new_offers_and_cap(self) -> None:
        self.store.update_settings({"auto_open_new": True})
        self.scans = [
            make_scan([make_offer("1", "epic"), make_offer("2", "epic")]),
            make_scan([make_offer("1", "epic"), make_offer("2", "epic"), make_offer("3", "epic")]),
            make_scan([make_offer("1", "epic"), make_offer("2", "epic"), make_offer("3", "epic")]),
        ]
        controller = Controller(self.store, fetcher=self.fetcher, opener=self._record)
        first = controller.refresh()
        self.assertEqual(first["new_count"], 2)
        self.assertEqual(len(first["auto_opened"]), 2)
        self.assertEqual(len(self.opened), 2)
        second = controller.refresh()
        self.assertEqual(second["new_count"], 1)
        self.assertEqual(len(second["auto_opened"]), 1)
        self.assertEqual(len(self.opened), 3)
        third = controller.refresh()
        self.assertEqual(third["new_count"], 0)
        self.assertEqual(third["auto_opened"], [])
        self.assertEqual(len(self.opened), 3)
        state = controller.state()
        self.assertTrue(all(item["opened_at"] for item in state["offers"]))

    def _record(self, url: str) -> bool:
        self.opened.append(url)
        return True

    def test_auto_open_disabled_by_default(self) -> None:
        self.scans = [make_scan([make_offer("1", "epic")])]
        controller = Controller(self.store, fetcher=self.fetcher, opener=self._record)
        result = controller.refresh()
        self.assertEqual(result["new_count"], 1)
        self.assertEqual(result["auto_opened"], [])
        self.assertEqual(self.opened, [])

    def test_rejects_non_store_urls(self) -> None:
        bad = make_offer("1", "steam")
        bad["url"] = "https://evil.example/steal"
        self.scans = [make_scan([bad])]
        controller = Controller(self.store, fetcher=self.fetcher, opener=self._record)
        controller.refresh()
        with self.assertRaises(ValueError):
            controller.open_offer("steam:1")
        self.assertEqual(self.opened, [])
        self.assertIsNone(controller.state()["offers"][0]["opened_at"])

    def test_failed_open_does_not_mark_opened(self) -> None:
        self.scans = [make_scan([make_offer("1", "epic")])]
        controller = Controller(
            self.store, fetcher=self.fetcher, opener=lambda url: False
        )
        controller.refresh()
        with self.assertRaises(ValueError):
            controller.open_offer("epic:1")
        self.assertIsNone(controller.state()["offers"][0]["opened_at"])

    def test_open_available_skips_claimed(self) -> None:
        self.scans = [make_scan([make_offer("1", "epic"), make_offer("2", "epic")])]
        controller = Controller(self.store, fetcher=self.fetcher, opener=self._record)
        controller.refresh()
        self.store.set_claimed("epic:1", True)
        result = controller.open_available()
        self.assertEqual(result["opened_count"], 1)
        self.assertEqual(result["opened_ids"], ["epic:2"])
        self.assertEqual(len(self.opened), 1)
        self.assertIn("store.epicgames.com", self.opened[0])
        state = controller.state()
        by_id = {item["id"]: item for item in state["offers"]}
        self.assertIsNone(by_id["epic:1"]["opened_at"])
        self.assertIsNotNone(by_id["epic:2"]["opened_at"])

    def test_update_settings_returns_state(self) -> None:
        controller = Controller(self.store, fetcher=lambda: make_scan([]))
        result = controller.update_settings({"auto_refresh_minutes": 60})
        self.assertEqual(result["settings"]["auto_refresh_minutes"], 60)
        self.assertEqual(result["state"]["settings"]["auto_refresh_minutes"], 60)


if __name__ == "__main__":
    unittest.main()
