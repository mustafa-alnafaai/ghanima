"""Persistent, automatic collection of every discovered free-game offer."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa S.AL-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import threading
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any

from .util import ensure_utc, iso_z, parse_utc

LOGGER = logging.getLogger(__name__)

SCHEMA_VERSION = 1
SETTINGS_DEFAULTS: dict[str, Any] = {
    "auto_refresh_minutes": 30,
    "auto_open_new": False,
}
ALLOWED_REFRESH_MINUTES = (0, 15, 30, 60, 120)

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
_ENGINE_SOURCE_NAMES = {"gog": "GOG", "indiegala": "IndieGala"}
_ENGINE_ALLOWED_HOSTS = {
    "gog": {"www.gog.com", "gog.com"},
    "indiegala": {"freebies.indiegala.com", "www.indiegala.com"},
}


def _default_state() -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "library": {},
        "upcoming": [],
        "settings": dict(SETTINGS_DEFAULTS),
        "last_scan": None,
        "last_attempt": None,
        "source_status": {},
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
        state.setdefault("schema", SCHEMA_VERSION)
        state.setdefault("library", {})
        state.setdefault("upcoming", [])
        state.setdefault("last_scan", None)
        state.setdefault("last_attempt", None)
        state.setdefault("source_status", {})
        if not isinstance(state.get("library"), dict):
            state["library"] = {}
        if not isinstance(state.get("upcoming"), list):
            state["upcoming"] = []
        if not isinstance(state.get("source_status"), dict):
            state["source_status"] = {}
        settings = state.get("settings")
        if not isinstance(settings, dict):
            settings = {}
        merged = dict(SETTINGS_DEFAULTS)
        merged.update({k: v for k, v in settings.items() if k in SETTINGS_DEFAULTS})
        if merged.get("auto_refresh_minutes") not in ALLOWED_REFRESH_MINUTES:
            merged["auto_refresh_minutes"] = SETTINGS_DEFAULTS["auto_refresh_minutes"]
        merged["auto_open_new"] = bool(merged.get("auto_open_new", False))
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
            return {
                "schema": SCHEMA_VERSION,
                "offers": offers,
                "upcoming": upcoming,
                "settings": copy.deepcopy(self.state["settings"]),
                "last_scan": self.state.get("last_scan"),
                "last_attempt": self.state.get("last_attempt"),
                "source_status": copy.deepcopy(self.state["source_status"]),
                "data_dir": str(self.data_dir),
                "now": iso_z(current),
            }

    def get_offer(self, offer_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self.state["library"].get(offer_id)
            return copy.deepcopy(item) if item else None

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
                self.state["source_status"][source] = {
                    "ok": ok,
                    "count": int(info.get("count") or 0) if ok else 0,
                    "error": None if ok else (info.get("error") or "تعذر الاتصال بالمتجر"),
                    "elapsed_ms": int(info.get("elapsed_ms") or 0),
                    "checked_at": fetched_at,
                    "last_success": last_success,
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
        if platform not in _ENGINE_SOURCE_NAMES:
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
                    record["claimed"] = bool(raw["claimed"])
                    if raw["claimed"]:
                        record["claimed_at"] = record.get("claimed_at") or fetched_at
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
            self.state["source_status"][platform] = {
                "ok": True,
                "count": len(seen),
                "error": None,
                "elapsed_ms": 0,
                "checked_at": fetched_at,
                "last_success": fetched_at,
            }
            self._save_locked()
            return {"new_ids": new_ids, "new_count": len(new_ids), "count": len(seen)}

    def set_claimed(
        self, offer_id: str, claimed: bool, now: datetime | None = None
    ) -> dict[str, Any]:
        with self._lock:
            record = self.state["library"].get(offer_id)
            if record is None:
                raise KeyError(offer_id)
            record["claimed"] = bool(claimed)
            record["claimed_at"] = iso_z(ensure_utc(now)) if claimed else None
            self._save_locked()
            return copy.deepcopy(record)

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
            self.state["settings"] = settings
            self._save_locked()
            return copy.deepcopy(settings)
