"""Background-mode orchestration: tray icon, hidden engine window and resets.

This module is Windows-focused but keeps the Win32 calls in ``tray.py`` and
``browser.py`` so the rest can be unit-tested with injected fakes.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .browser import (
    clear_store_sessions,
    close_engine_host_window,
    close_ghanima_browser,
    hide_app_windows,
    launch_app_window,
    launch_engine_host,
    open_or_focus_app_window,
)
from .tray import TrayIcon

LOGGER = logging.getLogger(__name__)


class BackgroundManager:
    def __init__(
        self,
        *,
        url: str,
        profile_dir: str | os.PathLike[str],
        icon_path: str | os.PathLike[str],
        enabled: bool,
        on_quit: Callable[[], None],
        use_tray: bool = True,
        host_start_delay: float = 1.0,
        tray_factory: Callable[..., Any] | None = None,
        launch_host: Callable[..., bool] | None = None,
        open_window: Callable[..., bool] | None = None,
        launch_visible: Callable[..., bool] | None = None,
        close_browser: Callable[..., bool] | None = None,
        clear_sessions: Callable[..., list[str]] | None = None,
        close_host: Callable[[], int] | None = None,
        hide_windows: Callable[[], int] | None = None,
    ) -> None:
        self.url = url
        self.profile_dir = Path(profile_dir)
        self.icon_path = str(icon_path)
        self.enabled = bool(enabled)
        self._on_quit = on_quit
        self._use_tray = bool(use_tray and os.name == "nt")
        self._host_start_delay = max(0.0, float(host_start_delay))
        self._tray_factory = tray_factory or TrayIcon
        self._launch_host = launch_host or launch_engine_host
        self._open_window = open_window or open_or_focus_app_window
        self._launch_visible = launch_visible or launch_app_window
        self._close_browser = close_browser or close_ghanima_browser
        self._clear_sessions = clear_sessions or clear_store_sessions
        self._close_host = close_host or close_engine_host_window
        self._hide_windows = hide_windows or hide_app_windows
        self.tray: Any = None
        self._stopping = False
        self._resetting = False
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> bool:
        if not self._use_tray:
            self.enabled = False
            return False
        try:
            self.tray = self._tray_factory(
                tooltip="Ghanima — automatic free-game claimer",
                icon_path=self.icon_path,
                on_open=self._handle_open,
                on_quit=self._handle_quit,
            )
            started = bool(self.tray.start())
        except Exception:
            LOGGER.exception("Could not create the Ghanima tray icon")
            started = False
        if not started:
            self.enabled = False
            return False
        if self.enabled:
            self.launch_host_soon()
        return True

    def launch_host_soon(self, delay: float | None = None) -> None:
        """Start the hidden host after the HTTP server has entered serve_forever."""
        if not self.enabled:
            return
        wait = self._host_start_delay if delay is None else max(0.0, delay)

        def work() -> None:
            time.sleep(wait)
            LOGGER.info("Background host timer fired (enabled=%s)", self.enabled)
            self._ensure_host()

        threading.Thread(target=work, name="ghanima-host-start", daemon=True).start()

    def stop(self, close_browser: bool = True) -> None:
        self._stopping = True
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                LOGGER.debug("Tray stop failed", exc_info=True)
        if self._use_tray:
            try:
                self._close_host()
            except Exception:
                LOGGER.debug("Engine host close failed", exc_info=True)
        if close_browser and os.name == "nt":
            try:
                self._close_browser(self.profile_dir)
            except Exception:
                LOGGER.debug("Browser profile close failed", exc_info=True)

    def keep_alive(self) -> bool:
        """Whether the server should ignore UI idle timeouts right now."""
        if self._stopping:
            return False
        if self._resetting:
            return True
        if not self.enabled:
            return False
        return bool(self.tray is not None and getattr(self.tray, "available", False))

    # ------------------------------------------------------------------ actions
    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        with self._lock:
            previous = self.enabled
            self.enabled = enabled
            if not enabled:
                try:
                    self._close_host()
                except Exception:
                    LOGGER.debug("Could not close the engine host", exc_info=True)
            elif not previous:
                self._ensure_host()

    def _ensure_host(self) -> None:
        if not self.enabled or self._stopping:
            return
        if not (self.tray is not None and getattr(self.tray, "available", False)):
            LOGGER.info("Background host skipped: tray is unavailable")
            return
        try:
            result = self._launch_host(self.url, self.profile_dir)
            LOGGER.info("Background host launch requested: %s", bool(result))
        except Exception:
            LOGGER.exception("Could not start the hidden engine host window")

    def hide_ui(self) -> bool:
        try:
            return int(self._hide_windows()) > 0
        except Exception:
            LOGGER.exception("Could not hide Ghanima's window")
            return False

    def _handle_open(self) -> None:
        try:
            if not self._open_window(self.url, self.profile_dir):
                LOGGER.warning("Could not reopen the Ghanima window")
        except Exception:
            LOGGER.exception("Tray open failed")

    def _handle_quit(self) -> None:
        self._stopping = True
        try:
            self._close_browser(self.profile_dir)
        except Exception:
            LOGGER.exception("Could not close the browser from the tray")
        try:
            self._on_quit()
        except Exception:
            LOGGER.exception("Tray quit callback failed")

    def reset_sessions_async(self, delay: float = 0.8) -> bool:
        """Close Ghanima's browser, sign out its sessions and reopen the UI."""
        if self._resetting:
            return False
        self._resetting = True

        def work() -> None:
            try:
                if delay > 0:
                    time.sleep(delay)
                self._close_browser(self.profile_dir)
                time.sleep(0.5)
                removed = self._clear_sessions(self.profile_dir)
                LOGGER.info("Cleared %d store-session files from Ghanima's profile", len(removed))
                if self.enabled:
                    self._ensure_host()
                self._launch_visible(self.url, self.profile_dir)
            except Exception:
                LOGGER.exception("Session reset failed")
            finally:
                self._resetting = False

        threading.Thread(target=work, name="ghanima-session-reset", daemon=True).start()
        return True


__all__ = ["BackgroundManager"]
