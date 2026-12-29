"""Application service layer shared by the HTTP UI and tests."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import logging
import os
import platform as platform_module
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .sources import fetch_all
from .store import Store
from .updates import fetch_latest_release, update_result
from .util import iso_z, utc_now

LOGGER = logging.getLogger(__name__)

_ALLOWED_STORE_HOSTS = {"store.epicgames.com", "store.steampowered.com"}
_MAX_AUTO_OPEN = 6
_MAX_OPEN_ALL = 12


class Controller:
    def __init__(
        self,
        store: Store,
        fetcher: Callable[[], dict[str, Any]] | None = None,
        opener: Callable[[str], bool] | None = None,
        block_external: bool = False,
        release_fetcher: Callable[[], dict[str, Any]] | None = None,
        current_version: str | None = None,
    ):
        self.store = store
        self._fetcher = fetcher or fetch_all
        self._opener = opener or self._default_opener
        self._block_external = block_external
        self._release_fetcher = release_fetcher
        self._current_version = current_version or __version__
        self._refresh_lock = threading.Lock()
        self._update_lock = threading.Lock()
        self._update_cache: dict[str, Any] | None = None
        self._update_cached_at = 0.0

    @staticmethod
    def _default_opener(url: str) -> bool:
        try:
            return bool(webbrowser.open(url, new=2, autoraise=True))
        except Exception:
            LOGGER.exception("Could not open browser for %s", url)
            return False

    @staticmethod
    def _is_allowed_url(url: Any) -> bool:
        if not isinstance(url, str):
            return False
        parsed = urllib.parse.urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname in _ALLOWED_STORE_HOSTS
            and parsed.username is None
        )

    def _open_url(self, url: Any) -> bool:
        if not self._is_allowed_url(url):
            LOGGER.warning("Refused to open non-store URL: %r", url)
            return False
        if self._block_external:
            LOGGER.info("External open blocked by test mode: %s", url)
            return True
        try:
            return bool(self._opener(url))
        except Exception:
            LOGGER.exception("Opener failed for %s", url)
            return False

    def state(self, now: Any = None) -> dict[str, Any]:
        return self.store.snapshot(now=now)

    def refresh(self) -> dict[str, Any]:
        """Scan both stores, auto-collect into the library, and optionally open new offers."""
        with self._refresh_lock:
            scan = self._fetcher()
            merge = self.store.apply_scan(scan)
            auto_opened: list[str] = []
            settings = self.store.get_settings()
            if settings.get("auto_open_new") and merge["new_ids"]:
                for offer_id in merge["new_ids"][:_MAX_AUTO_OPEN]:
                    record = self.store.get_offer(offer_id) or {}
                    if self._open_url(record.get("url")):
                        self.store.mark_opened(offer_id)
                        auto_opened.append(offer_id)
            return {
                "state": self.store.snapshot(),
                "new_ids": merge["new_ids"],
                "new_count": merge["new_count"],
                "auto_opened": auto_opened,
            }

    def open_offer(self, offer_id: str) -> dict[str, Any]:
        record = self.store.get_offer(offer_id)
        if record is None:
            raise KeyError(offer_id)
        if not self._open_url(record.get("url")):
            raise ValueError("تعذر فتح متجر اللعبة. تأكد من وجود متصفح ثم حاول مرة ثانية.")
        self.store.mark_opened(offer_id)
        return {"state": self.store.snapshot(), "opened_id": offer_id}

    def open_available(self) -> dict[str, Any]:
        available = self.store.active_unclaimed()
        opened: list[str] = []
        failed: list[str] = []
        for record in available[:_MAX_OPEN_ALL]:
            if self._open_url(record.get("url")):
                self.store.mark_opened(record["id"])
                opened.append(record["id"])
            else:
                failed.append(record["id"])
        return {
            "state": self.store.snapshot(),
            "opened_count": len(opened),
            "opened_ids": opened,
            "failed_ids": failed,
            "skipped_count": max(0, len(available) - _MAX_OPEN_ALL),
        }

    def set_claimed(self, offer_id: str, claimed: bool) -> dict[str, Any]:
        self.store.set_claimed(offer_id, bool(claimed))
        return {"state": self.store.snapshot()}

    def claim_attempt(self, offer_id: str, attempt_id: str | None = None) -> dict[str, Any]:
        result = self.store.claim_attempt(offer_id, attempt_id)
        return {"state": self.store.snapshot(), **result}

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
    ) -> dict[str, Any]:
        result = self.store.claim_result(
            offer_id,
            state,
            attempt_id=attempt_id,
            code=code,
            message=message,
            verification=verification,
            claimed_at=claimed_at,
            retry_after_s=retry_after_s,
        )
        return {"state": self.store.snapshot(), **result}

    def verify_claim(
        self,
        offer_id: str,
        result: str,
        method: str,
        *,
        checked_at: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        outcome = self.store.verify_claim(
            offer_id, result, method, checked_at=checked_at, note=note
        )
        return {"state": self.store.snapshot(), **outcome}

    def import_claims(self, records: list[Any]) -> dict[str, Any]:
        summary = self.store.import_claims(records)
        return {"state": self.store.snapshot(), **summary}

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        settings = self.store.update_settings(patch)
        return {"state": self.store.snapshot(), "settings": settings}

    def sync_engine_offers(self, platform: str, games: list[Any]) -> dict[str, Any]:
        """Merge offers listed by the bundled browser engine (GOG, IndieGala)."""
        result = self.store.sync_engine_offers(platform, games)
        return {"state": self.store.snapshot(), **result}

    def sync_engine_capabilities(
        self, platform: str, links: list[Any]
    ) -> dict[str, Any]:
        """Record which offers the engine can currently claim for one store."""
        result = self.store.update_engine_capabilities(platform, links)
        return {"state": self.store.snapshot(), **result}

    def check_updates(self, force: bool = False) -> dict[str, Any]:
        """Return whether a newer release exists; never download or install."""
        with self._update_lock:
            now = time.monotonic()
            if (
                not force
                and self._update_cache is not None
                and now - self._update_cached_at < 600
            ):
                return {**self._update_cache, "cached": True}
            if self._release_fetcher is None and self._block_external:
                return {
                    "ok": False,
                    "current_version": self._current_version,
                    "error_code": "external_blocked",
                    "error": "فحص التحديثات معطّل في وضع الاختبار.",
                }
            try:
                release = (
                    self._release_fetcher()
                    if self._release_fetcher is not None
                    else fetch_latest_release()
                )
                result = update_result(
                    release,
                    current_version=self._current_version,
                    checked_at=iso_z(utc_now()),
                )
            except Exception as exc:
                LOGGER.warning("Update check failed: %s", type(exc).__name__)
                return {
                    "ok": False,
                    "current_version": self._current_version,
                    "error_code": "update_check_failed",
                    "error": "تعذر الوصول إلى صفحة الإصدارات حالياً. جرّب لاحقاً.",
                }
            self._update_cache = result
            self._update_cached_at = now
            return {**result, "cached": False}

    def diagnostics(self) -> dict[str, Any]:
        """Build a small, privacy-safe diagnostic report.

        Offer titles, URLs, descriptions, local paths, bridge/app tokens and
        store session data must never appear here. Store errors are reduced to
        their machine codes and status.
        """
        snapshot = self.store.snapshot()
        offers = snapshot.get("offers") or []
        claims = snapshot.get("claims") or {}
        claim_states: dict[str, int] = {}
        for claim in claims.values():
            if not isinstance(claim, dict):
                continue
            state = str(claim.get("state") or "unknown")
            claim_states[state] = claim_states.get(state, 0) + 1
        source_rows: dict[str, Any] = {}
        for name, info in (snapshot.get("source_status") or {}).items():
            if not isinstance(info, dict):
                continue
            source_rows[str(name)] = {
                key: info.get(key)
                for key in (
                    "ok",
                    "count",
                    "elapsed_ms",
                    "attempts",
                    "retries",
                    "error_code",
                    "http_status",
                    "consecutive_failures",
                    "total_failures",
                    "checked_at",
                    "last_success",
                    "next_retry_at",
                )
                if info.get(key) is not None
            }
        capabilities = snapshot.get("engine_capabilities") or {}
        settings = self.store.get_settings()
        return {
            "report_version": 1,
            "generated_at": iso_z(utc_now()),
            "app": {
                "version": self._current_version,
                "python": ".".join(str(part) for part in sys.version_info[:3]),
                "platform": platform_module.system(),
                "platform_release": platform_module.release(),
                "frozen": bool(getattr(sys, "frozen", False)),
            },
            "state": {
                "schema": snapshot.get("schema"),
                "offers_total": len(offers),
                "offers_active": sum(1 for item in offers if item.get("effective_active")),
                "offers_claimable": sum(1 for item in offers if item.get("claimable") is True),
                "offers_unsupported": sum(1 for item in offers if item.get("claimable") is False),
                "offers_capability_unknown": sum(
                    1 for item in offers if item.get("claimable") is None
                ),
                "claims_total": len(claims),
                "claim_states": dict(sorted(claim_states.items())),
                "events_total": len(snapshot.get("events") or []),
                "upcoming_total": len(snapshot.get("upcoming") or []),
                "last_scan": snapshot.get("last_scan"),
            },
            "settings": {
                key: settings.get(key)
                for key in (
                    "auto_refresh_minutes",
                    "auto_open_new",
                    "background_mode",
                    "notify_claims",
                    "onboarding_dismissed",
                )
            },
            "sources": source_rows,
            "engine_capabilities": capabilities,
        }

    def open_data_folder(self) -> dict[str, Any]:
        target = str(self.store.data_dir)
        try:
            if os.name == "nt":
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                webbrowser.open(Path(target).as_uri())
        except Exception as exc:
            LOGGER.exception("Could not open data folder")
            raise ValueError("تعذر فتح مجلد البيانات") from exc
        return {"ok": True, "data_dir": target}
