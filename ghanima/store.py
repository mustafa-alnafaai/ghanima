"""Persistent, automatic collection of every discovered free-game offer."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import threading
import urllib.parse
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .claims import (
    CLAIM_ATTEMPT_ID_LIMIT,
    CLAIM_EVENT_LIMIT,
    CLAIM_PENDING_STALE_S,
    CLAIM_PLATFORMS,
    CLAIM_RESULT_STATES,
    CLAIM_VERIFY_RESULTS,
    TERMINAL_CLAIM_STATES,
    claim_retry_delay,
    comparable_title,
    normalize_platform,
    normalize_verification,
    page_identity,
    safe_text,
    valid_attempt_id,
)
from .adapters import (
    capability_for,
    capability_key,
    engine_allowed_hosts,
    engine_labels,
    engine_platforms,
)
from .util import ensure_utc, iso_z, parse_utc, utc_now

LOGGER = logging.getLogger(__name__)

SCHEMA_VERSION = 2
SETTINGS_DEFAULTS: dict[str, Any] = {
    "auto_refresh_minutes": 30,
    "auto_open_new": False,
    "background_mode": True,
    "notify_claims": False,
    "onboarding_dismissed": False,
}
BOOLEAN_SETTINGS = (
    "auto_open_new",
    "background_mode",
    "notify_claims",
    "onboarding_dismissed",
)
ALLOWED_REFRESH_MINUTES = (0, 15, 30, 60, 120)
_CAPABILITY_PLATFORMS = frozenset({"epic", "steam", "gog", "indiegala"})
_CAPABILITY_LIMIT = 2000
# Cross-scan backoff for a failing store fetch (display + Retry-After).
_SCAN_RETRY_BASE_S = 30
_SCAN_RETRY_CAP_S = 900


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _optional_int(value: Any) -> int | None:
    """Non-negative integer or None (negative / invalid values are ignored)."""
    if value is None or isinstance(value, bool):
        return None
    parsed = _as_int(value, -1)
    return parsed if parsed >= 0 else None

_OFFER_FIELDS = (
    "source",
    "source_name",
    "source_id",
    "title",
    "description",
    "url",
    "image",
    "offer_type",
    "type_label",
    "developer",
    "old_price",
    "currency",
    "discount_percent",
    "starts_at",
    "ends_at",
    "fetched_at",
)

# Stores whose offers come from the bundled browser engine rather than from the
# Python HTTP fetchers: the engine has the signed-in session and the claim
# records. They are merged into the same library with engine=True so a normal
# Epic/Steam scan never deactivates them.
_ENGINE_SOURCE_NAMES = engine_labels()
_ENGINE_ALLOWED_HOSTS = engine_allowed_hosts()
_ENGINE_PLATFORMS = engine_platforms()


def _default_state() -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "library": {},
        "upcoming": [],
        "settings": dict(SETTINGS_DEFAULTS),
        "last_scan": None,
        "last_attempt": None,
        "source_status": {},
        "claims": {},
        "events": [],
        "event_seq": 0,
        "engine_capabilities": {},
    }


class Store:
    """Owns the JSON library and serializes all reads/writes with a lock."""

    def __init__(self, data_dir: str | os.PathLike[str]):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "library.json"
        self._lock = threading.RLock()
        self.state = self._load()
        self._normalize()
        # Persist the normalized/migrated form immediately so the on-disk
        # schema and any backfilled legacy claims are durable even before the
        # next scan or claim.
        with self._lock:
            self._save_locked()

    # ------------------------------------------------------------------ loading
    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return _default_state()
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
            if not isinstance(raw, dict):
                raise ValueError("library root is not an object")
            return raw
        except Exception as exc:
            LOGGER.error("Could not read %s (%s); starting a fresh library", self.path, exc)
            try:
                backup = self.path.with_name(
                    f"library.corrupt-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
                )
                os.replace(self.path, backup)
            except OSError:
                pass
            return _default_state()

    def _normalize(self) -> None:
        state = self.state
        # Additive migration: never rewrite a newer schema downwards, but a
        # file from an older version is stamped with the schema we now write.
        state["schema"] = max(SCHEMA_VERSION, _as_int(state.get("schema"), 0))
        state.setdefault("library", {})
        state.setdefault("upcoming", [])
        state.setdefault("last_scan", None)
        state.setdefault("last_attempt", None)
        state.setdefault("source_status", {})
        state.setdefault("claims", {})
        state.setdefault("events", [])
        state.setdefault("event_seq", 0)
        state.setdefault("engine_capabilities", {})
        if not isinstance(state.get("library"), dict):
            state["library"] = {}
        if not isinstance(state.get("upcoming"), list):
            state["upcoming"] = []
        if not isinstance(state.get("source_status"), dict):
            state["source_status"] = {}
        if not isinstance(state.get("claims"), dict):
            state["claims"] = {}
        raw_capabilities = state.get("engine_capabilities")
        capabilities: dict[str, Any] = {}
        if isinstance(raw_capabilities, dict):
            for platform, entry in raw_capabilities.items():
                if platform not in _CAPABILITY_PLATFORMS or not isinstance(entry, dict):
                    continue
                raw_keys = entry.get("keys")
                keys = [
                    key
                    for key in (raw_keys if isinstance(raw_keys, list) else [])
                    if isinstance(key, str) and key and len(key) <= 300
                ][:_CAPABILITY_LIMIT]
                checked_at = entry.get("checked_at")
                capabilities[platform] = {
                    "keys": sorted(set(keys)),
                    "checked_at": checked_at if isinstance(checked_at, str) else None,
                }
        state["engine_capabilities"] = capabilities
        # Event log: keep only well-formed entries with a positive sequence,
        # ordered and capped; the sequence never goes backwards.
        events_by_seq: dict[int, dict[str, Any]] = {}
        raw_events = state.get("events") if isinstance(state.get("events"), list) else []
        for raw_event in raw_events:
            if not isinstance(raw_event, dict):
                continue
            seq = _optional_int(raw_event.get("seq"))
            if not seq:
                continue
            event = dict(raw_event)
            event["seq"] = seq
            for key, limit in (
                ("type", 40),
                ("offer_id", 200),
                ("platform", 40),
                ("title", 200),
                ("state", 20),
                ("code", 64),
                ("message", 300),
                ("attempt_id", 64),
                ("origin", 20),
                ("at", 40),
            ):
                if event.get(key) is not None:
                    event[key] = safe_text(event.get(key), limit)
            events_by_seq[seq] = event
        events = [events_by_seq[key] for key in sorted(events_by_seq)][-CLAIM_EVENT_LIMIT:]
        state["events"] = events
        state["event_seq"] = max(
            [_as_int(state.get("event_seq"), 0), *[event["seq"] for event in events]]
        )
        settings = state.get("settings")
        if not isinstance(settings, dict):
            settings = {}
        merged = dict(SETTINGS_DEFAULTS)
        merged.update({k: v for k, v in settings.items() if k in SETTINGS_DEFAULTS})
        if merged.get("auto_refresh_minutes") not in ALLOWED_REFRESH_MINUTES:
            merged["auto_refresh_minutes"] = SETTINGS_DEFAULTS["auto_refresh_minutes"]
        for key in BOOLEAN_SETTINGS:
            merged[key] = bool(merged.get(key, SETTINGS_DEFAULTS[key]))
        state["settings"] = merged
        for offer in state["library"].values():
            if not isinstance(offer, dict):
                continue
            offer.setdefault("claimed", False)
            offer.setdefault("claimed_at", None)
            offer.setdefault("opened_at", None)
            offer.setdefault("active", False)
            offer.setdefault("first_seen", offer.get("fetched_at"))
            offer.setdefault("last_seen", offer.get("fetched_at"))
            offer.setdefault("ended_at", None)
            offer.setdefault("upcoming", False)
        # Claims ledger. Legacy rows marked claimed (from older versions) are
        # backfilled as "unverified" so they can never be claimed a second time.
        now_iso = iso_z(utc_now())
        claims: dict[str, Any] = {}
        for offer_id, raw_claim in state["claims"].items():
            if not isinstance(offer_id, str) or not offer_id or not isinstance(raw_claim, dict):
                continue
            offer = state["library"].get(offer_id)
            claims[offer_id] = self._normalize_claim(offer_id, raw_claim, offer, now_iso)
        for offer_id, offer in state["library"].items():
            if not isinstance(offer, dict):
                continue
            claim = claims.get(offer_id)
            if claim is None and offer.get("claimed"):
                claim = self._new_claim(offer_id, offer, "legacy", now_iso)
                claim["state"] = "unverified"
                claim["claimed_at"] = offer.get("claimed_at") or now_iso
                claims[offer_id] = claim
            if claim is not None:
                if claim["state"] in TERMINAL_CLAIM_STATES:
                    offer["claimed"] = True
                    offer["claimed_at"] = offer.get("claimed_at") or claim.get("claimed_at") or now_iso
                else:
                    offer["claimed"] = False
                    offer["claimed_at"] = None
        state["claims"] = claims

    # ------------------------------------------------------------------ claim records
    @staticmethod
    def _new_claim(
        offer_id: str, offer: dict[str, Any], origin: str, at: str
    ) -> dict[str, Any]:
        platform = normalize_platform(offer.get("source")) or "unknown"
        return {
            "offer_id": offer_id,
            "platform": platform,
            "title": safe_text(offer.get("title"), 200),
            "link": safe_text(offer.get("url"), 1000),
            "state": "pending",
            "origin": origin,
            "attempts": 0,
            "consecutive_failures": 0,
            "attempt_id": None,
            "attempt_ids": [],
            "last_attempt_at": None,
            "last_result_at": None,
            "last_result_attempt": None,
            "claimed_at": None,
            "verified_at": None,
            "verification": None,
            "last_error": None,
            "next_retry_at": None,
            "fingerprint": None,
            "updated_at": at,
        }

    def _normalize_claim(
        self,
        offer_id: str,
        raw: dict[str, Any],
        offer: dict[str, Any] | None,
        at: str,
    ) -> dict[str, Any]:
        claim = self._new_claim(offer_id, offer or {}, "legacy", at)
        state = safe_text(raw.get("state"), 20).casefold()
        if state not in {
            "pending",
            "claimed",
            "verified",
            "unverified",
            "failed",
            "needs_login",
            "manual",
        }:
            state = "unverified" if (offer or {}).get("claimed") else "failed"
        claim["state"] = state
        for key, limit in (
            ("platform", 40),
            ("title", 200),
            ("link", 1000),
            ("origin", 20),
        ):
            if raw.get(key):
                claim[key] = safe_text(raw.get(key), limit)
        if raw.get("platform"):
            normalized = normalize_platform(raw.get("platform"))
            if normalized:
                claim["platform"] = normalized
        for key, limit in (
            ("attempt_id", 64),
            ("last_result_attempt", 64),
            ("claimed_at", 40),
            ("verified_at", 40),
            ("last_attempt_at", 40),
            ("last_result_at", 40),
            ("next_retry_at", 40),
            ("updated_at", 40),
        ):
            if raw.get(key):
                claim[key] = safe_text(raw.get(key), limit)
        for key in ("attempts", "consecutive_failures"):
            claim[key] = max(0, _as_int(raw.get(key), 0))
        ids = raw.get("attempt_ids")
        if isinstance(ids, list):
            claim["attempt_ids"] = [
                safe_text(item, 64)
                for item in ids
                if isinstance(item, str) and safe_text(item, 64)
            ][-CLAIM_ATTEMPT_ID_LIMIT:]
        claim["verification"] = normalize_verification(raw.get("verification"))
        error = raw.get("last_error")
        if isinstance(error, dict):
            claim["last_error"] = {
                "code": safe_text(error.get("code"), 64) or "claim_failed",
                "message": safe_text(error.get("message"), 300),
                "at": safe_text(error.get("at"), 40) or None,
                "retry_after_s": _optional_int(error.get("retry_after_s")),
            }
        claim["fingerprint"] = safe_text(raw.get("fingerprint"), 300) or None
        if claim["state"] == "verified" and not claim["verification"]:
            claim["verification"] = {
                "result": "verified",
                "method": "unknown",
                "checked_at": claim.get("verified_at") or at,
                "note": None,
            }
        if claim["state"] in ("claimed", "unverified", "manual"):
            claim["verification"] = claim["verification"] or None
        return claim

    def _append_event_locked(
        self,
        event_type: str,
        at: str | datetime,
        *,
        offer_id: str | None = None,
        platform: str | None = None,
        title: str | None = None,
        state: str | None = None,
        code: str | None = None,
        message: str | None = None,
        attempt: int | None = None,
        attempt_id: str | None = None,
        verification: dict[str, Any] | None = None,
        retry_after_s: int | None = None,
        origin: str | None = None,
    ) -> dict[str, Any]:
        at_text = at if isinstance(at, str) else iso_z(at)
        seq = max(_as_int(self.state.get("event_seq"), 0), 0) + 1
        self.state["event_seq"] = seq
        event = {
            "seq": seq,
            "at": at_text,
            "type": event_type,
            "offer_id": offer_id,
            "platform": platform,
            "title": safe_text(title, 200) or None,
            "state": state,
            "code": safe_text(code, 64) or None,
            "message": safe_text(message, 300) or None,
            "attempt": attempt if isinstance(attempt, int) else None,
            "attempt_id": attempt_id,
            "verification": copy.deepcopy(verification) if verification else None,
            "retry_after_s": retry_after_s if isinstance(retry_after_s, int) else None,
            "origin": origin,
        }
        events = self.state.setdefault("events", [])
        events.append(event)
        if len(events) > CLAIM_EVENT_LIMIT:
            del events[: len(events) - CLAIM_EVENT_LIMIT]
        return event

    # ------------------------------------------------------------------ saving
    def _save_locked(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(self.state, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, self.path)

    # ------------------------------------------------------------------ views
    @staticmethod
    def _decorate(offer: dict[str, Any], now: datetime) -> dict[str, Any]:
        item = copy.deepcopy(offer)
        end = parse_utc(item.get("ends_at"))
        expired_by_time = bool(end and end <= now)
        item["expired"] = (not bool(item.get("active"))) or expired_by_time
        item["effective_active"] = bool(item.get("active")) and not item["expired"]
        if item.get("claimed"):
            item["status"] = "claimed"
        elif item["expired"]:
            item["status"] = "ended"
        else:
            item["status"] = "available"
        return item

    def _claimability_locked(self, offer: dict[str, Any]) -> bool | None:
        platform = normalize_platform(offer.get("source"))
        if platform not in _CAPABILITY_PLATFORMS:
            return None
        entry = (self.state.get("engine_capabilities") or {}).get(platform)
        keys: set[str] | None = None
        if isinstance(entry, dict) and isinstance(entry.get("keys"), list):
            keys = {key for key in entry["keys"] if isinstance(key, str)}
        return capability_for(platform, offer, keys)

    def claimability(self, offer_id: str) -> bool | None:
        """Return True/False/None for one offer without exposing raw state."""
        with self._lock:
            record = self.state["library"].get(offer_id)
            if record is None:
                raise KeyError(offer_id)
            return self._claimability_locked(record)

    def update_engine_capabilities(
        self, platform: str, links: list[Any], now: datetime | None = None
    ) -> dict[str, Any]:
        """Record which links the browser engine can currently claim.

        This is capability metadata only; it never creates, edits or removes
        offers. The caller must only send a complete list for a platform that
        the engine has actually produced (see the extension's ``lists`` map).
        """
        if platform not in _CAPABILITY_PLATFORMS:
            raise ValueError("منصة المحرك غير مدعومة")
        if not isinstance(links, list) or len(links) > _CAPABILITY_LIMIT:
            raise ValueError("قائمة عروض المحرك غير صالحة")
        keys: set[str] = set()
        for link in links:
            key = capability_key(platform, link)
            if key:
                keys.add(key)
        at = iso_z(ensure_utc(now))
        with self._lock:
            capabilities = self.state.setdefault("engine_capabilities", {})
            capabilities[platform] = {"keys": sorted(keys), "checked_at": at}
            self._save_locked()
        return {"platform": platform, "count": len(keys), "checked_at": at}

    def snapshot(self, now: datetime | None = None) -> dict[str, Any]:
        """Return a UI-ready copy; never hand live state objects to callers."""
        current = ensure_utc(now)
        with self._lock:
            offers = [self._decorate(item, current) for item in self.state["library"].values()]
            upcoming = copy.deepcopy(self.state["upcoming"])
            for item in upcoming:
                item["status"] = "upcoming"
                start = parse_utc(item.get("starts_at"))
                item["starts_in_seconds"] = (
                    max(0, int((start - current).total_seconds())) if start else None
                )
            status_rank = {"available": 0, "claimed": 1, "ended": 2}

            def sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
                end = parse_utc(item.get("ends_at"))
                return (
                    status_rank.get(item.get("status"), 3),
                    end is None,
                    end.timestamp() if end else 0,
                    str(item.get("title") or "").casefold(),
                )

            offers.sort(key=sort_key)
            upcoming.sort(key=lambda item: item.get("starts_at") or "9999")
            claims = copy.deepcopy(self.state.get("claims") or {})
            capability_sets: dict[str, set[str] | None] = {}
            for platform in _CAPABILITY_PLATFORMS:
                entry = (self.state.get("engine_capabilities") or {}).get(platform)
                capability_sets[platform] = (
                    {key for key in entry.get("keys", []) if isinstance(key, str)}
                    if isinstance(entry, dict) and isinstance(entry.get("keys"), list)
                    else None
                )
            for item in offers:
                claim = claims.get(item.get("id"))
                if claim is not None:
                    item["claim"] = copy.deepcopy(claim)
                platform = normalize_platform(item.get("source"))
                item["claimable"] = (
                    capability_for(platform, item, capability_sets.get(platform))
                    if platform in _CAPABILITY_PLATFORMS
                    else None
                )
            events = copy.deepcopy(self.state.get("events") or [])
            return {
                "schema": SCHEMA_VERSION,
                "offers": offers,
                "upcoming": upcoming,
                "settings": copy.deepcopy(self.state["settings"]),
                "last_scan": self.state.get("last_scan"),
                "last_attempt": self.state.get("last_attempt"),
                "source_status": copy.deepcopy(self.state["source_status"]),
                "claims": claims,
                "events": events,
                "event_seq": _as_int(self.state.get("event_seq"), 0),
                "engine_capabilities": {
                    platform: {
                        "count": len(entry.get("keys") or []),
                        "checked_at": entry.get("checked_at"),
                    }
                    for platform, entry in (self.state.get("engine_capabilities") or {}).items()
                    if isinstance(entry, dict)
                },
                "data_dir": str(self.data_dir),
                "now": iso_z(current),
            }

    def get_offer(self, offer_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self.state["library"].get(offer_id)
            if not item:
                return None
            result = copy.deepcopy(item)
            claim = self.state.get("claims", {}).get(offer_id)
            if claim is not None:
                result["claim"] = copy.deepcopy(claim)
            return result

    def get_settings(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self.state["settings"])

    def active_unclaimed(self, now: datetime | None = None) -> list[dict[str, Any]]:
        current = ensure_utc(now)
        with self._lock:
            decorated = [
                self._decorate(item, current) for item in self.state["library"].values()
            ]
        return [item for item in decorated if item["status"] == "available" and item.get("url")]

    # ------------------------------------------------------------------ mutations
    def apply_scan(self, scan: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
        """Merge a scan result into the collection.

        Failed stores never deactivate their previously known offers. Only a
        successful store response proves that an offer disappeared.
        """
        fetched_at = scan.get("fetched_at") or iso_z(ensure_utc(now))
        sources = scan.get("sources") or {}
        incoming = [item for item in scan.get("offers") or [] if not item.get("upcoming")]
        with self._lock:
            new_ids: list[str] = []
            fetched_ids: set[str] = set()
            for raw in incoming:
                offer_id = str(raw.get("id") or "")
                if not offer_id:
                    continue
                fetched_ids.add(offer_id)
                existing = self.state["library"].get(offer_id)
                if existing is None:
                    record: dict[str, Any] = {
                        "id": offer_id,
                        "first_seen": fetched_at,
                        "claimed": False,
                        "claimed_at": None,
                        "opened_at": None,
                        "active": True,
                        "ended_at": None,
                        "upcoming": False,
                    }
                    new_ids.append(offer_id)
                else:
                    record = copy.deepcopy(existing)
                for field in _OFFER_FIELDS:
                    if field in raw:
                        record[field] = copy.deepcopy(raw.get(field))
                record["id"] = offer_id
                record["active"] = True
                record["ended_at"] = None
                record["upcoming"] = False
                record["last_seen"] = fetched_at
                self.state["library"][offer_id] = record

            # Offers vanish from a store when their promotion ends. Deactivate
            # them only when that same store answered successfully.
            for source, info in sources.items():
                if not isinstance(info, dict) or not info.get("ok"):
                    continue
                for offer_id, record in self.state["library"].items():
                    if (
                        record.get("source") == source
                        and offer_id not in fetched_ids
                        and record.get("active")
                        and not record.get("engine")
                    ):
                        record["active"] = False
                        record["ended_at"] = fetched_at

            # Preserve upcoming offers for any store that failed this scan.
            for source, info in sources.items():
                if isinstance(info, dict) and info.get("ok"):
                    self.state["upcoming"] = [
                        item
                        for item in self.state["upcoming"]
                        if item.get("source") != source
                    ]
            known_upcoming = {
                item.get("id"): item for item in self.state["upcoming"] if item.get("id")
            }
            for item in scan.get("upcoming") or []:
                if (
                    isinstance(item, dict)
                    and item.get("id")
                    and (sources.get(item.get("source")) or {}).get("ok")
                ):
                    known_upcoming[item["id"]] = copy.deepcopy(item)
            self.state["upcoming"] = list(known_upcoming.values())

            for source, info in sources.items():
                if not isinstance(info, dict):
                    continue
                previous = self.state["source_status"].get(source) or {}
                ok = bool(info.get("ok"))
                last_success = (
                    fetched_at
                    if ok
                    else previous.get("last_success")
                    or (previous.get("checked_at") if previous.get("ok") else None)
                )
                consecutive_failures = (
                    0 if ok else max(0, _as_int(previous.get("consecutive_failures"), 0)) + 1
                )
                total_failures = max(0, _as_int(previous.get("total_failures"), 0)) + (
                    0 if ok else 1
                )
                retry_after_s = None if ok else _optional_int(info.get("retry_after_s"))
                next_retry_at = None
                if not ok:
                    delay = min(
                        _SCAN_RETRY_CAP_S,
                        _SCAN_RETRY_BASE_S * (2 ** min(consecutive_failures - 1, 5)),
                    )
                    if retry_after_s:
                        delay = max(delay, min(retry_after_s, 24 * 3600))
                    next_retry_at = iso_z(ensure_utc(now) + timedelta(seconds=delay))
                attempts = _optional_int(info.get("attempts"))
                self.state["source_status"][source] = {
                    "ok": ok,
                    "count": int(info.get("count") or 0) if ok else 0,
                    "error": None if ok else (info.get("error") or "تعذر الاتصال بالمتجر"),
                    "elapsed_ms": int(info.get("elapsed_ms") or 0),
                    "checked_at": fetched_at,
                    "last_success": last_success,
                    "consecutive_failures": consecutive_failures,
                    "total_failures": total_failures,
                    "last_failure_at": fetched_at if not ok else previous.get("last_failure_at"),
                    "attempts": attempts if attempts and attempts > 0 else 1,
                    "retries": _optional_int(info.get("retries")) or 0,
                    "error_code": None
                    if ok
                    else (safe_text(info.get("error_code"), 40) or "unknown_error"),
                    "http_status": None if ok else _optional_int(info.get("http_status")),
                    "retry_after_s": retry_after_s,
                    "next_retry_at": next_retry_at,
                }

            any_ok = any(
                isinstance(info, dict) and bool(info.get("ok"))
                for info in sources.values()
            )
            self.state["last_attempt"] = fetched_at
            if any_ok:
                self.state["last_scan"] = fetched_at
            self._save_locked()
            return {"new_ids": new_ids, "new_count": len(new_ids), "any_ok": any_ok}

    def sync_engine_offers(
        self, platform: str, games: list[Any], now: datetime | None = None
    ) -> dict[str, Any]:
        """Merge the browser engine's current list for GOG/IndieGala.

        Only known https store hosts are accepted. Records are deactivated when
        the engine's list no longer contains them; the engine is authoritative
        for these two stores.
        """
        if platform not in _ENGINE_PLATFORMS:
            raise ValueError("منصة المحرك غير مدعومة")
        if not isinstance(games, list):
            raise ValueError("قائمة عروض المحرك غير صالحة")
        fetched_at = iso_z(ensure_utc(now))
        allowed = _ENGINE_ALLOWED_HOSTS[platform]
        with self._lock:
            seen: set[str] = set()
            new_ids: list[str] = []
            for raw in games[:500]:
                if not isinstance(raw, dict):
                    continue
                title = str(raw.get("title") or "").strip()[:200]
                url = str(raw.get("link") or raw.get("url") or "").strip()
                if not title or not url:
                    continue
                try:
                    parsed = urllib.parse.urlsplit(url)
                except ValueError:
                    continue
                if parsed.scheme != "https" or (parsed.hostname or "").lower() not in allowed:
                    continue
                digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
                offer_id = f"{platform}:{digest}"
                if offer_id in seen:
                    continue
                seen.add(offer_id)
                existing = self.state["library"].get(offer_id)
                if existing is None:
                    record: dict[str, Any] = {
                        "id": offer_id,
                        "first_seen": fetched_at,
                        "claimed": False,
                        "claimed_at": None,
                        "opened_at": None,
                        "ended_at": None,
                        "upcoming": False,
                    }
                    new_ids.append(offer_id)
                else:
                    record = copy.deepcopy(existing)
                image = raw.get("img") if isinstance(raw.get("img"), str) else raw.get("image")
                image = (
                    image
                    if isinstance(image, str) and image.startswith("https://") and len(image) <= 1000
                    else ""
                )
                description = raw.get("description")
                description = description.strip()[:500] if isinstance(description, str) else ""
                ends_at = None
                raw_end = raw.get("endDate") or raw.get("ends_at") or raw.get("end_date")
                if isinstance(raw_end, str):
                    parsed_end = parse_utc(raw_end)
                    if parsed_end is not None:
                        ends_at = iso_z(parsed_end)
                if isinstance(raw.get("claimed"), bool):
                    self._apply_engine_claim_locked(record, bool(raw["claimed"]), fetched_at)
                record.update(
                    {
                        "source": platform,
                        "source_name": _ENGINE_SOURCE_NAMES[platform],
                        "source_id": digest,
                        "title": title,
                        "description": description,
                        "url": url,
                        "image": image,
                        "offer_type": "game",
                        "type_label": "لعبة",
                        "discount_percent": 100,
                        "ends_at": ends_at,
                        "fetched_at": fetched_at,
                        "active": True,
                        "ended_at": None,
                        "upcoming": False,
                        "engine": True,
                        "last_seen": fetched_at,
                    }
                )
                self.state["library"][offer_id] = record
            for offer_id, record in self.state["library"].items():
                if (
                    record.get("source") == platform
                    and record.get("engine")
                    and record.get("active")
                    and offer_id not in seen
                ):
                    record["active"] = False
                    record["ended_at"] = fetched_at
            previous_status = self.state["source_status"].get(platform) or {}
            self.state["source_status"][platform] = {
                "ok": True,
                "count": len(seen),
                "error": None,
                "elapsed_ms": 0,
                "checked_at": fetched_at,
                "last_success": fetched_at,
                "consecutive_failures": 0,
                "total_failures": max(0, _as_int(previous_status.get("total_failures"), 0)),
                "last_failure_at": previous_status.get("last_failure_at"),
                "attempts": 1,
                "retries": 0,
                "error_code": None,
                "http_status": None,
                "retry_after_s": None,
                "next_retry_at": None,
            }
            self._save_locked()
            return {"new_ids": new_ids, "new_count": len(new_ids), "count": len(seen)}

    def _apply_engine_claim_locked(
        self, record: dict[str, Any], claimed: bool, at: str
    ) -> None:
        """Merge the engine's claimed mark for GOG/IndieGala without losing the ledger.

        A terminal ledger entry always wins over a ``claimed: false`` from the
        engine list (a verified game never becomes claimable again). A
        ``claimed: true`` mark we have no ledger entry for is an ownership
        signal, not proof, so it becomes an ``unverified`` claim.
        """
        offer_id = record["id"]
        claim = self.state["claims"].get(offer_id)
        if claimed:
            if claim is not None and claim.get("state") in TERMINAL_CLAIM_STATES:
                record["claimed"] = True
                record["claimed_at"] = record.get("claimed_at") or claim.get("claimed_at") or at
                return
            if claim is None:
                claim = self._new_claim(offer_id, record, "engine", at)
                self.state["claims"][offer_id] = claim
            verification = {
                "result": "unverified",
                "method": "engine-list",
                "checked_at": at,
                "note": None,
            }
            claim.update(
                {
                    "state": "unverified",
                    "origin": "engine",
                    "verification": verification,
                    "verified_at": None,
                    "claimed_at": claim.get("claimed_at") or at,
                    "last_result_at": at,
                    "last_error": None,
                    "next_retry_at": None,
                    "consecutive_failures": 0,
                    "updated_at": at,
                }
            )
            record["claimed"] = True
            record["claimed_at"] = record.get("claimed_at") or claim["claimed_at"]
            self._append_event_locked(
                "claim_imported",
                at,
                offer_id=offer_id,
                platform=claim.get("platform"),
                title=claim.get("title"),
                state="unverified",
                code="engine_list",
                verification=verification,
                origin="engine",
            )
            return
        if claim is None or claim.get("state") not in TERMINAL_CLAIM_STATES:
            record["claimed"] = False
            record["claimed_at"] = None
        else:
            record["claimed"] = True
            record["claimed_at"] = record.get("claimed_at") or claim.get("claimed_at")

    def set_claimed(
        self, offer_id: str, claimed: bool, now: datetime | None = None
    ) -> dict[str, Any]:
        """Manual claim mark from the dashboard.

        Marking a game keeps its ledger entry (upgrading it to the explicit
        ``manual`` state unless it is already terminal). Unmarking removes the
        ledger entry so the game can be claimed again, and logs why.
        """
        current = ensure_utc(now)
        at = iso_z(current)
        with self._lock:
            record = self.state["library"].get(offer_id)
            if record is None:
                raise KeyError(offer_id)
            claim = self.state["claims"].get(offer_id)
            if claimed:
                record["claimed"] = True
                record["claimed_at"] = record.get("claimed_at") or at
                if claim is None:
                    claim = self._new_claim(offer_id, record, "manual", at)
                    self.state["claims"][offer_id] = claim
                if claim.get("state") not in TERMINAL_CLAIM_STATES:
                    claim["state"] = "manual"
                    claim["claimed_at"] = at
                    claim["last_error"] = None
                    claim["next_retry_at"] = None
                    claim["consecutive_failures"] = 0
                claim["updated_at"] = at
                self._append_event_locked(
                    "manual_claimed",
                    at,
                    offer_id=offer_id,
                    platform=claim.get("platform"),
                    title=claim.get("title"),
                    state=claim.get("state"),
                    origin="manual",
                )
            else:
                previous_state = claim.get("state") if claim else None
                record["claimed"] = False
                record["claimed_at"] = None
                if claim is not None:
                    del self.state["claims"][offer_id]
                self._append_event_locked(
                    "manual_unmarked",
                    at,
                    offer_id=offer_id,
                    platform=(claim or {}).get("platform") or normalize_platform(record.get("source")),
                    title=(claim or {}).get("title") or record.get("title"),
                    state=previous_state,
                    origin="manual",
                )
            self._save_locked()
            return copy.deepcopy(record)

    # ------------------------------------------------------------------ claim ledger API
    def claim_attempt(
        self, offer_id: str, attempt_id: str | None = None, now: datetime | None = None
    ) -> dict[str, Any]:
        """Register (or reject) the start of one claim attempt.

        Idempotent on ``attempt_id``: replaying the same start does not count a
        second attempt. Terminal claims are never retried; a failed claim must
        wait for its backoff; a stale pending attempt may be retried.
        """
        current = ensure_utc(now)
        at = iso_z(current)
        clean_attempt = valid_attempt_id(attempt_id)
        with self._lock:
            offer = self.state["library"].get(offer_id)
            if offer is None:
                raise KeyError(offer_id)
            claim = self.state["claims"].get(offer_id)

            def denied(reason: str, retry_after_s: int | None = None) -> dict[str, Any]:
                return {
                    "allowed": False,
                    "duplicate": False,
                    "reason": reason,
                    "retry_after_s": retry_after_s,
                    "claim": copy.deepcopy(claim),
                }

            if claim is not None:
                existing_state = claim.get("state")
                if existing_state in TERMINAL_CLAIM_STATES:
                    reason = "verified" if existing_state == "verified" else "already_claimed"
                    return denied(reason)
                if clean_attempt and clean_attempt in (claim.get("attempt_ids") or []):
                    if existing_state == "pending" and claim.get("attempt_id") == clean_attempt:
                        return {
                            "allowed": True,
                            "duplicate": True,
                            "reason": None,
                            "retry_after_s": None,
                            "claim": copy.deepcopy(claim),
                        }
                    return denied("already_attempted")
                if existing_state == "pending":
                    started = parse_utc(claim.get("last_attempt_at"))
                    if started is not None:
                        age = (current - started).total_seconds()
                        if age < CLAIM_PENDING_STALE_S:
                            return denied("in_progress", int(CLAIM_PENDING_STALE_S - age))
                    # A stale pending attempt is abandoned: fall through to retry.
                if existing_state == "failed":
                    due = parse_utc(claim.get("next_retry_at"))
                    if due is not None and current < due:
                        return denied("retry_wait", int((due - current).total_seconds() + 0.999))
            end = parse_utc(offer.get("ends_at"))
            if not offer.get("active") or (end is not None and end <= current):
                return denied("offer_ended")
            if self._claimability_locked(offer) is False:
                return denied("unsupported_offer")

            if claim is None:
                claim = self._new_claim(offer_id, offer, "dashboard", at)
                self.state["claims"][offer_id] = claim
            new_attempt = clean_attempt or uuid.uuid4().hex
            ids = list(claim.get("attempt_ids") or [])
            if new_attempt not in ids:
                ids.append(new_attempt)
            claim.update(
                {
                    "state": "pending",
                    "origin": "dashboard",
                    "attempts": max(0, _as_int(claim.get("attempts"), 0)) + 1,
                    "attempt_id": new_attempt,
                    "attempt_ids": ids[-CLAIM_ATTEMPT_ID_LIMIT:],
                    "last_attempt_at": at,
                    "next_retry_at": None,
                    "last_error": None,
                    "updated_at": at,
                }
            )
            offer["claimed"] = False
            offer["claimed_at"] = None
            self._append_event_locked(
                "claim_requested",
                at,
                offer_id=offer_id,
                platform=claim.get("platform"),
                title=claim.get("title"),
                state="pending",
                attempt=claim["attempts"],
                attempt_id=new_attempt,
                origin="dashboard",
            )
            self._save_locked()
            return {
                "allowed": True,
                "duplicate": False,
                "reason": None,
                "retry_after_s": None,
                "claim": copy.deepcopy(claim),
            }

    def claim_result(
        self,
        offer_id: str,
        state: str,
        *,
        attempt_id: str | None = None,
        code: str | None = None,
        message: str | None = None,
        verification: Any = None,
        claimed_at: str | None = None,
        retry_after_s: Any = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Record the outcome of a claim attempt (idempotent and monotonic).

        ``verified`` can never be downgraded. ``claimed``/``unverified``/
        ``manual`` may only be upgraded to ``verified`` (or ``claimed`` to
        ``unverified``). Repeated identical results are no-ops.
        """
        target = safe_text(state, 20).casefold()
        if target not in CLAIM_RESULT_STATES:
            raise ValueError("حالة الاستلام غير صالحة")
        clean_attempt = valid_attempt_id(attempt_id)
        current = ensure_utc(now)
        at = iso_z(current)
        retry_after = _optional_int(retry_after_s)
        normalized_verification = normalize_verification(verification, at)
        if target == "verified":
            if (
                normalized_verification is None
                or normalized_verification.get("result") != "verified"
            ):
                raise ValueError("طريقة التحقق مطلوبة لتأكيد الاستلام")
        elif target == "unverified":
            note = None
            method = "engine-report"
            if normalized_verification is not None:
                method = str(normalized_verification.get("method") or method)
                note = normalized_verification.get("note")
            elif isinstance(verification, dict):
                method = safe_text(verification.get("method"), 60) or method
                note = safe_text(verification.get("note"), 200) or None
            normalized_verification = {
                "result": "unverified",
                "method": method,
                "checked_at": at,
                "note": note,
            }
        with self._lock:
            offer = self.state["library"].get(offer_id)
            if offer is None:
                raise KeyError(offer_id)
            claim = self.state["claims"].get(offer_id)
            existing = claim.get("state") if claim else None
            if claim is None:
                claim = self._new_claim(offer_id, offer, "dashboard", at)
                self.state["claims"][offer_id] = claim

            def result(applied: bool, reason: str | None = None, duplicate: bool = False) -> dict[str, Any]:
                return {
                    "applied": applied,
                    "duplicate": duplicate,
                    "reason": reason,
                    "claim": copy.deepcopy(claim),
                }

            if existing is not None and clean_attempt and claim.get("attempt_id") and claim.get("attempt_id") != clean_attempt and existing == "pending":
                return result(False, "stale_attempt")
            if existing == target:
                return result(False, "duplicate", duplicate=True)
            if existing in TERMINAL_CLAIM_STATES:
                upgrades = {
                    "claimed": {"verified", "unverified"},
                    "unverified": {"verified"},
                    "manual": {"verified", "unverified", "claimed"},
                    "verified": set(),
                }
                if target not in upgrades.get(existing, set()):
                    return result(False, "protected")

            error_code = safe_text(code, 64) or None
            error_message = safe_text(message, 300)
            parsed_claimed: datetime | None = None
            if claimed_at:
                parsed_claimed = parse_utc(safe_text(claimed_at, 40))

            if target in ("claimed", "verified", "unverified"):
                claimed_at_iso = (
                    (iso_z(parsed_claimed) if parsed_claimed else None)
                    or claim.get("claimed_at")
                    or offer.get("claimed_at")
                    or at
                )
                claim.update(
                    {
                        "state": target,
                        "claimed_at": claimed_at_iso,
                        "last_error": None,
                        "next_retry_at": None,
                        "consecutive_failures": 0,
                        "last_result_at": at,
                        "last_result_attempt": clean_attempt,
                        "updated_at": at,
                    }
                )
                if target == "verified":
                    claim["verification"] = normalized_verification
                    claim["verified_at"] = normalized_verification.get("checked_at") or at
                elif target == "unverified":
                    claim["verification"] = normalized_verification
                    claim["verified_at"] = None
                else:
                    claim["verification"] = None
                    claim["verified_at"] = None
                offer["claimed"] = True
                offer["claimed_at"] = claimed_at_iso
                event_type = f"claim_{target}"
                attempt_number = claim.get("attempts") if claim.get("attempts") else None
                self._append_event_locked(
                    event_type,
                    at,
                    offer_id=offer_id,
                    platform=claim.get("platform"),
                    title=claim.get("title"),
                    state=target,
                    code=error_code,
                    message=error_message,
                    attempt=attempt_number,
                    attempt_id=clean_attempt,
                    verification=claim.get("verification"),
                    origin=claim.get("origin"),
                )
            else:
                failures = max(0, _as_int(claim.get("consecutive_failures"), 0)) + 1
                if target == "needs_login":
                    error_code = error_code or "needs_login"
                    delay = None
                else:
                    error_code = error_code or "claim_failed"
                    delay = claim_retry_delay(claim.get("platform") or "", failures, retry_after)
                claim.update(
                    {
                        "state": target,
                        "claimed_at": None,
                        "verified_at": None,
                        "verification": None,
                        "consecutive_failures": failures,
                        "last_error": {
                            "code": error_code,
                            "message": error_message,
                            "at": at,
                            "retry_after_s": retry_after if retry_after is not None else None,
                        },
                        "next_retry_at": iso_z(current + timedelta(seconds=delay)) if delay else None,
                        "last_result_at": at,
                        "last_result_attempt": clean_attempt,
                        "updated_at": at,
                    }
                )
                offer["claimed"] = False
                offer["claimed_at"] = None
                self._append_event_locked(
                    "claim_failed" if target == "failed" else "claim_needs_login",
                    at,
                    offer_id=offer_id,
                    platform=claim.get("platform"),
                    title=claim.get("title"),
                    state=target,
                    code=error_code,
                    message=error_message,
                    attempt=claim.get("attempts") if claim.get("attempts") else None,
                    attempt_id=clean_attempt,
                    retry_after_s=delay,
                    origin=claim.get("origin"),
                )
            self._save_locked()
            return result(True)

    def verify_claim(
        self,
        offer_id: str,
        result: str,
        method: str,
        *,
        checked_at: str | None = None,
        note: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Record an independent verification check for a claim.

        ``verified`` upgrades any existing claim (or records a verified claim
        when the store confirms ownership with no prior ledger entry).
        ``unverified`` only annotates a claim that was already recorded; it
        never turns a failed or pending claim into a terminal one.
        """
        verdict = safe_text(result, 20).casefold()
        if verdict not in CLAIM_VERIFY_RESULTS:
            raise ValueError("نتيجة التحقق غير صالحة")
        clean_method = safe_text(method, 60)
        if not clean_method:
            raise ValueError("طريقة التحقق غير صالحة")
        current = ensure_utc(now)
        at = iso_z(current)
        parsed_checked = parse_utc(safe_text(checked_at, 40)) if checked_at else None
        checked = iso_z(parsed_checked) if parsed_checked else at
        verification = {
            "result": verdict,
            "method": clean_method,
            "checked_at": checked,
            "note": safe_text(note, 200) or None,
        }
        with self._lock:
            offer = self.state["library"].get(offer_id)
            if offer is None:
                raise KeyError(offer_id)
            claim = self.state["claims"].get(offer_id)

            def outcome(applied: bool, reason: str | None = None) -> dict[str, Any]:
                return {"applied": applied, "reason": reason, "claim": copy.deepcopy(claim)}

            if claim is None:
                if verdict == "unverified":
                    return outcome(False, "no_claim")
                claim = self._new_claim(offer_id, offer, "verify", at)
                claim["state"] = "verified"
                claim["verification"] = verification
                claim["verified_at"] = checked
                claim["claimed_at"] = at
                claim["last_result_at"] = at
                claim["updated_at"] = at
                self.state["claims"][offer_id] = claim
                offer["claimed"] = True
                offer["claimed_at"] = offer.get("claimed_at") or at
                self._append_event_locked(
                    "claim_verified",
                    at,
                    offer_id=offer_id,
                    platform=claim.get("platform"),
                    title=claim.get("title"),
                    state="verified",
                    verification=verification,
                    origin="verify",
                )
                self._save_locked()
                return outcome(True)
            existing = claim.get("state")
            if verdict == "verified":
                if existing == "verified":
                    return outcome(False, "duplicate")
                claim.update(
                    {
                        "state": "verified",
                        "verification": verification,
                        "verified_at": checked,
                        "claimed_at": claim.get("claimed_at") or at,
                        "last_result_at": at,
                        "last_error": None,
                        "next_retry_at": None,
                        "consecutive_failures": 0,
                        "updated_at": at,
                    }
                )
                if offer is not None:
                    offer["claimed"] = True
                    offer["claimed_at"] = offer.get("claimed_at") or claim["claimed_at"]
                self._append_event_locked(
                    "claim_verified",
                    at,
                    offer_id=offer_id,
                    platform=claim.get("platform"),
                    title=claim.get("title"),
                    state="verified",
                    verification=verification,
                    origin="verify",
                )
                self._save_locked()
                return outcome(True)
            # unverified verdict
            if existing in ("claimed", "unverified", "manual"):
                if existing == "unverified" and claim.get("verification") == verification:
                    return outcome(False, "duplicate")
                claim.update(
                    {
                        "state": "unverified",
                        "verification": verification,
                        "verified_at": None,
                        "last_result_at": at,
                        "updated_at": at,
                    }
                )
                self._append_event_locked(
                    "claim_unverified",
                    at,
                    offer_id=offer_id,
                    platform=claim.get("platform"),
                    title=claim.get("title"),
                    state="unverified",
                    verification=verification,
                    origin="verify",
                )
                self._save_locked()
                return outcome(True)
            return outcome(False, "not_claimed")

    def import_claims(
        self, records: list[Any], now: datetime | None = None
    ) -> dict[str, Any]:
        """Import the engine's claim history into the ledger.

        Records are matched to library offers by normalized store page first
        and by platform + title second. History that matches no current offer
        is still kept (as an ``engine:<platform>:<hash>`` claim) so the
        Activity page can show old claims. Engine history proves the claim was
        accepted, not that the game is in the account: records without a
        store verification are stored as ``unverified``.
        """
        if not isinstance(records, list):
            raise ValueError("قائمة الاستلامات غير صالحة")
        current = ensure_utc(now)
        at = iso_z(current)
        with self._lock:
            identity_index: dict[tuple[str, str], str] = {}
            title_index: dict[tuple[str, str], str] = {}
            for oid, offer in self.state["library"].items():
                platform = normalize_platform(offer.get("source"))
                identity = page_identity(offer.get("url"))
                if platform and identity:
                    identity_index.setdefault((platform, identity), oid)
                title_key = comparable_title(offer.get("title"))
                if platform and title_key:
                    title_index.setdefault((platform, title_key), oid)

            imported = updated = unchanged = rejected = 0
            for raw in records[:200]:
                if not isinstance(raw, dict):
                    rejected += 1
                    continue
                platform = normalize_platform(raw.get("platform"))
                title = safe_text(raw.get("title"), 200)
                if platform not in CLAIM_PLATFORMS or not title:
                    rejected += 1
                    continue
                link = safe_text(raw.get("link"), 1000)
                if link and not link.startswith(("https://", "http://")):
                    link = ""
                claimed_at_raw = parse_utc(
                    safe_text(raw.get("claimedAt") or raw.get("claimed_at"), 40)
                )
                claimed_at = iso_z(claimed_at_raw) if claimed_at_raw else at
                identity = page_identity(link) if link else None
                matched_id = identity_index.get((platform, identity)) if identity else None
                if matched_id is None:
                    matched_id = title_index.get((platform, comparable_title(title)))
                offer_id = matched_id or (
                    f"engine:{platform}:"
                    + hashlib.sha1(
                        (link or f"{title}|{claimed_at}").encode("utf-8")
                    ).hexdigest()[:12]
                )
                verification = normalize_verification(
                    raw.get("verification"), claimed_at
                )
                if verification is None:
                    verification = {
                        "result": "unverified",
                        "method": "engine-history",
                        "checked_at": claimed_at,
                        "note": None,
                    }
                elif not verification.get("checked_at"):
                    verification["checked_at"] = claimed_at
                target_state = (
                    "verified" if verification.get("result") == "verified" else "unverified"
                )
                fingerprint = "|".join(
                    [
                        platform,
                        safe_text(raw.get("store"), 80).casefold(),
                        comparable_title(title),
                        claimed_at,
                    ]
                )
                claim = self.state["claims"].get(offer_id)
                offer = self.state["library"].get(offer_id)
                if claim is not None:
                    existing = claim.get("state")
                    if existing == "verified":
                        unchanged += 1
                        continue
                    if claim.get("fingerprint") == fingerprint and not (
                        target_state == "verified"
                        and existing in ("claimed", "unverified", "manual")
                    ):
                        unchanged += 1
                        continue
                    if existing in ("claimed", "unverified", "manual") and target_state != "verified":
                        # Already known as claimed; nothing new to merge.
                        claim["fingerprint"] = claim.get("fingerprint") or fingerprint
                        unchanged += 1
                        continue
                    previous_terminal = existing in TERMINAL_CLAIM_STATES
                    claim.update(
                        {
                            "state": target_state,
                            "verification": verification,
                            "verified_at": verification.get("checked_at")
                            if target_state == "verified"
                            else None,
                            "claimed_at": claim.get("claimed_at") or claimed_at,
                            "last_result_at": claimed_at,
                            "last_error": None,
                            "next_retry_at": None,
                            "consecutive_failures": 0,
                            "fingerprint": fingerprint,
                            "origin": "engine" if not previous_terminal else claim.get("origin"),
                            "updated_at": at,
                        }
                    )
                    if offer is not None:
                        offer["claimed"] = True
                        offer["claimed_at"] = offer.get("claimed_at") or claim["claimed_at"]
                    self._append_event_locked(
                        "claim_imported",
                        at,
                        offer_id=offer_id,
                        platform=claim.get("platform") or platform,
                        title=claim.get("title") or title,
                        state=target_state,
                        verification=verification,
                        origin="engine",
                    )
                    updated += 1
                    continue
                if offer is not None:
                    claim = self._new_claim(offer_id, offer, "engine", at)
                else:
                    claim = self._new_claim(
                        offer_id,
                        {"title": title, "url": link, "source": platform},
                        "engine",
                        at,
                    )
                claim.update(
                    {
                        "state": target_state,
                        "origin": "engine",
                        "verification": verification,
                        "verified_at": verification.get("checked_at")
                        if target_state == "verified"
                        else None,
                        "claimed_at": claimed_at,
                        "last_result_at": claimed_at,
                        "fingerprint": fingerprint,
                        "updated_at": at,
                    }
                )
                self.state["claims"][offer_id] = claim
                if offer is not None:
                    offer["claimed"] = True
                    offer["claimed_at"] = offer.get("claimed_at") or claimed_at
                self._append_event_locked(
                    "claim_imported",
                    at,
                    offer_id=offer_id,
                    platform=claim.get("platform") or platform,
                    title=claim.get("title") or title,
                    state=target_state,
                    verification=verification,
                    origin="engine",
                )
                imported += 1
            self._save_locked()
            return {
                "imported": imported,
                "updated": updated,
                "unchanged": unchanged,
                "rejected": rejected,
                "event_seq": _as_int(self.state.get("event_seq"), 0),
            }

    def mark_opened(self, offer_id: str, now: datetime | None = None) -> dict[str, Any]:
        with self._lock:
            record = self.state["library"].get(offer_id)
            if record is None:
                raise KeyError(offer_id)
            record["opened_at"] = iso_z(ensure_utc(now))
            self._save_locked()
            return copy.deepcopy(record)

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise ValueError("صيغة الإعدادات غير صحيحة")
        with self._lock:
            settings = copy.deepcopy(self.state["settings"])
            if "auto_refresh_minutes" in patch:
                try:
                    minutes = int(patch["auto_refresh_minutes"])
                except (TypeError, ValueError) as exc:
                    raise ValueError("قيمة التحديث التلقائي غير صالحة") from exc
                if minutes not in ALLOWED_REFRESH_MINUTES:
                    raise ValueError("قيمة التحديث التلقائي غير صالحة")
                settings["auto_refresh_minutes"] = minutes
            if "auto_open_new" in patch:
                value = patch["auto_open_new"]
                if not isinstance(value, bool):
                    raise ValueError("قيمة فتح العروض الجديدة غير صالحة")
                settings["auto_open_new"] = value
            for key in BOOLEAN_SETTINGS:
                if key == "auto_open_new" or key not in patch:
                    continue
                value = patch[key]
                if not isinstance(value, bool):
                    raise ValueError("قيمة الإعداد غير صالحة")
                settings[key] = value
            self.state["settings"] = settings
            self._save_locked()
            return copy.deepcopy(settings)
