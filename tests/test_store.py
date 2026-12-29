# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ghanima.store import Store  # noqa: E402


def make_offer(
    key: str,
    source: str = "steam",
    *,
    title: str | None = None,
    ends_at: str | None = None,
    old_price: float | None = 9.99,
) -> dict:
    return {
        "id": f"{source}:{key}",
        "source": source,
        "source_name": "Steam" if source == "steam" else "Epic Games",
        "source_id": key,
        "title": title or f"Game {key}",
        "description": "A free game.",
        "url": (
            f"https://store.steampowered.com/app/{key}/"
            if source == "steam"
            else f"https://store.epicgames.com/ar/p/{key}"
        ),
        "image": "https://cdn.example/image.jpg",
        "offer_type": "game",
        "type_label": "لعبة",
        "developer": None,
        "old_price": old_price,
        "currency": "USD",
        "discount_percent": 100,
        "starts_at": None,
        "ends_at": ends_at,
        "upcoming": False,
    }


def make_scan(
    offers: list[dict],
    *,
    errors: dict[str, str] | None = None,
    upcoming: list[dict] | None = None,
    fetched_at: str = "2026-12-05T12:00:00Z",
) -> dict:
    errors = errors or {}
    counts: dict[str, int] = {"epic": 0, "steam": 0}
    for offer in offers:
        counts[offer["source"]] = counts.get(offer["source"], 0) + 1
    sources = {}
    for source in ("epic", "steam"):
        failed = source in errors
        sources[source] = {
            "ok": not failed,
            "count": 0 if failed else counts.get(source, 0),
            "error": errors.get(source) if failed else None,
            "elapsed_ms": 25,
        }
    return {
        "offers": offers,
        "upcoming": upcoming or [],
        "sources": sources,
        "fetched_at": fetched_at,
    }


