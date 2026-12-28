# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
"""Phase 1 reliability: claim ledger, retries, health metrics and APIs."""
from __future__ import annotations

import email.message
import email.utils
import http.client
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ghanima import sources  # noqa: E402
from ghanima import adapters  # noqa: E402
from ghanima import browser as browser_module  # noqa: E402
from ghanima.claims import normalize_platform, page_identity  # noqa: E402
from ghanima.controller import Controller  # noqa: E402
from ghanima.server import AppServer, RequestHandler  # noqa: E402
from ghanima.store import Store  # noqa: E402
from tests.test_store import make_offer, make_scan  # noqa: E402

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
TOKEN = "test-token-phase1"


class ClaimLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-phase1-", dir=PROJECT_ROOT / "tests")
        self.data_dir = Path(self._tmp.name)
        self.store = Store(self.data_dir)
        self.store.apply_scan(
            make_scan([make_offer("100", "steam"), make_offer("200", "epic")]), now=NOW
        )
        self.steam_id = "steam:100"
        self.epic_id = "epic:200"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def attempt(self, offer_id: str = "steam:100", attempt_id: str = "a1", at: datetime = NOW):
        return self.store.claim_attempt(offer_id, attempt_id, now=at)

    def result(self, offer_id: str = "steam:100", state: str = "claimed", at: datetime = NOW, **kwargs):
        return self.store.claim_result(offer_id, state, now=at, **kwargs)

    def test_new_state_has_ledger_events_and_health_keys(self) -> None:
        state = self.store.snapshot(now=NOW)
        self.assertEqual(state["schema"], 2)
        self.assertEqual(state["claims"], {})
        self.assertEqual(state["events"], [])
        self.assertIn("consecutive_failures", state["source_status"]["steam"])
        self.assertIn("attempts", state["source_status"]["steam"])

    def test_legacy_claimed_offer_is_backfilled_unverified(self) -> None:
        legacy = {
            "schema": 1,
            "library": {
                "steam:9": {
                    "id": "steam:9",
                    "source": "steam",
                    "source_id": "9",
                    "title": "Old Claim",
                    "url": "https://store.steampowered.com/app/9/",
                    "claimed": True,
                    "claimed_at": "2025-01-02T03:04:05Z",
                    "first_seen": "2025-01-01T00:00:00Z",
                }
            },
            "upcoming": [],
            "settings": {"auto_refresh_minutes": 30, "auto_open_new": False},
            "last_scan": None,
            "last_attempt": None,
            "source_status": {},
        }
        path = self.data_dir / "library.json"
        path.write_text(json.dumps(legacy), encoding="utf-8")
        reloaded = Store(self.data_dir)
        state = reloaded.snapshot(now=NOW)
        persisted = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["schema"], 2)
        self.assertEqual(persisted["claims"]["steam:9"]["state"], "unverified")
        self.assertEqual(persisted["library"]["steam:9"]["claimed"], True)
        claim = state["claims"]["steam:9"]
        self.assertEqual(claim["state"], "unverified")
        self.assertEqual(claim["origin"], "legacy")
        self.assertEqual(claim["claimed_at"], "2025-01-02T03:04:05Z")
        self.assertTrue(state["offers"][0]["claimed"])
        self.assertEqual(state["offers"][0]["claim"]["state"], "unverified")
        denied = reloaded.claim_attempt("steam:9", "legacy-retry", now=NOW)
        self.assertFalse(denied["allowed"])
        self.assertEqual(denied["reason"], "already_claimed")
        self.assertEqual(denied["claim"]["attempts"], 0)

    def test_attempt_is_idempotent_while_pending(self) -> None:
        first = self.attempt(attempt_id="a1")
        self.assertTrue(first["allowed"])
        self.assertEqual(first["claim"]["attempts"], 1)
        replay = self.attempt(attempt_id="a1")
        self.assertTrue(replay["allowed"])
        self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["claim"]["attempts"], 1)
        other = self.attempt(attempt_id="a2")
        self.assertFalse(other["allowed"])
        self.assertEqual(other["reason"], "in_progress")
        self.assertGreater(other["retry_after_s"], 0)
        self.assertFalse(self.store.get_offer(self.steam_id)["claimed"])

    def test_failure_backoff_then_success(self) -> None:
        self.attempt(attempt_id="a1")
        failed = self.result(
            state="failed", attempt_id="a1", code="network", message="store unreachable"
        )
        self.assertTrue(failed["applied"])
        claim = failed["claim"]
        self.assertEqual(claim["state"], "failed")
        self.assertEqual(claim["consecutive_failures"], 1)
        self.assertEqual(claim["last_error"]["code"], "network")
        self.assertEqual(claim["next_retry_at"], "2026-12-05T12:00:30Z")
        self.assertFalse(self.store.get_offer(self.steam_id)["claimed"])
        # A replay of the same failure is a no-op and does not extend the wait.
        replay = self.result(state="failed", attempt_id="a1", code="network")
        self.assertFalse(replay["applied"])
        self.assertTrue(replay["duplicate"])
        # Too early: smart retry asks the caller to wait.
        early = self.attempt(attempt_id="a2", at=NOW + timedelta(seconds=10))
        self.assertFalse(early["allowed"])
        self.assertEqual(early["reason"], "retry_wait")
        self.assertEqual(early["retry_after_s"], 20)
        # Due again: a new attempt is allowed, backoff grows on the next failure.
        due = self.attempt(attempt_id="a2", at=NOW + timedelta(seconds=30))
        self.assertTrue(due["allowed"])
        self.assertEqual(due["claim"]["attempts"], 2)
        second_fail = self.result(
            state="failed", attempt_id="a2", at=NOW + timedelta(seconds=31)
        )
        self.assertEqual(second_fail["claim"]["consecutive_failures"], 2)
        self.assertEqual(second_fail["claim"]["next_retry_at"], "2026-12-05T12:02:31Z")
        # Success resets the failure streak and marks the offer claimed.
        third = self.attempt(attempt_id="a3", at=NOW + timedelta(seconds=152))
        self.assertTrue(third["allowed"])
        claimed = self.result(
            state="claimed", attempt_id="a3", at=NOW + timedelta(seconds=153)
        )
        self.assertTrue(claimed["applied"])
        self.assertEqual(claimed["claim"]["state"], "claimed")
        self.assertEqual(claimed["claim"]["consecutive_failures"], 0)
        self.assertIsNone(claimed["claim"]["next_retry_at"])
        self.assertTrue(self.store.get_offer(self.steam_id)["claimed"])
        again = self.attempt(attempt_id="a4", at=NOW + timedelta(seconds=154))
        self.assertFalse(again["allowed"])
        self.assertEqual(again["reason"], "already_claimed")
        self.assertEqual(again["claim"]["attempts"], 3)

    def test_retry_after_from_store_wins_over_backoff(self) -> None:
        self.attempt(attempt_id="a1")
        failed = self.result(state="failed", attempt_id="a1", retry_after_s=600)
        self.assertEqual(failed["claim"]["next_retry_at"], "2026-12-05T12:10:00Z")

    def test_needs_login_can_retry_immediately(self) -> None:
        self.attempt(attempt_id="a1")
        outcome = self.result(state="needs_login", attempt_id="a1", code="signed-out")
        self.assertEqual(outcome["claim"]["state"], "needs_login")
        self.assertIsNone(outcome["claim"]["next_retry_at"])
        self.assertFalse(self.store.get_offer(self.steam_id)["claimed"])
        retry = self.attempt(attempt_id="a2", at=NOW + timedelta(seconds=1))
        self.assertTrue(retry["allowed"])
        self.assertEqual(retry["claim"]["attempts"], 2)

    def test_stale_pending_attempt_can_be_retried(self) -> None:
        self.attempt(attempt_id="a1")
        stale = self.attempt(attempt_id="a2", at=NOW + timedelta(minutes=16))
        self.assertTrue(stale["allowed"])
        self.assertEqual(stale["claim"]["attempts"], 2)
        self.assertEqual(stale["claim"]["attempt_id"], "a2")

    def test_verified_is_sticky_and_cannot_be_downgraded(self) -> None:
        self.attempt(attempt_id="a1")
        self.result(state="claimed", attempt_id="a1")
        verified = self.store.verify_claim(
            self.steam_id,
            "verified",
            "steam-library",
            checked_at="2026-12-05T12:05:00Z",
            now=NOW + timedelta(minutes=5),
        )
        self.assertTrue(verified["applied"])
        claim = verified["claim"]
        self.assertEqual(claim["state"], "verified")
        self.assertEqual(claim["verification"]["method"], "steam-library")
        self.assertEqual(claim["verified_at"], "2026-12-05T12:05:00Z")
        self.assertTrue(self.store.get_offer(self.steam_id)["claimed"])
        # Later failures and unverified verdicts never overwrite a verified claim.
        failed = self.result(
            state="failed", at=NOW + timedelta(minutes=6), code="changed"
        )
        self.assertFalse(failed["applied"])
        self.assertEqual(failed["reason"], "protected")
        unverified = self.store.verify_claim(
            self.steam_id, "unverified", "steam-library", now=NOW + timedelta(minutes=7)
        )
        self.assertFalse(unverified["applied"])
        self.assertEqual(unverified["reason"], "not_claimed")
        self.assertEqual(self.store.get_offer(self.steam_id)["claim"]["state"], "verified")
        denied = self.attempt(attempt_id="a9", at=NOW + timedelta(minutes=8))
        self.assertEqual(denied["reason"], "verified")

    def test_verified_result_requires_a_method(self) -> None:
        self.attempt(attempt_id="a1")
        with self.assertRaises(ValueError):
            self.result(state="verified", attempt_id="a1")
        with self.assertRaises(ValueError):
            self.store.verify_claim(self.steam_id, "verified", "   ")
        with self.assertRaises(ValueError):
            self.result(state="exploded", attempt_id="a1")
        self.assertEqual(self.store.get_offer(self.steam_id)["claim"]["state"], "pending")

    def test_claimed_can_upgrade_to_unverified_or_verified(self) -> None:
        self.attempt(attempt_id="a1")
        self.result(state="claimed", attempt_id="a1")
        upgraded = self.store.verify_claim(
            self.steam_id, "unverified", "steam-library", note="not in owned list", now=NOW
        )
        self.assertTrue(upgraded["applied"])
        self.assertEqual(upgraded["claim"]["state"], "unverified")
        self.assertEqual(upgraded["claim"]["verification"]["result"], "unverified")
        self.assertTrue(self.store.get_offer(self.steam_id)["claimed"])
        again = self.store.verify_claim(self.steam_id, "verified", "steam-library", now=NOW)
        self.assertTrue(again["applied"])
        self.assertEqual(again["claim"]["state"], "verified")

    def test_stale_attempt_result_is_ignored(self) -> None:
        self.attempt(attempt_id="a1")
        self.attempt(attempt_id="a2", at=NOW + timedelta(minutes=16))
        stale = self.result(state="claimed", attempt_id="a1")
        self.assertFalse(stale["applied"])
        self.assertEqual(stale["reason"], "stale_attempt")
        self.assertEqual(self.store.get_offer(self.steam_id)["claim"]["state"], "pending")

    def test_manual_mark_and_unmark(self) -> None:
        marked = self.store.set_claimed(self.steam_id, True, now=NOW)
        self.assertTrue(marked["claimed"])
        claim = self.store.get_offer(self.steam_id)["claim"]
        self.assertEqual(claim["state"], "manual")
        self.assertFalse(self.attempt(attempt_id="a1")["allowed"])
        self.store.set_claimed(self.steam_id, False, now=NOW + timedelta(seconds=1))
        self.assertFalse(self.store.get_offer(self.steam_id)["claimed"])
        self.assertNotIn(self.steam_id, self.store.snapshot()["claims"])
        allowed = self.attempt(attempt_id="a2", at=NOW + timedelta(seconds=2))
        self.assertTrue(allowed["allowed"])
        events = self.store.snapshot()["events"]
        self.assertEqual([e["type"] for e in events], ["manual_claimed", "manual_unmarked", "claim_requested"])

    def test_engine_false_mark_never_clears_a_terminal_claim(self) -> None:
        game = {"title": "GOG Freebie", "link": "https://www.gog.com/en/game/gog-freebie"}
        self.store.sync_engine_offers("gog", [{**game, "claimed": True}], now=NOW)
        gog = next(o for o in self.store.snapshot()["offers"] if o["source"] == "gog")
        self.assertTrue(gog["claimed"])
        self.assertEqual(gog["claim"]["state"], "unverified")
        self.assertEqual(gog["claim"]["origin"], "engine")
        # Engine later reports the game as not claimed: the ledger still wins.
        self.store.sync_engine_offers("gog", [game], now=NOW + timedelta(minutes=5))
        gog = next(o for o in self.store.snapshot()["offers"] if o["source"] == "gog")
        self.assertTrue(gog["claimed"])
        self.assertIsNotNone(gog["claimed_at"])
        self.assertEqual(gog["claim"]["state"], "unverified")

    def test_engine_false_mark_clears_unclaimed_flag(self) -> None:
        game = {"title": "GOG Freebie", "link": "https://www.gog.com/en/game/gog-freebie", "claimed": True}
        self.store.sync_engine_offers("gog", [game], now=NOW)
        offer_id = next(iter(self.store.snapshot()["claims"]))
        # A claim that was only ever manually failed is not terminal.
        self.store.set_claimed(offer_id, False, now=NOW)
        self.store.sync_engine_offers("gog", [{**game, "claimed": False}], now=NOW)
        gog = next(o for o in self.store.snapshot()["offers"] if o["source"] == "gog")
        self.assertFalse(gog["claimed"])
        self.assertIsNone(gog["claimed_at"])

    def test_events_are_capped_and_sequenced(self) -> None:
        for index in range(260):
            self.store.set_claimed(self.steam_id, True, now=NOW + timedelta(seconds=index * 2))
            self.store.set_claimed(self.steam_id, False, now=NOW + timedelta(seconds=index * 2 + 1))
        state = self.store.snapshot()
        events = state["events"]
        self.assertEqual(len(events), 500)
        seqs = [event["seq"] for event in events]
        self.assertEqual(seqs, sorted(seqs))
        self.assertEqual(len(set(seqs)), 500)
        self.assertEqual(state["event_seq"], 520)
        self.assertEqual(events[-1]["seq"], 520)
        self.assertEqual(events[-1]["type"], "manual_unmarked")

    def test_ledger_and_health_persist_across_reload(self) -> None:
        self.attempt(attempt_id="a1")
        self.result(state="claimed", attempt_id="a1")
        self.store.verify_claim(self.steam_id, "verified", "steam-library", now=NOW)
        self.store.apply_scan(
            {
                "offers": [make_offer("100", "steam"), make_offer("200", "epic")],
                "upcoming": [],
                "sources": {
                    "steam": {
                        "ok": False,
                        "error": "rate limited",
                        "elapsed_ms": 90,
                        "attempts": 3,
                        "retries": 2,
                        "error_code": "rate_limited",
                        "http_status": 429,
                        "retry_after_s": 60,
                    },
                    "epic": {
                        "ok": True,
                        "count": 1,
                        "error": None,
                        "elapsed_ms": 40,
                        "attempts": 1,
                        "retries": 0,
                    },
                },
                "fetched_at": "2026-12-05T12:10:00Z",
            },
            now=NOW + timedelta(minutes=10),
        )
        reloaded = Store(self.data_dir)
        state = reloaded.snapshot(now=NOW + timedelta(minutes=11))
        claim = state["claims"][self.steam_id]
        self.assertEqual(claim["state"], "verified")
        self.assertEqual(claim["verification"]["method"], "steam-library")
        self.assertTrue(next(o for o in state["offers"] if o["id"] == self.steam_id)["claimed"])
        self.assertEqual([e["type"] for e in state["events"]][:3], ["claim_requested", "claim_claimed", "claim_verified"])
        steam = state["source_status"]["steam"]
        self.assertFalse(steam["ok"])
        self.assertEqual(steam["consecutive_failures"], 1)
        self.assertEqual(steam["total_failures"], 1)
        self.assertEqual(steam["attempts"], 3)
        self.assertEqual(steam["retries"], 2)
        self.assertEqual(steam["error_code"], "rate_limited")
        self.assertEqual(steam["http_status"], 429)
        self.assertEqual(steam["retry_after_s"], 60)
        self.assertEqual(steam["next_retry_at"], "2026-12-05T12:11:00Z")
        epic = state["source_status"]["epic"]
        self.assertTrue(epic["ok"])
        self.assertEqual(epic["consecutive_failures"], 0)

    def test_scan_health_counters_increment_and_reset(self) -> None:
        bad = make_scan([make_offer("100", "steam")], errors={"steam": "timeout"})
        bad["sources"]["steam"].update({"error_code": "timeout", "attempts": 3, "retries": 2})
        self.store.apply_scan(bad, now=NOW)
        self.store.apply_scan(bad, now=NOW + timedelta(minutes=1))
        state = self.store.snapshot(now=NOW + timedelta(minutes=2))
        steam = state["source_status"]["steam"]
        self.assertEqual(steam["consecutive_failures"], 2)
        self.assertEqual(steam["total_failures"], 2)
        self.assertEqual(steam["last_failure_at"], "2026-12-05T12:00:00Z")
        self.assertIsNotNone(steam["next_retry_at"])
        self.assertEqual(steam["error_code"], "timeout")
        self.store.apply_scan(make_scan([make_offer("100", "steam")]), now=NOW + timedelta(minutes=2))
        state = self.store.snapshot(now=NOW + timedelta(minutes=3))
        steam = state["source_status"]["steam"]
        self.assertEqual(steam["consecutive_failures"], 0)
        self.assertEqual(steam["total_failures"], 2)
        self.assertIsNone(steam["next_retry_at"])
        self.assertEqual(steam["last_failure_at"], "2026-12-05T12:00:00Z")

    def test_import_matches_offers_and_verifies(self) -> None:
        self.store.sync_engine_offers(
            "gog",
            [{"title": "GOG Freebie", "link": "https://www.gog.com/en/game/gog-freebie"}],
            now=NOW,
        )
        gog_id = next(o["id"] for o in self.store.snapshot()["offers"] if o["source"] == "gog")
        summary = self.store.import_claims(
            [
                {
                    "title": "Game 100",
                    "platform": "Steam",
                    "link": "https://store.steampowered.com/app/100/Some_Game/?snr=1",
                    "claimedAt": "2026-12-05T11:00:00Z",
                    "verification": {"result": "verified", "method": "steam-library"},
                },
                {"title": "GOG Freebie", "platform": "GOG", "claimedAt": "2026-12-05T11:30:00Z"},
                {"title": "Old Epic Game", "platform": "Epic Games", "claimedAt": "2026-11-01T10:00:00Z"},
                {"title": "Ignored", "platform": "Not A Store", "claimedAt": "2026-11-01T10:00:00Z"},
                "not a record",
            ],
            now=NOW,
        )
        self.assertEqual(summary["imported"], 3)
        self.assertEqual(summary["rejected"], 2)
        state = self.store.snapshot()
        steam_claim = state["claims"][self.steam_id]
        self.assertEqual(steam_claim["state"], "verified")
        self.assertEqual(steam_claim["verification"]["method"], "steam-library")
        self.assertEqual(steam_claim["claimed_at"], "2026-12-05T11:00:00Z")
        self.assertEqual(steam_claim["origin"], "engine")
        gog_claim = state["claims"][gog_id]
        self.assertEqual(gog_claim["state"], "unverified")
        self.assertEqual(gog_claim["verification"]["method"], "engine-history")
        self.assertTrue(next(o for o in state["offers"] if o["id"] == self.steam_id)["claimed"])
        self.assertTrue(next(o for o in state["offers"] if o["id"] == gog_id)["claimed"])
        synthetic = [oid for oid in state["claims"] if oid.startswith("engine:epic:")]
        self.assertEqual(len(synthetic), 1)
        self.assertEqual(state["claims"][synthetic[0]]["title"], "Old Epic Game")
        self.assertNotIn("engine:steam:", "|".join(state["claims"]))
        # Re-importing the same history is a no-op.
        again = self.store.import_claims(
            [
                {
                    "title": "Game 100",
                    "platform": "Steam",
                    "link": "https://store.steampowered.com/app/100/Some_Game/?snr=1",
                    "claimedAt": "2026-12-05T11:00:00Z",
                    "verification": {"result": "verified", "method": "steam-library"},
                },
                {"title": "GOG Freebie", "platform": "GOG", "claimedAt": "2026-12-05T11:30:00Z"},
            ],
            now=NOW + timedelta(minutes=1),
        )
        self.assertEqual(again["imported"], 0)
        self.assertEqual(again["updated"], 0)
        self.assertEqual(again["unchanged"], 2)
        # A later engine verification upgrades the unverified GOG claim.
        upgrade = self.store.import_claims(
            [
                {
                    "title": "GOG Freebie",
                    "platform": "GOG",
                    "link": "https://www.gog.com/en/game/gog-freebie",
                    "claimedAt": "2026-12-05T11:30:00Z",
                    "verification": {"result": "verified", "method": "gog-status"},
                }
            ],
            now=NOW + timedelta(minutes=2),
        )
        self.assertEqual(upgrade["updated"], 1)
        claim = self.store.snapshot()["claims"][gog_id]
        self.assertEqual(claim["state"], "verified")
        self.assertEqual(claim["verification"]["method"], "gog-status")

    def test_import_never_downgrades_verified(self) -> None:
        self.store.verify_claim(self.epic_id, "verified", "epic-confirmation", now=NOW)
        summary = self.store.import_claims(
            [{"title": "Game 200", "platform": "Epic Games", "claimedAt": "2026-12-05T11:00:00Z"}],
            now=NOW,
        )
        self.assertEqual(summary["updated"], 0)
        claim = self.store.snapshot()["claims"][self.epic_id]
        self.assertEqual(claim["state"], "verified")
        self.assertEqual(claim["verification"]["method"], "epic-confirmation")

    def test_import_validates_input(self) -> None:
        with self.assertRaises(ValueError):
            self.store.import_claims("nope")  # type: ignore[arg-type]
        with self.assertRaises(KeyError):
            self.store.claim_attempt("missing", "a1", now=NOW)
        with self.assertRaises(KeyError):
            self.store.claim_result("missing", "claimed", now=NOW)
        with self.assertRaises(ValueError):
            self.store.claim_attempt(self.steam_id, "bad id with spaces", now=NOW)
        with self.assertRaises(ValueError):
            self.store.claim_result(self.steam_id, "nonsense", now=NOW)


