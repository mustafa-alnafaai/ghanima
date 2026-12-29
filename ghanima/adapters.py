"""Store adapter interface — the first step of the gradual adapter architecture.

Each supported store has one adapter describing how the core discovers its
offers, validates them, who executes a claim, how a claim is verified and who
syncs its offer list. The Python core deliberately never signs in to a store or
executes a claim: for every current store the actual claim runs in the bundled
browser engine with the user's own session, so ``claim`` reports the route
instead of performing a purchase. This keeps the interface honest now and lets
a future adapter (for example a pure-HTTP store) implement the same methods
without touching the controller, store or UI.

GOG and IndieGala offers are synced from the engine; Epic and Steam offers are
discovered by the Python fetchers. Both kinds implement the same interface.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Protocol, runtime_checkable

from .util import ensure_utc, parse_utc


@dataclass(frozen=True)
class AdapterInfo:
    key: str
    label: str
    # "scan": offers come from the Python fetchers. "engine": the browser
    # engine's own list is the source of truth for these offers.
    discover_route: str
    # "engine": the bundled browser engine executes claims with the user's
    # signed-in session. The Python core only orchestrates and records.
    claim_route: str
    # Method name stored on a verified claim receipt for this store.
    verification_method: str
    # Hosts accepted for offers of this store (https only).
    allowed_hosts: tuple[str, ...]


@runtime_checkable
class StoreAdapter(Protocol):
    """Discover · Validate · Claim · Verify · Sync."""

    info: AdapterInfo

    def discover(self, now: datetime | None, timeout: float) -> dict[str, Any]: ...

    def validate(self, offer: dict[str, Any], now: datetime | None = None) -> bool: ...

    def claim(self, offer_id: str) -> dict[str, Any]: ...

    def claim_capability(
        self, offer: dict[str, Any], engine_keys: set[str] | None
    ) -> bool | None: ...

    def verify(self, evidence: Any = None) -> dict[str, Any]: ...

    def sync(self, games: list[Any] | None = None) -> dict[str, Any]: ...


class _BaseAdapter:
    def __init__(self, info: AdapterInfo):
        self.info = info

    # -- shared validation -------------------------------------------------
    def validate(self, offer: dict[str, Any], now: datetime | None = None) -> bool:
        """An offer is usable when its link is https on the store's hosts and
        its promotion has not ended."""
        if not isinstance(offer, dict):
            return False
        if self.info.discover_route == "engine" and offer.get("upcoming"):
            return False
        url = str(offer.get("url") or offer.get("link") or "")
        try:
            import urllib.parse

            parsed = urllib.parse.urlsplit(url)
        except ValueError:
            return False
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in self.info.allowed_hosts:
            return False
        end = parse_utc(offer.get("ends_at"))
        if end is not None and end <= ensure_utc(now):
            return False
        price = offer.get("old_price")
        if price is not None and float(offer.get("discount_percent") or 0) < 100:
            return False
        return True

    # -- claim / verify ----------------------------------------------------
    def claim(self, offer_id: str) -> dict[str, Any]:
        """Describe how a claim for this offer must be executed.

        The Python core must not execute store claims itself (it has no store
        session and no password); it records the attempt and asks the engine.
        """
        return {
            "offer_id": offer_id,
            "platform": self.info.key,
            "route": self.info.claim_route,
            "executable_by_core": False,
        }

    def claim_capability(
        self, offer: dict[str, Any], engine_keys: set[str] | None
    ) -> bool | None:
        """Whether the bundled engine can claim this offer automatically.

        Engine-discovered stores are authoritative from their own list, so an
        unknown key set does not make them unclaimable. Offers discovered by
        the Python fetchers (Epic, Steam) are only claimable when the engine's
        latest list contains them; before that list is known the answer is
        unknown (``None``) instead of an optimistic yes.
        """
        if not isinstance(offer, dict):
            return None
        if self.info.discover_route == "engine" and engine_keys is None:
            return True
        if engine_keys is None:
            return None
        key = capability_key(self.info.key, offer.get("url"))
        if key is None:
            return None
        return key in engine_keys

    def verify(self, evidence: Any = None) -> dict[str, Any]:
        """Map evidence to the store's standard verification result."""
        verified = False
        if isinstance(evidence, dict):
            verified = evidence.get("result") == "verified" or evidence.get("verified") is True
        elif evidence is True:
            verified = True
        return {
            "result": "verified" if verified else "unverified",
            "method": self.info.verification_method,
        }

    # -- sync --------------------------------------------------------------
    def sync(self, games: list[Any] | None = None) -> dict[str, Any]:
        return {
            "platform": self.info.key,
            "route": self.info.discover_route,
            "count": len(games) if isinstance(games, list) else 0,
        }


