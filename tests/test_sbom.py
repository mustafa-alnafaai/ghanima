# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools import make_sbom  # noqa: E402


class SbomTests(unittest.TestCase):
    def test_sbom_is_cyclonedx_with_expected_components(self) -> None:
        sbom = make_sbom.build_sbom("9.9.9-test")
        self.assertEqual(sbom["bomFormat"], "CycloneDX")
        self.assertEqual(sbom["specVersion"], "1.5")
        root = sbom["metadata"]["component"]
        self.assertEqual(root["name"], "Ghanima")
        self.assertEqual(root["version"], "9.9.9-test")
        self.assertEqual(root["purl"], "pkg:generic/ghanima@9.9.9-test")
        developer = next(p for p in root["properties"] if p["name"] == "ghanima:developer")
        self.assertIn("Iraq", developer["value"])
        names = {item["name"] for item in sbom["components"]}
        self.assertIn("node-html-parser", names)
        self.assertIn("react", names)
        self.assertIn("pyinstaller", names)
        self.assertIn("CPython", names)
        self.assertNotIn("pillow", {name.lower() for name in names})
        refs = [item["bom-ref"] for item in sbom["components"]]
        self.assertEqual(len(refs), len(set(refs)))
        self.assertTrue(any(item.get("purl") == "pkg:pypi/pyinstaller@6.22.3" for item in sbom["components"]))
        serial = sbom["serialNumber"]
        self.assertTrue(serial.startswith("urn:uuid:"))
        self.assertEqual(serial, make_sbom.build_sbom("9.9.9-test")["serialNumber"])
        json.dumps(sbom)


if __name__ == "__main__":
    unittest.main()