class PageIdentityTests(unittest.TestCase):
    def test_page_identity_strips_locale_query_and_www(self) -> None:
        self.assertEqual(
            page_identity("https://www.gog.com/en/game/gog-freebie?utm=1"),
            "gog.com/game/gog-freebie",
        )
        self.assertEqual(
            page_identity("https://store.steampowered.com/app/100/Some_Game/"),
            "store.steampowered.com/app/100",
        )
        self.assertEqual(
            page_identity("https://store.epicgames.com/ar/p/some-game"),
            "store.epicgames.com/p/some-game",
        )
        self.assertIsNone(page_identity("javascript:alert(1)"))
        self.assertIsNone(page_identity(""))
        self.assertEqual(normalize_platform("Epic Games"), "epic")
        self.assertEqual(normalize_platform("prime gaming"), "prime")
        self.assertEqual(normalize_platform("unknown"), "")


class AdapterTests(unittest.TestCase):
    def test_registry_describes_each_store(self) -> None:
        self.assertEqual(sorted(adapters.engine_platforms()), ["gog", "indiegala"])
        self.assertEqual([item.info.key for item in adapters.scan_adapters()], ["epic", "steam"])
        for platform, method in (
            ("epic", "epic-confirmation"),
            ("steam", "steam-library"),
            ("gog", "gog-status"),
            ("indiegala", "indiegala-api"),
        ):
            item = adapters.adapter(platform)
            self.assertEqual(item.info.verification_method, method)
            self.assertEqual(item.info.claim_route, "engine")
            self.assertFalse(item.claim("offer-1")["executable_by_core"])
            self.assertEqual(item.claim("offer-1")["platform"], platform)
        self.assertEqual(adapters.engine_labels(), {"gog": "GOG", "indiegala": "IndieGala"})
        with self.assertRaises(ValueError):
            adapters.adapter("nope")

    def test_validate_checks_host_https_and_expiry(self) -> None:
        epic = adapters.adapter("epic")
        self.assertTrue(epic.validate({"url": "https://store.epicgames.com/ar/p/x", "discount_percent": 100}))
        self.assertFalse(epic.validate({"url": "http://store.epicgames.com/p/x"}))
        self.assertFalse(epic.validate({"url": "https://evil.example/p/x"}))
        self.assertFalse(
            epic.validate(
                {"url": "https://store.epicgames.com/p/x", "ends_at": "2026-01-01T00:00:00Z"},
                now=NOW,
            )
        )
        self.assertFalse(epic.validate({"url": "https://store.epicgames.com/p/x", "discount_percent": 50, "old_price": 10}))
        gog = adapters.adapter("gog")
        self.assertTrue(gog.validate({"url": "https://www.gog.com/en/game/x", "discount_percent": 100}))
        self.assertFalse(gog.validate({"url": "https://freebies.indiegala.com/x"}))

    def test_verify_maps_evidence_to_store_method(self) -> None:
        steam = adapters.adapter("steam")
        self.assertEqual(
            steam.verify({"result": "verified"}), {"result": "verified", "method": "steam-library"}
        )
        self.assertEqual(
            steam.verify({"result": "unverified"}), {"result": "unverified", "method": "steam-library"}
        )
        self.assertEqual(steam.verify(None)["result"], "unverified")
        self.assertEqual(steam.verify(True)["result"], "verified")

    def test_scan_adapter_delegates_discovery_to_fetcher(self) -> None:
        expected = {"source": "epic", "ok": True, "offers": [], "upcoming": [], "count": 0}
        with mock.patch.object(sources, "fetch_epic", return_value=expected) as fetcher:
            result = adapters.adapter("epic").discover(now=NOW, timeout=5)
        self.assertEqual(result, expected)
        fetcher.assert_called_once_with(now=NOW, timeout=5)
        engine = adapters.adapter("gog").discover(now=NOW, timeout=5)
        self.assertFalse(engine["ok"])
        self.assertEqual(engine["error_code"], "engine_only")


class EngineCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-engine-cache-", dir=PROJECT_ROOT / "tests")
        base = Path(self._tmp.name)
        self.extension = base / "extension"
        (self.extension / "content-scripts").mkdir(parents=True)
        (self.extension / "manifest.json").write_text('{"version": "4.4.1"}', encoding="utf-8")
        (self.extension / "background.js").write_text("console.log('engine v1');", encoding="utf-8")
        (self.extension / "content-scripts" / "steam.js").write_text("console.log('steam');", encoding="utf-8")
        self.profile = base / "profile"
        self.cache_dir = self.profile / "Default" / "Service Worker"
        self._write_cache()
        self.marker = base / "engine-cache.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_cache(self) -> None:
        (self.cache_dir / "ScriptCache").mkdir(parents=True, exist_ok=True)
        (self.cache_dir / "ScriptCache" / "cached.js").write_text("stale service worker", encoding="utf-8")

    def test_first_start_clears_stale_cache_and_records_engine(self) -> None:
        cleared = browser_module.prepare_engine_cache(self.profile, self.extension, self.marker)
        self.assertTrue(cleared)
        self.assertFalse(self.cache_dir.exists())
        stored = json.loads(self.marker.read_text(encoding="utf-8"))
        self.assertEqual(len(stored["fingerprint"]), 64)
        self.assertIsInstance(stored["updated_at"], int)
        # A second start with the same engine leaves a fresh cache alone.
        self._write_cache()
        self.assertFalse(browser_module.prepare_engine_cache(self.profile, self.extension, self.marker))
        self.assertTrue((self.cache_dir / "ScriptCache" / "cached.js").exists())

    def test_changed_engine_clears_cache_and_secret_is_ignored(self) -> None:
        browser_module.prepare_engine_cache(self.profile, self.extension, self.marker)
        first = json.loads(self.marker.read_text(encoding="utf-8"))["fingerprint"]
        # The per-run bridge secret must not count as an engine change.
        self._write_cache()
        (self.extension / "bridge-secret.json").write_text('{"token": "one"}', encoding="utf-8")
        self.assertFalse(browser_module.prepare_engine_cache(self.profile, self.extension, self.marker))
        self.assertTrue((self.cache_dir / "ScriptCache" / "cached.js").exists())
        (self.extension / "bridge-secret.json").write_text('{"token": "two"}', encoding="utf-8")
        self.assertFalse(browser_module.prepare_engine_cache(self.profile, self.extension, self.marker))
        # Changing an engine file invalidates the cache and the marker.
        (self.extension / "background.js").write_text("console.log('engine v2');", encoding="utf-8")
        self.assertTrue(browser_module.prepare_engine_cache(self.profile, self.extension, self.marker))
        self.assertFalse(self.cache_dir.exists())
        second = json.loads(self.marker.read_text(encoding="utf-8"))["fingerprint"]
        self.assertNotEqual(first, second)

    def test_missing_extension_changes_nothing(self) -> None:
        missing = self.extension.parent / "missing-extension"
        self.assertFalse(browser_module.prepare_engine_cache(self.profile, missing, self.marker))
        self.assertTrue((self.cache_dir / "ScriptCache" / "cached.js").exists())
        self.assertFalse(self.marker.exists())

    def test_failed_removal_is_retried_instead_of_marked(self) -> None:
        with mock.patch.object(browser_module.shutil, "rmtree", side_effect=OSError("locked")):
            self.assertFalse(
                browser_module.prepare_engine_cache(self.profile, self.extension, self.marker)
            )
        self.assertTrue((self.cache_dir / "ScriptCache" / "cached.js").exists())
        self.assertFalse(self.marker.exists())
        self.assertTrue(browser_module.prepare_engine_cache(self.profile, self.extension, self.marker))
        self.assertTrue(self.marker.exists())

    def test_fingerprint_ignores_the_bridge_secret(self) -> None:
        before = browser_module.engine_fingerprint(self.extension)
        (self.extension / "bridge-secret.json").write_text("token", encoding="utf-8")
        self.assertEqual(browser_module.engine_fingerprint(self.extension), before)
        (self.extension / "bridge-secret.json.tmp").write_text("token", encoding="utf-8")
        self.assertEqual(browser_module.engine_fingerprint(self.extension), before)
        (self.extension / "manifest.json").write_text('{"version": "4.4.2"}', encoding="utf-8")
        self.assertNotEqual(browser_module.engine_fingerprint(self.extension), before)


