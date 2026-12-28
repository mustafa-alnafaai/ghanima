"""Claim ledger helpers shared by the store, controller and HTTP layer.

The claim ledger is deliberately honest: a claim is only ``verified`` when a
store-side check (library ownership, status endpoint, API acknowledgement) has
confirmed it. Everything else is recorded as ``claimed`` (accepted but not
independently confirmed yet) or ``unverified``. Unknowns are never reported as
successes.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import re

from .util import iso_z, parse_utc

# States a claim record can be in.
CLAIM_STATES = (
    "pending",
    "claimed",
    "verified",
    "unverified",
    "failed",
    "needs_login",
    "manual",
)
# Once a claim is in one of these states it is never claimed again
# automatically. Only an explicit manual unmark removes the record.
TERMINAL_CLAIM_STATES = frozenset({"claimed", "verified", "unverified", "manual"})
# States the engine / dashboard may report as a claim result.
CLAIM_RESULT_STATES = frozenset({"claimed", "verified", "unverified", "failed", "needs_login"})
CLAIM_VERIFY_RESULTS = frozenset({"verified", "unverified"})
# A pending attempt older than this is considered abandoned and may be retried.
CLAIM_PENDING_STALE_S = 15 * 60
CLAIM_ATTEMPT_ID_LIMIT = 20
CLAIM_ATTEMPT_ID_MAX = 64
CLAIM_EVENT_LIMIT = 500

_ATTEMPT_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LOCALE_SEGMENT = re.compile(r"^[a-z]{2}(-[a-z0-9]{2,4})?$")

# Engine platform names (see extension-source/entrypoints/enums/platforms.ts)
# mapped onto the stable, lower-case backend names.
PLATFORM_ALIASES = {
    "steam": "steam",
    "epic games": "epic",
    "epic": "epic",
    "gog": "gog",
    "gog.com": "gog",
    "indiegala": "indiegala",
    "fab": "fab",
    "prime gaming": "prime",
    "prime": "prime",
    "amazon": "prime",
}
CLAIM_PLATFORMS = frozenset({"steam", "epic", "gog", "indiegala", "fab", "prime"})

# Growing per-store delay before a failed claim may be attempted again. The
# last value repeats. Values are seconds.
CLAIM_RETRY_DELAYS: dict[str, tuple[int, ...]] = {
    "epic": (60, 180, 600, 1800, 3600),
    "steam": (30, 120, 300, 900, 1800),
    "gog": (45, 180, 600, 1800, 3600),
    "indiegala": (30, 120, 300, 900, 1800),
    "default": (60, 180, 600, 1800, 3600),
}
CLAIM_RETRY_CAP_S = 6 * 3600
CLAIM_RETRY_AFTER_CAP_S = 24 * 3600


def safe_text(value: object, limit: int) -> str:
    """Single-line, control-character-free text truncated to ``limit``."""
    text = "" if value is None else str(value)
    text = _CONTROL_RE.sub("", text)
    text = " ".join(text.split())
    return text[:limit]


def comparable_title(value: object) -> str:
    """Case-folded single-spaced title used to match engine history to offers."""
    return " ".join(safe_text(value, 300).casefold().split())


def normalize_platform(value: object) -> str:
    return PLATFORM_ALIASES.get(safe_text(value, 40).casefold(), "")


def valid_attempt_id(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not _ATTEMPT_ID_RE.match(text):
        raise ValueError("معرّف المحاولة غير صالح")
    return text


def claim_retry_delay(
    platform: str, consecutive_failures: int, retry_after_s: object = None
) -> int:
    """Seconds to wait before retrying a failed claim.

    The store's ``Retry-After`` wins when it asks for a longer wait than our
    own backoff. Both are capped so a claim can never be parked for days.
    """
    delays = CLAIM_RETRY_DELAYS.get(platform, CLAIM_RETRY_DELAYS["default"])
    index = min(max(int(consecutive_failures or 0), 1), len(delays)) - 1
    base = delays[index]
    requested = 0
    try:
        if retry_after_s is not None:
            requested = int(float(retry_after_s))
    except (TypeError, ValueError):
        requested = 0
    requested = min(max(requested, 0), CLAIM_RETRY_AFTER_CAP_S)
    return max(1, min(CLAIM_RETRY_CAP_S, max(base, requested)))


def page_identity(url: object) -> str | None:
    """Comparable page key: host (without www) plus the first two path parts.

    Mirrors the engine's ``pageIdentity``: a store page can carry a locale
    prefix, a query string or a trailing slug that differ between the claim
    history and the library record.
    """
    import urllib.parse

    text = safe_text(url, 1000)
    if not text:
        return None
    try:
        parsed = urllib.parse.urlsplit(text)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return None
    segments = [part for part in parsed.path.lower().split("/") if part]
    if len(segments) > 1 and _LOCALE_SEGMENT.match(segments[0]):
        segments = segments[1:]
    return f"{host}/{'/'.join(segments[:2])}"


def normalize_verification(raw: object, checked_at: str | None = None) -> dict[str, str | None] | None:
    """Sanitize a verification payload, or return None when it is not usable."""
    if not isinstance(raw, dict):
        return None
    result = safe_text(raw.get("result") or raw.get("status"), 20).casefold()
    method = safe_text(raw.get("method"), 60)
    if result not in CLAIM_VERIFY_RESULTS or not method:
        return None
    note_raw = raw.get("note")
    note = safe_text(note_raw, 200) if note_raw is not None else ""
    checked_raw = raw.get("checkedAt") if raw.get("checkedAt") is not None else raw.get("checked_at")
    parsed = parse_utc(safe_text(checked_raw, 40)) if checked_raw else None
    checked = iso_z(parsed) if parsed is not None else checked_at
    return {
        "result": result,
        "method": method,
        "checked_at": checked,
        "note": note or None,
    }
