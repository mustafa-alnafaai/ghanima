# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools import check_links  # noqa: E402

REQUIRED_DOCS = (
    "docs/CONTRIBUTING.md",
    "docs/CODE_OF_CONDUCT.md",
    "docs/SECURITY.ar.md",
    "docs/DEVELOPMENT.md",
    "docs/ROADMAP.md",
    "docs/SIGNPATH.md",
    "docs/RELIABILITY.md",
    "docs/legal/AUTHORS.md",
    "docs/legal/COPYRIGHT.md",
    "docs/legal/NOTICE",
    "docs/legal/THIRD-PARTY-NOTICES.md",
    "docs/brand/banner-github.png",
    "docs/screenshots/connect.png",
    "docs/screenshots/english-offers.png",
)
REQUIRED_ROOT_POLICIES = (
    "README.md",
    "README.ar.md",
    "LICENSE",
    "SECURITY.md",
    "PRIVACY.md",
    "CODE_SIGNING_POLICY.md",
    "CHANGELOG.md",
)
class PackagingRegressionTests(unittest.TestCase):
    def test_release_required_inputs_exist(self) -> None:
        release_script = (PROJECT_ROOT / "release.ps1").read_text(encoding="utf-8")
        match = re.search(r"\$required\s*=\s*@\((.*?)\)", release_script, re.DOTALL)
        self.assertIsNotNone(match, "release.ps1 has no $required list")
        required = re.findall(r'"([^"]+)"', match.group(1))
        self.assertIn("docs", required)
        self.assertIn("extension-source", required)
        for item in required:
            if item in {"Ghanima.exe", "_internal", "extension"}:
                continue  # build outputs, checked by CI's package smoke test
            self.assertTrue((PROJECT_ROOT / item).exists(), f"Missing release input: {item}")

    def test_public_documents_and_policies_are_present(self) -> None:
        for relative in REQUIRED_ROOT_POLICIES + REQUIRED_DOCS:
            self.assertTrue((PROJECT_ROOT / relative).is_file(), relative)

    def test_release_copies_docs_and_excludes_runtime_secrets(self) -> None:
        release_script = (PROJECT_ROOT / "release.ps1").read_text(encoding="utf-8")
        self.assertRegex(release_script, r'foreach \(\$dir in @\([^)]*"docs"')
        self.assertIn('bridge-secret.json', release_script)
        self.assertIn('Join-Path $stage "data"', release_script)
        self.assertRegex(
            release_script,
            r'foreach \(\$dir in @\([^)]*"_internal", "extension", "docs", "assets"',
        )
        # Packaging uses an allowlist; it must never copy the whole root folder.
        self.assertNotIn("Copy-Item -LiteralPath $root ", release_script)
        self.assertNotIn("Copy-Item -Path $root", release_script)

    def test_ignore_rules_cover_runtime_and_build_outputs(self) -> None:
        ignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
        for pattern in (
            "data/",
            ".work/",
            ".builddeps/",
            ".buildtmp/",
            "release/",
            "extension/bridge-secret.json",
            "*.pfx",
            ".env",
        ):
            self.assertIn(pattern, ignore)

    def test_required_ui_assets_for_background_mode_exist(self) -> None:
        for relative in (
            "web/engine-host.html",
            "web/engine-host.js",
            "assets/icon.ico",
            "ghanima/tray.py",
            "ghanima/background.py",
        ):
            self.assertTrue((PROJECT_ROOT / relative).is_file(), relative)

    def test_markdown_links_resolve(self) -> None:
        checked, broken = check_links.broken_links()
        self.assertGreater(checked, 50)
        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
