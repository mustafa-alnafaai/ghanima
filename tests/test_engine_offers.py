"""Tests for merging offers listed by the bundled browser engine."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ghanima.store import Store


class EngineOfferSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_sync_adds_valid_gog_and_indiegala_games(self) -> None:
        result = self.store.sync_engine_offers(
            "gog",
            [
                {
                    "title": "Test Giveaway",
                    "link": "https://www.gog.com/en/game/test_giveaway",
                    "img": "https://images.gog.com/test.jpg",
                    "description": "Free for a limited time",
                    "endDate": "2027-01-05T12:00:00Z",
                    "claimed": True,
                }
            ],
        )
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["new_count"], 1)
        snapshot = self.store.snapshot()
        offer = next(o for o in snapshot["offers"] if o["source"] == "gog")
        self.assertEqual(offer["title"], "Test Giveaway")
        self.assertTrue(offer["claimed"])
        self.assertTrue(offer["active"])
        self.assertEqual(offer["offer_type"], "game")
        self.assertEqual(snapshot["source_status"]["gog"]["count"], 1)
        self.assertTrue(snapshot["source_status"]["gog"]["ok"])

    def test_rejects_unknown_hosts_and_platforms(self) -> None:
        result = self.store.sync_engine_offers(
            "indiegala",
            [
                {"title": "Bad host", "link": "https://evil.example/game"},
                {"title": "Plain http", "link": "http://freebies.indiegala.com/game"},
                {"title": "", "link": "https://freebies.indiegala.com/game"},
                {"title": "Good", "link": "https://freebies.indiegala.com/good/"},
            ],
        )
        self.assertEqual(result["count"], 1)
        with self.assertRaises(ValueError):
            self.store.sync_engine_offers("epic", [])

    def test_normal_scan_does_not_deactivate_engine_offers(self) -> None:
        self.store.sync_engine_offers(
            "gog", [{"title": "Test Giveaway", "link": "https://www.gog.com/en/game/test_giveaway"}]
        )
        self.store.apply_scan(
            {
                "fetched_at": "2026-12-28T20:00:00Z",
                "sources": {"epic": {"ok": True, "count": 0}, "steam": {"ok": True, "count": 0}},
                "offers": [],
                "upcoming": [],
            }
        )
        gog = next(o for o in self.store.snapshot()["offers"] if o["source"] == "gog")
        self.assertTrue(gog["active"])

    def test_empty_engine_list_ends_previous_offers_but_keeps_history(self) -> None:
        self.store.sync_engine_offers(
            "indiegala", [{"title": "Old Freebie", "link": "https://freebies.indiegala.com/old/"}]
        )
        self.store.sync_engine_offers("indiegala", [])
        offers = [o for o in self.store.snapshot()["offers"] if o["source"] == "indiegala"]
        self.assertEqual(len(offers), 1)
        self.assertFalse(offers[0]["active"])
        self.assertEqual(offers[0]["status"], "ended")

    def test_claim_mark_from_engine_and_later_refresh(self) -> None:
        url = "https://freebies.indiegala.com/freebie/"
        self.store.sync_engine_offers("indiegala", [{"title": "Freebie", "link": url}])
        self.store.sync_engine_offers("indiegala", [{"title": "Freebie", "link": url, "claimed": True}])
        offers = [o for o in self.store.snapshot()["offers"] if o["source"] == "indiegala"]
        self.assertEqual(len(offers), 1)
        self.assertTrue(offers[0]["claimed"])
        self.assertEqual(offers[0]["status"], "claimed")


if __name__ == "__main__":
    unittest.main()