class SourceRetryTests(unittest.TestCase):
    def test_retry_after_parser(self) -> None:
        self.assertEqual(sources._parse_retry_after("7"), 7.0)
        self.assertEqual(sources._parse_retry_after("0"), 0.0)
        self.assertEqual(sources._parse_retry_after("999999"), 120.0)
        self.assertIsNone(sources._parse_retry_after("soon"))
        self.assertIsNone(sources._parse_retry_after(None))
        future = datetime.now(timezone.utc) + timedelta(seconds=30)
        parsed = sources._parse_retry_after(email.utils.format_datetime(future, usegmt=True))
        self.assertIsNotNone(parsed)
        self.assertGreater(parsed, 10)
        self.assertLessEqual(parsed, 120)

    def _http_error(self, code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
        headers = email.message.Message()
        if retry_after is not None:
            headers["Retry-After"] = retry_after
        return urllib.error.HTTPError("https://store.example/x", code, "err", headers, None)

    def test_429_honors_retry_after_before_success(self) -> None:
        class Response:
            headers = email.message.Message()

            def read(self) -> bytes:
                return b'{"ok": true}'

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        slept: list[float] = []
        stats = sources._new_stats()
        with mock.patch.object(sources.urllib.request, "urlopen", side_effect=[self._http_error(429, "5"), Response()]), mock.patch.object(sources.random, "uniform", return_value=0.0):
            payload = sources._get_json(
                "https://store.example/x",
                stats=stats,
                policy={"retries": 2, "base_s": 1.0, "max_s": 12.0, "jitter": 0.35},
                sleep=slept.append,
            )
        self.assertEqual(payload, {"ok": True})
        self.assertEqual(stats["attempts"], 2)
        self.assertEqual(stats["retries"], 1)
        self.assertEqual(stats["http_status"], 429)
        self.assertEqual(stats["retry_after_s"], 5)
        self.assertEqual(slept, [5.0])

    def test_exponential_backoff_with_jitter_is_capped(self) -> None:
        slept: list[float] = []
        stats = sources._new_stats()
        with mock.patch.object(sources.urllib.request, "urlopen", side_effect=self._http_error(503)), mock.patch.object(sources.random, "uniform", return_value=0.0):
            with self.assertRaises(urllib.error.HTTPError):
                sources._get_json(
                    "https://store.example/x",
                    stats=stats,
                    policy={"retries": 3, "base_s": 1.0, "max_s": 3.0, "jitter": 0.0},
                    sleep=slept.append,
                )
        self.assertEqual(stats["attempts"], 4)
        self.assertEqual(stats["retries"], 3)
        self.assertEqual(slept, [1.0, 2.0, 3.0])
        self.assertEqual(stats["error_code"], "http_server")
        self.assertEqual(stats["http_status"], 503)

    def test_client_errors_are_not_retried(self) -> None:
        slept: list[float] = []
        stats = sources._new_stats()
        with mock.patch.object(sources.urllib.request, "urlopen", side_effect=self._http_error(404)):
            with self.assertRaises(urllib.error.HTTPError):
                sources._get_json(
                    "https://store.example/x",
                    stats=stats,
                    policy={"retries": 3, "base_s": 1.0, "max_s": 3.0, "jitter": 0.0},
                    sleep=slept.append,
                )
        self.assertEqual(stats["attempts"], 1)
        self.assertEqual(stats["retries"], 0)
        self.assertEqual(slept, [])
        self.assertEqual(stats["error_code"], "http_client")

    def test_timeouts_retry_then_raise(self) -> None:
        slept: list[float] = []
        stats = sources._new_stats()
        with mock.patch.object(sources.urllib.request, "urlopen", side_effect=TimeoutError()), mock.patch.object(sources.random, "uniform", return_value=0.0):
            with self.assertRaises(TimeoutError):
                sources._get_json(
                    "https://store.example/x",
                    stats=stats,
                    policy={"retries": 2, "base_s": 0.5, "max_s": 10.0, "jitter": 0.0},
                    sleep=slept.append,
                )
        self.assertEqual(stats["attempts"], 3)
        self.assertEqual(stats["retries"], 2)
        self.assertEqual(slept, [0.5, 1.0])
        self.assertEqual(stats["error_code"], "timeout")

    def test_fetch_results_expose_structured_error_fields(self) -> None:
        with mock.patch.object(sources, "_get_json", side_effect=self._http_error(429, "30")):
            epic = sources.fetch_epic(now=NOW)
        self.assertFalse(epic["ok"])
        self.assertEqual(epic["error_code"], "rate_limited")
        self.assertEqual(epic["http_status"], 429)
        self.assertEqual(epic["attempts"], 1)
        with mock.patch.object(sources, "_get_json", side_effect=TimeoutError()):
            steam = sources.fetch_steam(now=NOW)
        self.assertFalse(steam["ok"])
        self.assertEqual(steam["error_code"], "timeout")
        self.assertIsNone(steam["http_status"])

    def test_fetch_all_carries_retry_metadata(self) -> None:
        epic_fail = {
            "source": "epic",
            "ok": False,
            "error": "rate limited",
            "offers": [],
            "upcoming": [],
            "count": 0,
            "elapsed_ms": 90,
            "attempts": 3,
            "retries": 2,
            "error_code": "rate_limited",
            "http_status": 429,
            "retry_after_s": 45,
        }
        steam_ok = {
            "source": "steam",
            "ok": True,
            "error": None,
            "offers": [],
            "upcoming": [],
            "count": 0,
            "elapsed_ms": 20,
            "attempts": 1,
            "retries": 0,
            "error_code": None,
            "http_status": None,
            "retry_after_s": None,
        }
        with mock.patch.object(sources, "fetch_epic", return_value=epic_fail), mock.patch.object(
            sources, "fetch_steam", return_value=steam_ok
        ):
            scan = sources.fetch_all(now=NOW)
        summary = scan["sources"]["epic"]
        self.assertEqual(summary["attempts"], 3)
        self.assertEqual(summary["retries"], 2)
        self.assertEqual(summary["error_code"], "rate_limited")
        self.assertEqual(summary["http_status"], 429)
        self.assertEqual(summary["retry_after_s"], 45)


class ClaimApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-phase1-api-", dir=PROJECT_ROOT / "tests")
        self.store = Store(self._tmp.name)
        self.store.apply_scan(make_scan([make_offer("100", "steam"), make_offer("200", "epic")]))
        self.server = AppServer(
            ("127.0.0.1", 0),
            RequestHandler,
            controller=Controller(
                self.store,
                fetcher=lambda: make_scan([]),
                opener=lambda url: True,
                block_external=True,
            ),
            static_dir=PROJECT_ROOT / "web",
            favicon_path=PROJECT_ROOT / "assets" / "icon.ico",
            token=TOKEN,
            version="test",
            idle_timeout=3600,
            first_client_timeout=3600,
        )
        self.port = int(self.server.server_address[1])
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.server.server_close()
        self._tmp.cleanup()

    def json_request(self, method: str, path: str, *, body=None, token: str | None = TOKEN):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        headers: dict[str, str] = {}
        if token is not None:
            headers["X-App-Token"] = token
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, json.loads(data.decode("utf-8"))

    def test_claim_endpoints_require_token(self) -> None:
        for path in ("/api/claims/attempt", "/api/claims/result", "/api/claims/verify", "/api/claims/import"):
            status, payload = self.json_request("POST", path, body={}, token=None)
            self.assertEqual(status, 401, path)
            self.assertFalse(payload["ok"])
            status, payload = self.json_request("POST", path, body={}, token="wrong")
            self.assertEqual(status, 401, path)

    def test_full_claim_lifecycle_over_http(self) -> None:
        status, payload = self.json_request(
            "POST", "/api/claims/attempt", body={"offer_id": "steam:100", "attempt_id": "http-1"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["allowed"])
        self.assertEqual(payload["claim"]["attempts"], 1)
        self.assertIn("claims", payload["state"])
        self.assertIn("events", payload["state"])
        status, payload = self.json_request(
            "POST", "/api/claims/attempt", body={"offer_id": "steam:100", "attempt_id": "http-1"}
        )
        self.assertTrue(payload["duplicate"])
        self.assertEqual(payload["claim"]["attempts"], 1)
        status, payload = self.json_request(
            "POST",
            "/api/claims/result",
            body={"offer_id": "steam:100", "attempt_id": "http-1", "state": "failed", "code": "network"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["claim"]["state"], "failed")
        self.assertIsNotNone(payload["claim"]["next_retry_at"])
        status, payload = self.json_request(
            "POST", "/api/claims/result", body={"offer_id": "steam:100", "state": "verified"}
        )
        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])
        status, payload = self.json_request(
            "POST",
            "/api/claims/result",
            body={
                "offer_id": "steam:100",
                "state": "verified",
                "attempt_id": "http-1",
                "verification": {"result": "verified", "method": "steam-library"},
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["claim"]["state"], "verified")
        state = payload["state"]
        self.assertTrue(next(o for o in state["offers"] if o["id"] == "steam:100")["claimed"])
        status, payload = self.json_request(
            "POST", "/api/claims/attempt", body={"offer_id": "steam:100", "attempt_id": "http-2"}
        )
        self.assertFalse(payload["allowed"])
        self.assertEqual(payload["reason"], "verified")
        status, payload = self.json_request(
            "POST",
            "/api/claims/result",
            body={"offer_id": "steam:100", "state": "failed", "code": "changed"},
        )
        self.assertFalse(payload["applied"])
        self.assertEqual(payload["reason"], "protected")
        status, payload = self.json_request(
            "POST",
            "/api/claims/verify",
            body={"offer_id": "epic:200", "result": "verified", "method": "epic-confirmation"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["claim"]["state"], "verified")
        self.assertEqual(payload["claim"]["verification"]["method"], "epic-confirmation")

    def test_import_endpoint_validates_and_imports(self) -> None:
        status, payload = self.json_request(
            "POST",
            "/api/claims/import",
            body={
                "records": [
                    {
                        "title": "Game 100",
                        "platform": "Steam",
                        "link": "https://store.steampowered.com/app/100/",
                        "claimedAt": "2026-12-05T11:00:00Z",
                        "verification": {"result": "verified", "method": "steam-library"},
                    }
                ]
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["imported"], 1)
        self.assertEqual(payload["state"]["claims"]["steam:100"]["state"], "verified")
        status, payload = self.json_request("POST", "/api/claims/import", body={"records": "x"})
        self.assertEqual(status, 400)
        status, payload = self.json_request(
            "POST", "/api/claims/import", body={"records": [{}] * 201}
        )
        self.assertEqual(status, 400)

    def test_bad_inputs_return_clean_errors(self) -> None:
        cases = [
            ("/api/claims/attempt", {"offer_id": "missing", "attempt_id": "a1"}, 404),
            ("/api/claims/attempt", {"offer_id": "steam:100", "attempt_id": "bad id"}, 400),
            ("/api/claims/attempt", {"offer_id": "steam:100", "attempt_id": 7}, 400),
            ("/api/claims/attempt", {"offer_id": "", "attempt_id": "a1"}, 400),
            ("/api/claims/result", {"offer_id": "steam:100", "state": "exploded"}, 400),
            ("/api/claims/result", {"offer_id": "steam:100", "state": "failed", "retry_after_s": "soon"}, 400),
            ("/api/claims/result", {"offer_id": "steam:100", "state": "claimed", "verification": "yes"}, 400),
            ("/api/claims/result", {"offer_id": "steam:100", "state": "claimed", "attempt_id": 5}, 400),
            ("/api/claims/verify", {"offer_id": "steam:100", "result": "maybe", "method": "x"}, 400),
            ("/api/claims/verify", {"offer_id": "steam:100", "result": "verified", "method": ""}, 400),
            ("/api/claims/verify", {"offer_id": "missing", "result": "verified", "method": "x"}, 404),
        ]
        for path, body, expected in cases:
            status, payload = self.json_request("POST", path, body=body)
            self.assertEqual(status, expected, (path, body, payload))
            self.assertFalse(payload["ok"])

    def test_state_endpoint_exposes_ledger(self) -> None:
        self.json_request(
            "POST", "/api/claims/attempt", body={"offer_id": "steam:100", "attempt_id": "s1"}
        )
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        connection.request("GET", "/api/state", headers={"X-App-Token": TOKEN})
        response = connection.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        connection.close()
        self.assertEqual(response.status, 200)
        state = payload["state"]
        self.assertIn("claims", state)
        self.assertIn("events", state)
        self.assertEqual(state["claims"]["steam:100"]["state"], "pending")
        self.assertEqual(state["events"][-1]["type"], "claim_requested")
        self.assertIn("consecutive_failures", state["source_status"]["steam"])


if __name__ == "__main__":
    unittest.main()