class ScanAdapter(_BaseAdapter):
    """Epic/Steam: offers are discovered by the Python fetchers."""

    def discover(self, now: datetime | None = None, timeout: float = 15) -> dict[str, Any]:
        from . import sources

        fetcher: Callable[..., dict[str, Any]] = (
            sources.fetch_epic if self.info.key == "epic" else sources.fetch_steam
        )
        return fetcher(now=now, timeout=timeout)


class EngineAdapter(_BaseAdapter):
    """GOG/IndieGala: the engine's list is authoritative for offers.

    The engine is also the only place that can reach these stores with the
    user's session, so discovery is not repeated by the Python core.
    """

    def discover(self, now: datetime | None = None, timeout: float = 15) -> dict[str, Any]:
        return {
            "source": self.info.key,
            "ok": False,
            "error": "عروض هذا المتجر تجي من المحرك",
            "error_code": "engine_only",
            "offers": [],
            "upcoming": [],
            "count": 0,
            "elapsed_ms": 0,
            "attempts": 0,
            "retries": 0,
            "http_status": None,
            "retry_after_s": None,
        }


_ADAPTERS: dict[str, StoreAdapter] = {
    "epic": ScanAdapter(
        AdapterInfo(
            key="epic",
            label="Epic Games",
            discover_route="scan",
            claim_route="engine",
            verification_method="epic-confirmation",
            allowed_hosts=("store.epicgames.com",),
        )
    ),
    "steam": ScanAdapter(
        AdapterInfo(
            key="steam",
            label="Steam",
            discover_route="scan",
            claim_route="engine",
            verification_method="steam-library",
            allowed_hosts=("store.steampowered.com",),
        )
    ),
    "gog": EngineAdapter(
        AdapterInfo(
            key="gog",
            label="GOG",
            discover_route="engine",
            claim_route="engine",
            verification_method="gog-status",
            allowed_hosts=("www.gog.com", "gog.com"),
        )
    ),
    "indiegala": EngineAdapter(
        AdapterInfo(
            key="indiegala",
            label="IndieGala",
            discover_route="engine",
            claim_route="engine",
            verification_method="indiegala-api",
            allowed_hosts=("freebies.indiegala.com", "www.indiegala.com"),
        )
    ),
}


def adapter(platform: str) -> StoreAdapter:
    try:
        return _ADAPTERS[platform]
    except KeyError as exc:
        raise ValueError("منصة المحرك غير مدعومة") from exc


def capability_key(platform: str, url: object) -> str | None:
    """Return a stable, non-reversible key used to match an offer to the engine.

    Steam uses its app id (DLC and base games have distinct ids). Epic uses the
    product or bundle slug without the locale prefix. Anything else falls back
    to the lower-cased host and path without query or fragment.
    """
    if not isinstance(url, str):
        return None
    try:
        parsed = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() not in {"http", "https"} or not host:
        return None
    path = parsed.path.rstrip("/")
    if not path:
        return None
    if platform == "steam":
        match = re.search(r"/app/(\d+)", path, re.IGNORECASE)
        if match:
            return "app:" + match.group(1)
    if platform == "epic":
        match = re.search(r"/(?:p|bundles)/([^/]+)", path, re.IGNORECASE)
        if match:
            return "p:" + match.group(1).lower()
    return host + ":" + path.lower()


def capability_for(
    platform: str, offer: dict[str, Any], engine_keys: set[str] | None
) -> bool | None:
    """Return True/False/None for an offer using the store's adapter."""
    item = _ADAPTERS.get(platform)
    if item is None:
        return None
    return item.claim_capability(offer, engine_keys)


def adapters() -> list[StoreAdapter]:
    return list(_ADAPTERS.values())


def scan_adapters() -> list[StoreAdapter]:
    """Adapters whose offers the Python core discovers itself."""
    return [item for item in _ADAPTERS.values() if item.info.discover_route == "scan"]


def engine_platforms() -> tuple[str, ...]:
    return tuple(key for key, item in _ADAPTERS.items() if item.info.discover_route == "engine")


def engine_labels() -> dict[str, str]:
    return {
        key: item.info.label
        for key, item in _ADAPTERS.items()
        if item.info.discover_route == "engine"
    }


def engine_allowed_hosts() -> dict[str, set[str]]:
    return {
        key: set(item.info.allowed_hosts)
        for key, item in _ADAPTERS.items()
        if item.info.discover_route == "engine"
    }
