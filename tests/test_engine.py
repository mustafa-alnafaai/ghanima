"""Tests for reading the browser profile's claim-engine state."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ghanima.engine import EXTENSION_ID, developer_mode_enabled, ensure_engine_enabled, profile_engine_state


class EngineProfileStateTests(unittest.TestCase):
    def test_missing_profile_is_treated_as_not_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = profile_engine_state(Path(tmp) / "no-profile")
            self.assertFalse(state["developer_mode"])
            self.assertFalse(state["installed"])
            self.assertEqual(state["disable_reasons"], [])
            self.assertFalse(developer_mode_enabled(Path(tmp) / "no-profile"))

    def test_reads_developer_mode_extension_entry_and_disable_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            default = profile / "Default"
            default.mkdir()
            payload = {
                "extensions": {
                    "ui": {"developer_mode": True},
                    "settings": {EXTENSION_ID: {"disable_reasons": [1 << 24]}},
                }
            }
            (default / "Secure Preferences").write_text(json.dumps(payload), encoding="utf-8")
            state = profile_engine_state(profile)
            self.assertTrue(state["developer_mode"])
            self.assertTrue(state["installed"])
            self.assertEqual(state["disable_reasons"], [16777216])
            self.assertTrue(developer_mode_enabled(profile))

    def test_corrupt_preferences_do_not_crash_startup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            (profile / "Default").mkdir()
            (profile / "Default" / "Secure Preferences").write_text("{not json", encoding="utf-8")
            state = profile_engine_state(profile)
            self.assertFalse(state["developer_mode"])
            self.assertFalse(state["installed"])

    def test_engine_setup_is_a_noop_once_developer_mode_is_on(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            (profile / "Default").mkdir()
            payload = {"extensions": {"ui": {"developer_mode": True}, "settings": {}}}
            (profile / "Default" / "Secure Preferences").write_text(json.dumps(payload), encoding="utf-8")
            # No browser is needed (or launched) when the profile is already prepared.
            self.assertTrue(ensure_engine_enabled(profile, timeout=1.0, browser=r"C:\does-not-exist\msedge.exe"))


if __name__ == "__main__":
    unittest.main()
