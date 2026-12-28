"""Application service layer shared by the HTTP UI and tests."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import logging
import os
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable

from .sources import fetch_all
from .store import Store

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
    ):
        self.store = store
        self._fetcher = fetcher or fetch_all
        self._opener = opener or self._default_opener
        self._block_external = block_external
        self._refresh_lock = threading.Lock()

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