def upcoming_item(key: str, source: str = "epic", start: str = "2026-12-10T16:00:00Z") -> dict:
    return {
        "id": f"{source}:{key}",
        "source": source,
        "title": f"Upcoming {key}",
        "starts_at": start,
        "ends_at": "2026-12-17T16:00:00Z",
        "upcoming": True,
        "url": None,
    }


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-store-", dir=PROJECT_ROOT / "tests")
        self.data_dir = Path(self._tmp.name)
        self.store = Store(self.data_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_scan_adds_offers_and_is_idempotent(self) -> None:
        first = make_scan([make_offer("a", "epic"), make_offer("1")])
        merge = self.store.apply_scan(first)
        self.assertEqual(merge["new_count"], 2)
        self.assertTrue(merge["any_ok"])
        state = self.store.snapshot()
        self.assertEqual(len(state["offers"]), 2)
        self.assertEqual(state["last_scan"], first["fetched_at"])
        self.assertTrue(all(item["status"] == "available" for item in state["offers"]))

        self.store.set_claimed("steam:1", True, now=datetime(2026, 12, 5, 13, tzinfo=timezone.utc))
        second_offers = [make_offer("a", "epic", title="Renamed Offer"), make_offer("1")]
        merge2 = self.store.apply_scan(
            make_scan(second_offers, fetched_at="2026-12-05T14:00:00Z")
        )
        self.assertEqual(merge2["new_count"], 0)
        state2 = self.store.snapshot()
        self.assertEqual(len(state2["offers"]), 2)
        by_id = {item["id"]: item for item in state2["offers"]}
        self.assertEqual(by_id["epic:a"]["title"], "Renamed Offer")
        self.assertTrue(by_id["steam:1"]["claimed"])
        self.assertEqual(by_id["steam:1"]["status"], "claimed")
        self.assertEqual(by_id["steam:1"]["first_seen"], first["fetched_at"])
        self.assertEqual(by_id["epic:a"]["last_seen"], "2026-12-05T14:00:00Z")

    def test_expired_offer_remains_in_library(self) -> None:
        offer = make_offer("e", "epic", ends_at="2026-12-05T16:00:00Z")
        self.store.apply_scan(make_scan([offer]))
        before = datetime(2026, 12, 5, 15, tzinfo=timezone.utc)
        after = datetime(2026, 12, 5, 17, tzinfo=timezone.utc)
        self.assertEqual(self.store.snapshot(now=before)["offers"][0]["status"], "available")
        expired = self.store.snapshot(now=after)["offers"][0]
        self.assertEqual(expired["status"], "ended")
        self.assertFalse(expired["effective_active"])

        merge = self.store.apply_scan(
            make_scan([], fetched_at="2026-12-05T17:05:00Z")
        )
        self.assertEqual(merge["new_count"], 0)
        final = self.store.snapshot(now=after)["offers"][0]
        self.assertFalse(final["active"])
        self.assertEqual(final["ended_at"], "2026-12-05T17:05:00Z")
        self.assertEqual(final["status"], "ended")
        self.assertEqual(len(self.store.snapshot(now=after)["offers"]), 1)

    def test_failed_source_keeps_offers_and_upcoming(self) -> None:
        first = make_scan(
            [make_offer("e", "epic"), make_offer("1")],
            upcoming=[upcoming_item("u1"), upcoming_item("u2", "steam")],
        )
        self.store.apply_scan(first)
        second = make_scan(
            [make_offer("e", "epic"), make_offer("2")],
            errors={"steam": "تعذر الاتصال بالمتجر"},
            upcoming=[upcoming_item("u1-new")],
            fetched_at="2026-12-05T13:00:00Z",
        )
        self.store.apply_scan(second)
        state = self.store.snapshot(now=datetime(2026, 12, 5, 13, 1, tzinfo=timezone.utc))
        by_id = {item["id"]: item for item in state["offers"]}
        self.assertTrue(by_id["steam:1"]["active"])
        self.assertEqual(by_id["steam:1"]["status"], "available")
        self.assertTrue(by_id["epic:e"]["active"])
        self.assertTrue(by_id["steam:2"]["active"])
        self.assertEqual(state["source_status"]["steam"]["ok"], False)
        self.assertEqual(state["source_status"]["steam"]["last_success"], first["fetched_at"])
        upcoming_ids = {item["id"] for item in state["upcoming"]}
        self.assertIn("epic:u1-new", upcoming_ids)
        self.assertIn("steam:u2", upcoming_ids)
        self.assertNotIn("epic:u1", upcoming_ids)

    def test_successful_empty_source_deactivates_its_old_offers(self) -> None:
        self.store.apply_scan(make_scan([make_offer("e", "epic"), make_offer("1")]))
        self.store.apply_scan(
            make_scan([], errors={"steam": "تعذر الاتصال"}, fetched_at="2026-12-05T13:00:00Z")
        )
        state = self.store.snapshot(now=datetime(2026, 12, 5, 13, 1, tzinfo=timezone.utc))
        by_id = {item["id"]: item for item in state["offers"]}
        self.assertFalse(by_id["epic:e"]["active"])
        self.assertEqual(by_id["epic:e"]["status"], "ended")
        self.assertTrue(by_id["steam:1"]["active"])

    def test_claim_opened_and_settings_persist_after_reload(self) -> None:
        self.store.apply_scan(make_scan([make_offer("1")]))
        now = datetime(2026, 12, 5, 13, tzinfo=timezone.utc)
        self.store.set_claimed("steam:1", True, now=now)
        self.store.mark_opened("steam:1", now=now)
        settings = self.store.update_settings(
            {"auto_refresh_minutes": 15, "auto_open_new": True}
        )
        self.assertEqual(
            settings,
            {
                "auto_refresh_minutes": 15,
                "auto_open_new": True,
                "background_mode": True,
                "notify_claims": False,
                "onboarding_dismissed": False,
            },
        )
        reloaded = Store(self.data_dir)
        state = reloaded.snapshot(now=now)
        offer = state["offers"][0]
        self.assertTrue(offer["claimed"])
        self.assertIsNotNone(offer["claimed_at"])
        self.assertIsNotNone(offer["opened_at"])
        self.assertEqual(state["settings"]["auto_refresh_minutes"], 15)
        self.assertTrue(state["settings"]["auto_open_new"])
        with self.assertRaises(KeyError):
            reloaded.set_claimed("steam:missing", True)

    def test_settings_validation(self) -> None:
        self.assertEqual(self.store.update_settings({"auto_refresh_minutes": 0})["auto_refresh_minutes"], 0)
        with self.assertRaises(ValueError):
            self.store.update_settings({"auto_refresh_minutes": 7})
        with self.assertRaises(ValueError):
            self.store.update_settings({"auto_refresh_minutes": "soon"})
        with self.assertRaises(ValueError):
            self.store.update_settings({"auto_open_new": "yes"})
        self.assertEqual(self.store.get_settings()["auto_refresh_minutes"], 0)

    def test_corrupt_library_is_backed_up(self) -> None:
        self.store.path.write_text("{not valid json", encoding="utf-8")
        fresh = Store(self.data_dir)
        self.assertEqual(fresh.snapshot()["offers"], [])
        self.assertEqual(fresh.snapshot()["settings"]["auto_refresh_minutes"], 30)
        backups = list(self.data_dir.glob("library.corrupt-*.json"))
        self.assertEqual(len(backups), 1)


if __name__ == "__main__":
    unittest.main()
