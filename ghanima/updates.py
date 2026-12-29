"""Read-only update check against the public GitHub Releases API.

The check is user-triggered, sends no identifiers and never downloads or
installs anything. Automatic installation is intentionally out of scope until
signed releases exist (see the code signing policy and roadmap).
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any

from . import __version__

LOGGER = logging.getLogger(__name__)

LATEST_RELEASE_URL = "https://api.github.com/repos/mustafa-alnafaai/ghanima/releases/latest"
_VERSION_RE = re.compile(r"^\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?(?:[-+].*)?\s*$")


def version_key(value: object) -> tuple[int, int, int, int] | None:
    """Parse a simple release version into a comparable tuple."""
    match = _VERSION_RE.match(str(value or ""))
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups()[:4])  # type: ignore[return-value]


def version_is_newer(candidate: object, current: object = __version__) -> bool:
    newer = version_key(candidate)
    ours = version_key(current)
    return bool(newer and ours and newer > ours)


def _clean_text(value: object, limit: int = 300) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = " ".join(value.split())
    return cleaned[:limit]


def fetch_latest_release(timeout: float = 8.0) -> dict[str, Any]:
    """Fetch and normalize the latest stable GitHub release.

    Raises ``OSError``/``ValueError`` on network or payload problems; the
    controller converts that into a safe, user-visible status.
    """
    request = urllib.request.Request(
        LATEST_RELEASE_URL,
        headers={
            "User-Agent": f"Ghanima/{__version__}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(512_000)
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Unexpected release payload")
    tag = _clean_text(payload.get("tag_name"), 80)
    if not tag or version_key(tag) is None:
        raise ValueError("Release payload has no valid tag")
    url = _clean_text(payload.get("html_url"), 500)
    if not url.startswith("https://github.com/mustafa-alnafaai/ghanima/releases/"):
        url = "https://github.com/mustafa-alnafaai/ghanima/releases"
    return {
        "tag": tag,
        "name": _clean_text(payload.get("name"), 160) or tag,
        "url": url,
        "published_at": _clean_text(payload.get("published_at"), 40) or None,
        "prerelease": bool(payload.get("prerelease")),
        "draft": bool(payload.get("draft")),
    }


def update_result(
    release: dict[str, Any], *, current_version: str = __version__, checked_at: str
) -> dict[str, Any]:
    latest = str(release.get("tag") or "")
    return {
        "ok": True,
        "current_version": current_version,
        "latest_version": latest.lstrip("v") or None,
        "latest_tag": latest or None,
        "update_available": version_is_newer(latest, current_version),
        "release_url": release.get("url"),
        "release_name": release.get("name"),
        "published_at": release.get("published_at"),
        "checked_at": checked_at,
    }


__all__ = [
    "LATEST_RELEASE_URL",
    "fetch_latest_release",
    "update_result",
    "version_is_newer",
    "version_key",
]
