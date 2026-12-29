#!/usr/bin/env python3
"""Generate a CycloneDX 1.5 SBOM for a Ghanima release.

The report covers the Python runtime/build tool, the bundled engine's npm
dependency graph (runtime and build-only packages) and the upstream fork base.
It is deterministic for a given version and lockfile, and uses only the Python
standard library.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ghanima import __version__  # noqa: E402

_PROJECT_URL = "https://github.com/mustafa-alnafaai/ghanima"
_RELEASE_URL = _PROJECT_URL + "/releases"
_NPM_LICENSE_FALLBACK = {
    "react": "MIT",
    "react-dom": "MIT",
    "scheduler": "MIT",
}
_PYINSTALLER_LICENSES = {
    "pyinstaller": "GPL-2.0-or-later WITH Bootloader-exception",
}


def npm_license(extension_source: Path, package_path: str, info: dict[str, Any]) -> str | None:
    value = info.get("license")
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict) and isinstance(value.get("type"), str):
        return value["type"].strip()
    installed = extension_source / package_path / "package.json"
    try:
        payload = json.loads(installed.read_text(encoding="utf-8"))
        value = payload.get("license")
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict) and isinstance(value.get("type"), str):
            return value["type"].strip()
    except (OSError, ValueError, TypeError):
        pass
    name = package_path.rsplit("node_modules/", 1)[-1]
    return _NPM_LICENSE_FALLBACK.get(name)


def npm_components(extension_source: Path) -> list[dict[str, Any]]:
    lock_path = extension_source / "package-lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    packages = lock.get("packages")
    if not isinstance(packages, dict):
        raise ValueError("package-lock.json has no packages map")
    components: dict[str, dict[str, Any]] = {}
    for package_path, info in packages.items():
        if not package_path or not isinstance(info, dict):
            continue
        version = info.get("version")
        if not isinstance(version, str) or not version:
            continue
        name = package_path.rsplit("node_modules/", 1)[-1]
        if not name:
            continue
        purl = "pkg:npm/" + urllib.parse.quote(name, safe="/") + "@" + urllib.parse.quote(version, safe="")
        if purl in components:
            continue
        scope = "build-only" if info.get("dev") is True else "runtime"
        component: dict[str, Any] = {
            "type": "library",
            "bom-ref": purl,
            "name": name,
            "version": version,
            "purl": purl,
            "properties": [
                {"name": "ghanima:scope", "value": scope},
                {"name": "ghanima:optional", "value": "true" if info.get("optional") else "false"},
            ],
        }
        license_name = npm_license(extension_source, package_path, info)
        if license_name:
            component["licenses"] = [{"license": {"name": license_name}}]
        components[purl] = component
    return [components[key] for key in sorted(components)]


def build_components() -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    python_version = ".".join(str(part) for part in sys.version_info[:3])
    python_purl = "pkg:generic/cpython@" + urllib.parse.quote(python_version, safe=".")
    components.append(
        {
            "type": "platform",
            "bom-ref": python_purl,
            "name": "CPython",
            "version": python_version,
            "purl": python_purl,
            "licenses": [{"license": {"name": "Python Software Foundation License 2.0"}}],
            "properties": [{"name": "ghanima:scope", "value": "runtime"}],
        }
    )
    requirements = ROOT / "requirements-build.txt"
    if requirements.is_file():
        for raw in requirements.read_text(encoding="utf-8").splitlines():
            line = raw.split("#", 1)[0].strip()
            match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s;]+)$", line)
            if not match:
                continue
            name, version = match.group(1), match.group(2)
            purl = "pkg:pypi/" + urllib.parse.quote(name.lower(), safe="") + "@" + urllib.parse.quote(version, safe="")
            component: dict[str, Any] = {
                "type": "application" if name.lower() == "pyinstaller" else "library",
                "bom-ref": purl,
                "name": name,
                "version": version,
                "purl": purl,
                "properties": [{"name": "ghanima:scope", "value": "build-only"}],
            }
            license_name = _PYINSTALLER_LICENSES.get(name.lower())
            if license_name:
                component["licenses"] = [{"license": {"name": license_name}}]
            components.append(component)
    return components


def build_sbom(version: str) -> dict[str, Any]:
    extension_source = ROOT / "extension-source"
    lock_path = extension_source / "package-lock.json"
    if not lock_path.is_file():
        raise FileNotFoundError(lock_path)
    components = build_components() + npm_components(extension_source)
    components.append(
        {
            "type": "application",
            "bom-ref": "pkg:generic/free-game-claimer@4.4.0",
            "name": "Free Game Claimer (upstream fork base)",
            "version": "4.4.0",
            "purl": "pkg:generic/free-game-claimer@4.4.0",
            "licenses": [{"license": {"name": "GPL-3.0-only"}}],
            "externalReferences": [
                {"type": "vcs", "url": "https://github.com/spin311/epic-free-games-claim"}
            ],
            "properties": [{"name": "ghanima:scope", "value": "source-attribution"}],
        }
    )
    serial = uuid.uuid5(uuid.NAMESPACE_URL, f"{_PROJECT_URL}/sbom/{version}")
    timestamp = (
        datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    root_purl = "pkg:generic/ghanima@" + urllib.parse.quote(version, safe=".")
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": "urn:uuid:" + str(serial),
        "version": 1,
        "metadata": {
            "timestamp": timestamp,
            "tools": {
                "components": [
                    {
                        "type": "application",
                        "name": "Ghanima SBOM generator",
                        "version": "1.0.0",
                    }
                ]
            },
            "component": {
                "type": "application",
                "bom-ref": root_purl,
                "name": "Ghanima",
                "version": version,
                "purl": root_purl,
                "licenses": [{"license": {"name": "GPL-3.0-only"}}],
                "externalReferences": [
                    {"type": "website", "url": _PROJECT_URL},
                    {"type": "distribution", "url": _RELEASE_URL},
                ],
                "properties": [
                    {"name": "ghanima:developer", "value": "Mustafa Saad Mutashar Al-Nafaai (Iraq)"},
                    {"name": "ghanima:platform", "value": "Windows 10/11 x64"},
                ],
            },
        },
        "components": components,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a Ghanima CycloneDX SBOM")
    parser.add_argument("--version", default=__version__)
    parser.add_argument(
        "--output",
        default=str(ROOT / "release" / f"Ghanima-{__version__}-win64.cdx.json"),
    )
    args = parser.parse_args(argv)
    try:
        sbom = build_sbom(str(args.version))
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(sbom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    except Exception as exc:
        print(f"SBOM generation failed: {exc}", file=sys.stderr)
        return 1
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(
        f"Wrote {output} ({len(sbom['components'])} components, sha256 {digest})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
