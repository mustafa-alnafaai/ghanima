# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ghanima.adapters import capability_for, capability_key  # noqa: E402
from ghanima.controller import Controller  # noqa: E402
from ghanima.store import Store  # noqa: E402
from ghanima.updates import version_is_newer, version_key  # noqa: E402
from tests.test_store import make_offer, make_scan  # noqa: E402


class CapabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-roadmap-", dir=PROJECT_ROOT / "tests")
        self.store = Store(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_capability_keys_match_links_robustly(self) -> None:
        self.assertEqual(
            capability_key("steam", "https://store.steampowered.com/app/752590/A_Plague_Tale/?l=arabic"),
            "app:752590",
        )
        self.assertEqual(
            capability_key("epic", "https://store.epicgames.com/ar/p/alien-isolation"),
            capability_key("epic", "https://store.epicgames.com/en-US/p/alien-isolation?lang=en"),
        )
        self.assertEqual(
            capability_key("gog", "https://www.gog.com/en/game/test_giveaway/"),
            capability_key("gog", "https://www.gog.com/en/game/test_giveaway"),
        )
        self.assertIsNone(capability_key("steam", "not a url"))
        self.assertIsNone(capability_key("steam", "/app/1"))

    def test_scan_offer_is_unknown_then_supported_or_unsupported(self) -> None:
        offers = [
            make_offer("752590", "steam", title="A Plague Tale"),
            make_offer("222621", "steam", title="DLC not in the engine"),
            make_offer("control", "epic", title="Control"),
        ]
        self.store.apply_scan(make_scan(offers))
        initial = {item["id"]: item for item in self.store.snapshot()["offers"]}
        self.assertIsNone(initial["steam:752590"]["claimable"])
        self.assertIsNone(initial["epic:control"]["claimable"])

        result = self.store.update_engine_capabilities(
            "steam",
            ["https://store.steampowered.com/app/752590/A_Plague_Tale/"],
        )
        self.assertEqual(result["count"], 1)
        state = {item["id"]: item for item in self.store.snapshot()["offers"]}
        self.assertTrue(state["steam:752590"]["claimable"])
        self.assertFalse(state["steam:222621"]["claimable"])
        self.assertIsNone(state["epic:control"]["claimable"])

        self.store.update_engine_capabilities(
            "epic", ["https://store.epicgames.com/en-US/p/control"]
        )
        state = {item["id"]: item for item in self.store.snapshot()["offers"]}
        self.assertTrue(state["epic:control"]["claimable"])

    def test_engine_store_offers_are_claimable_without_capability_keys(self) -> None:
        offers = [
            make_offer("752590", "steam", title="Supported"),
            make_offer("555", "steam", title="Unsupported"),
        ]
        self.store.apply_scan(make_scan(offers))
        self.store.update_engine_capabilities("steam", ["https://store.steampowered.com/app/752590/"])
        self.store.sync_engine_offers(
            "gog",
            [{"title": "A GOG giveaway", "link": "https://www.gog.com/en/game/a_giveaway"}],
        )
        state = {item["id"]: item for item in self.store.snapshot()["offers"]}
        gog = next(item for item in state.values() if item["source"] == "gog")
        self.assertTrue(gog["claimable"])

    def test_claim_attempt_rejects_known_unsupported_offer(self) -> None:
        offers = [
            make_offer("752590", "steam", title="Supported"),
            make_offer("222621", "steam", title="DLC"),
        ]
        self.store.apply_scan(make_scan(offers))
        self.store.update_engine_capabilities("steam", ["https://store.steampowered.com/app/752590/"])
        denied = self.store.claim_attempt("steam:222621", "attempt-dlc")
        self.assertFalse(denied["allowed"])
        self.assertEqual(denied["reason"], "unsupported_offer")
        self.assertIsNone(denied["claim"])
        allowed = self.store.claim_attempt("steam:752590", "attempt-ok")
        self.assertTrue(allowed["allowed"])

    def test_adapter_capability_helper_handles_unknown_platform(self) -> None:
        self.assertIsNone(capability_for("nope", {"url": "https://example.com/a"}, set()))
        self.assertTrue(
            capability_for(
                "steam",
                {"url": "https://store.steampowered.com/app/9/"},
                {capability_key("steam", "https://store.steampowered.com/app/9/")},
            )
        )


class SettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-settings-", dir=PROJECT_ROOT / "tests")
        self.store = Store(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_new_settings_have_safe_defaults_and_validation(self) -> None:
        settings = self.store.get_settings()
        self.assertTrue(settings["background_mode"])
        self.assertFalse(settings["notify_claims"])
        self.assertFalse(settings["onboarding_dismissed"])
        updated = self.store.update_settings(
            {
                "background_mode": False,
                "notify_claims": True,
                "onboarding_dismissed": True,
            }
        )
        self.assertFalse(updated["background_mode"])
        self.assertTrue(updated["notify_claims"])
        self.assertTrue(updated["onboarding_dismissed"])
        for key in ("background_mode", "notify_claims", "onboarding_dismissed", "auto_open_new"):
            with self.assertRaises(ValueError):
                self.store.update_settings({key: "yes"})


class UpdateCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-update-", dir=PROJECT_ROOT / "tests")
        self.store = Store(self._tmp.name)
        self.calls = 0

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def release(self) -> dict:
        self.calls += 1
        return {
            "tag": "v9.9.9",
            "name": "Ghanima 9.9.9",
            "url": "https://github.com/mustafa-alnafaai/ghanima/releases/tag/v9.9.9",
            "published_at": "2027-01-01T00:00:00Z",
        }

    def test_version_comparison(self) -> None:
        self.assertEqual(version_key("v2.4.0"), (2, 4, 0, 0))
        self.assertTrue(version_is_newer("v2.4.0", "2.3.2"))
        self.assertFalse(version_is_newer("v2.3.2", "2.3.2"))
        self.assertFalse(version_is_newer("not-a-version", "2.3.2"))

    def test_check_reports_update_and_caches_without_installing(self) -> None:
        controller = Controller(
            self.store,
            fetcher=lambda: make_scan([]),
            release_fetcher=self.release,
            current_version="2.3.2",
            block_external=True,
        )
        result = controller.check_updates(force=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["update_available"])
        self.assertEqual(result["current_version"], "2.3.2")
        self.assertEqual(result["latest_version"], "9.9.9")
        self.assertFalse(result["cached"])
        self.assertEqual(self.calls, 1)
        cached = controller.check_updates()
        self.assertTrue(cached["cached"])
        self.assertEqual(self.calls, 1)
        controller.check_updates(force=True)
        self.assertEqual(self.calls, 2)

    def test_failure_is_safe_and_does_not_leak_exception(self) -> None:
        def broken() -> dict:
            raise OSError("C:\\Users\\private\\secret.txt")

        controller = Controller(
            self.store,
            fetcher=lambda: make_scan([]),
            release_fetcher=broken,
            block_external=True,
        )
        result = controller.check_updates(force=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "update_check_failed")
        self.assertNotIn("secret.txt", json.dumps(result, ensure_ascii=False))

    def test_blocked_external_mode_never_uses_network(self) -> None:
        controller = Controller(
            self.store, fetcher=lambda: make_scan([]), block_external=True
        )
        result = controller.check_updates(force=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "external_blocked")
        self.assertEqual(self.calls, 0)


class DiagnosticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-diag-", dir=PROJECT_ROOT / "tests")
        self.store = Store(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_report_is_useful_and_sanitized(self) -> None:
        secret_title = "PRIVATE_TITLE_9f2a"
        secret_url = "https://store.steampowered.com/app/123/PRIVATE-URL-SLUG/"
        offer = make_offer("123", "steam", title=secret_title)
        offer["url"] = secret_url
        self.store.apply_scan(make_scan([offer], errors={"epic": "PRIVATE_ERROR_MESSAGE"}))
        self.store.update_engine_capabilities("steam", ["https://store.steampowered.com/app/999/"])
        controller = Controller(
            self.store,
            fetcher=lambda: make_scan([offer]),
            current_version="9.9.9-test",
            block_external=True,
        )
        report = controller.diagnostics()
        blob = json.dumps(report, ensure_ascii=False)
        self.assertEqual(report["app"]["version"], "9.9.9-test")
        self.assertEqual(report["state"]["offers_total"], 1)
        self.assertEqual(report["state"]["offers_unsupported"], 1)
        self.assertEqual(report["state"]["offers_claimable"], 0)
        self.assertIn("steam", report["engine_capabilities"])
        self.assertEqual(report["sources"]["epic"].get("ok"), False)
        for forbidden in (
            secret_title,
            secret_url,
            "PRIVATE-URL-SLUG",
            "PRIVATE_ERROR_MESSAGE",
            str(self.store.data_dir),
            self._tmp.name,
        ):
            self.assertNotIn(forbidden, blob)
        self.assertNotIn("token", blob.casefold())


if __name__ == "__main__":
    unittest.main()
