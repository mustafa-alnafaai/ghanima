"""Loopback-only HTTP server for the Ghanima web UI."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from .controller import Controller
from .claims import CLAIM_RESULT_STATES as _CLAIM_RESULT_STATES

LOGGER = logging.getLogger(__name__)

_MIME_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".json": "application/json; charset=utf-8",
}

_CSP = (
    "default-src 'self'; "
    "img-src 'self' https: data:; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "font-src 'self' data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def _optional_text(body: dict[str, Any], key: str) -> str | None:
    """Optional string field: missing/null -> None, any other type -> 400."""
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("صيغة الطلب غير صحيحة")
    return value


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler: type[BaseHTTPRequestHandler],
        *,
        controller: Controller,
        static_dir: Path,
        favicon_path: Path,
        token: str,
        version: str,
        bridge_token: str = "",
        idle_timeout: float = 180.0,
        first_client_timeout: float = 120.0,
        stay_alive: Callable[[], bool] | None = None,
    ):
        self.controller = controller
        self.static_dir = Path(static_dir)
        self.favicon_path = Path(favicon_path)
        self.token = token
        self.version = version
        self.bridge_token = bridge_token
        self.stay_alive = stay_alive
        self.background: Any = None
        self.idle_timeout = idle_timeout
        self.first_client_timeout = first_client_timeout
        self.started_at = time.monotonic()
        self.last_activity = self.started_at
        self.saw_client = False
        self._activity_lock = threading.Lock()
        self._monitor_stop = threading.Event()
        super().__init__(server_address, request_handler)

    def note_activity(self) -> None:
        with self._activity_lock:
            self.saw_client = True
            self.last_activity = time.monotonic()

    def start_lifecycle_monitor(self) -> None:
        thread = threading.Thread(
            target=self._lifecycle_monitor, name="ghanima-lifecycle", daemon=True
        )
        thread.start()

    def stop_lifecycle_monitor(self) -> None:
        self._monitor_stop.set()

    def _lifecycle_monitor(self) -> None:
        while not self._monitor_stop.wait(1.0):
            with self._activity_lock:
                saw_client = self.saw_client
                idle_for = time.monotonic() - self.last_activity
                since_start = time.monotonic() - self.started_at
            if callable(self.stay_alive):
                try:
                    if self.stay_alive():
                        continue
                except Exception:
                    LOGGER.exception("Background stay-alive check failed")
            if not saw_client and since_start > self.first_client_timeout:
                LOGGER.info("No UI connected within %.0fs; stopping server", since_start)
                self.shutdown()
                return
            if saw_client and idle_for > self.idle_timeout:
                LOGGER.info("UI idle for %.0fs; stopping server", idle_for)
                self.shutdown()
                return


class _RequestBodyError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "Ghanima"
    sys_version = ""
    timeout = 30

    @property
    def app_server(self) -> AppServer:
        return self.server  # type: ignore[return-value]

    def log_message(self, fmt: str, *args: Any) -> None:
        LOGGER.debug("HTTP %s - %s", self.address_string(), fmt % args)

    # ------------------------------------------------------------------ helpers
    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _authorized(self) -> bool:
        supplied = self.headers.get("X-App-Token", "")
        return bool(supplied) and secrets.compare_digest(supplied, self.app_server.token)

    def _require_token(self) -> bool:
        if self._authorized():
            return True
        self._json(401, {"ok": False, "error": "جلسة التطبيق غير صالحة. أعد فتح التطبيق."})
        return False

    def _read_json(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise _RequestBodyError("طول الطلب غير صالح") from exc
        if length < 0 or length > 65_536:
            raise _RequestBodyError("الطلب أكبر من الحد المسموح", status=413)
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _RequestBodyError("صيغة الطلب غير صحيحة") from exc
        if not isinstance(body, dict):
            raise _RequestBodyError("صيغة الطلب غير صحيحة")
        return body

    # ------------------------------------------------------------------ GET
    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path in {"/", "/index.html"}:
            self._serve_index()
            return
        if path in {"/engine-host", "/engine-host.html"}:
            self._serve_engine_host()
            return
        if path == "/favicon.ico":
            self._serve_favicon()
            return
        if path.startswith("/static/"):
            self._serve_static(path[len("/static/") :])
            return
        if path == "/api/ping":
            if not self._require_token():
                return
            self._json(
                200,
                {"ok": True, "app": "Ghanima", "version": self.app_server.version},
            )
            return
        if path == "/api/state":
            if not self._require_token():
                return
            self.app_server.note_activity()
            try:
                state = self.app_server.controller.state()
            except Exception:
                LOGGER.exception("Failed to read state")
                self._json(500, {"ok": False, "error": "تعذر قراءة المكتبة"})
                return
            self._json(200, {"ok": True, "state": state})
            return
        if path == "/api/diagnostics":
            if not self._require_token():
                return
            self.app_server.note_activity()
            self._json(200, {"ok": True, "report": self.app_server.controller.diagnostics()})
            return
        self._json(404, {"ok": False, "error": "غير موجود"})

    def _serve_index(self) -> None:
        index_path = self.app_server.static_dir / "index.html"
        try:
            page = index_path.read_text(encoding="utf-8")
        except OSError:
            LOGGER.exception("index.html missing at %s", index_path)
            self._send(500, b"UI files are missing.", "text/plain; charset=utf-8")
            return
        page = (
            page.replace("__APP_TOKEN__", self.app_server.token)
            .replace("__APP_VERSION__", self.app_server.version)
            .replace("__BRIDGE_TOKEN__", self.app_server.bridge_token)
        )
        self._send(
            200,
            page.encode("utf-8"),
            "text/html; charset=utf-8",
            {"Content-Security-Policy": _CSP},
        )

    def _serve_favicon(self) -> None:
        favicon = self.app_server.favicon_path
        try:
            data = favicon.read_bytes()
        except OSError:
            self._send(404, b"", "image/x-icon")
            return
        self._send(200, data, "image/x-icon")

    def _serve_engine_host(self) -> None:
        host_path = self.app_server.static_dir / "engine-host.html"
        try:
            page = host_path.read_text(encoding="utf-8")
        except OSError:
            LOGGER.exception("engine-host.html missing at %s", host_path)
            self._send(500, b"Engine host page is missing.", "text/plain; charset=utf-8")
            return
        page = (
            page.replace("__APP_TOKEN__", self.app_server.token)
            .replace("__APP_VERSION__", self.app_server.version)
            .replace("__BRIDGE_TOKEN__", self.app_server.bridge_token)
        )
        self._send(
            200,
            page.encode("utf-8"),
            "text/html; charset=utf-8",
            {"Content-Security-Policy": _CSP},
        )

    def _serve_static(self, relative: str) -> None:
        static_dir = self.app_server.static_dir.resolve()
        try:
            decoded = urllib.parse.unquote(relative)
        except Exception:
            decoded = ""
        if (
            not decoded
            or "\x00" in decoded
            or "\\" in decoded
            or decoded.startswith("/")
            or any(part == ".." for part in Path(decoded).parts)
        ):
            self._json(404, {"ok": False, "error": "غير موجود"})
            return
        target = (static_dir / decoded).resolve()
        try:
            target.relative_to(static_dir)
        except ValueError:
            self._json(404, {"ok": False, "error": "غير موجود"})
            return
        content_type = _MIME_TYPES.get(target.suffix.lower())
        if not content_type or not target.is_file():
            self._json(404, {"ok": False, "error": "غير موجود"})
            return
        try:
            data = target.read_bytes()
        except OSError:
            self._json(404, {"ok": False, "error": "غير موجود"})
            return
        self._send(200, data, content_type)

    # ------------------------------------------------------------------ POST
    def do_POST(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if not path.startswith("/api/"):
            self._json(404, {"ok": False, "error": "غير موجود"})
            return
        if not self._require_token():
            return
        self.app_server.note_activity()
        try:
            body = self._read_json()
        except _RequestBodyError as exc:
            self._json(exc.status, {"ok": False, "error": str(exc)})
            return
        controller = self.app_server.controller
        try:
            if path == "/api/heartbeat":
                self._json(200, {"ok": True})
                return
            if path == "/api/refresh":
                result = controller.refresh()
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/open":
                offer_id = body.get("id")
                if not isinstance(offer_id, str) or not offer_id:
                    raise ValueError("معرّف العرض غير صالح")
                result = controller.open_offer(offer_id)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/open-all":
                result = controller.open_available()
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/claim":
                offer_id = body.get("id")
                claimed = body.get("claimed")
                if not isinstance(offer_id, str) or not offer_id:
                    raise ValueError("معرّف العرض غير صالح")
                if not isinstance(claimed, bool):
                    raise ValueError("حالة الاستلام غير صالحة")
                result = controller.set_claimed(offer_id, claimed)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/claims/attempt":
                offer_id = body.get("offer_id") or body.get("id")
                attempt_id = body.get("attempt_id")
                if not isinstance(offer_id, str) or not offer_id:
                    raise ValueError("معرّف العرض غير صالح")
                if attempt_id is not None and not isinstance(attempt_id, str):
                    raise ValueError("معرّف المحاولة غير صالح")
                result = controller.claim_attempt(offer_id, attempt_id)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/claims/result":
                offer_id = body.get("offer_id") or body.get("id")
                state = body.get("state")
                if not isinstance(offer_id, str) or not offer_id:
                    raise ValueError("معرّف العرض غير صالح")
                if not isinstance(state, str) or state not in _CLAIM_RESULT_STATES:
                    raise ValueError("حالة الاستلام غير صالحة")
                attempt_id = _optional_text(body, "attempt_id")
                code = _optional_text(body, "code")
                message = _optional_text(body, "message")
                claimed_at = _optional_text(body, "claimed_at")
                verification = body.get("verification")
                if verification is not None and not isinstance(verification, dict):
                    raise ValueError("بيانات التحقق غير صالحة")
                retry_after_s = body.get("retry_after_s")
                if retry_after_s is not None and (
                    isinstance(retry_after_s, bool)
                    or not isinstance(retry_after_s, (int, float))
                ):
                    raise ValueError("بيانات إعادة المحاولة غير صالحة")
                result = controller.claim_result(
                    offer_id,
                    state,
                    attempt_id=attempt_id,
                    code=code,
                    message=message,
                    verification=verification,
                    claimed_at=claimed_at,
                    retry_after_s=retry_after_s,
                )
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/claims/verify":
                offer_id = body.get("offer_id") or body.get("id")
                result_value = body.get("result")
                method = body.get("method")
                if not isinstance(offer_id, str) or not offer_id:
                    raise ValueError("معرّف العرض غير صالح")
                if not isinstance(result_value, str) or result_value not in ("verified", "unverified"):
                    raise ValueError("نتيجة التحقق غير صالحة")
                if not isinstance(method, str) or not method.strip():
                    raise ValueError("طريقة التحقق غير صالحة")
                checked_at = _optional_text(body, "checked_at")
                note = _optional_text(body, "note")
                result = controller.verify_claim(
                    offer_id, result_value, method, checked_at=checked_at, note=note
                )
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/claims/import":
                records = body.get("records")
                if not isinstance(records, list):
                    raise ValueError("قائمة الاستلامات غير صالحة")
                if len(records) > 200:
                    raise ValueError("قائمة الاستلامات أكبر من الحد المسموح")
                result = controller.import_claims(records)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/settings":
                patch = body.get("settings")
                if not isinstance(patch, dict):
                    raise ValueError("صيغة الإعدادات غير صحيحة")
                result = controller.update_settings(patch)
                if "background_mode" in patch:
                    manager = getattr(self.app_server, "background", None)
                    if manager is not None:
                        manager.set_enabled(bool(result["settings"].get("background_mode")))
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/background/hide":
                manager = getattr(self.app_server, "background", None)
                if manager is None or not manager.keep_alive() or not manager.enabled:
                    raise ValueError("وضع الخلفية غير مفعّل حالياً.")
                if not manager.hide_ui():
                    raise ValueError("ما لقينا نافذة غنيمة ظاهرة لإخفائها.")
                self._json(200, {"ok": True, "hidden": True})
                return
            if path == "/api/sessions/clear":
                if body.get("confirm") is not True:
                    raise ValueError("لازم تأكيد تسجيل الخروج.")
                manager = getattr(self.app_server, "background", None)
                if manager is None or not manager.reset_sessions_async():
                    raise ValueError("إعادة ضبط الجلسات غير متاحة حالياً.")
                self._json(200, {"ok": True, "scheduled": True})
                return
            if path == "/api/open-data-folder":
                result = controller.open_data_folder()
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/engine-offers":
                platform = body.get("platform")
                games = body.get("games")
                if platform not in ("gog", "indiegala") or not isinstance(games, list):
                    raise ValueError("بيانات عروض المحرك غير صالحة")
                result = controller.sync_engine_offers(platform, games)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/engine-capabilities":
                platform = body.get("platform")
                links = body.get("links")
                if platform not in ("epic", "steam", "gog", "indiegala") or not isinstance(
                    links, list
                ):
                    raise ValueError("بيانات قدرة الاستلام غير صالحة")
                if len(links) > 2000 or any(
                    not isinstance(link, str) or len(link) > 1000 for link in links
                ):
                    raise ValueError("بيانات قدرة الاستلام غير صالحة")
                result = controller.sync_engine_capabilities(platform, links)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/update-check":
                force = body.get("force", False)
                if not isinstance(force, bool):
                    raise ValueError("صيغة طلب التحديث غير صالحة")
                result = controller.check_updates(force=force)
                self._json(200, result)
                return
            self._json(404, {"ok": False, "error": "غير موجود"})
        except KeyError:
            self._json(404, {"ok": False, "error": "العرض غير موجود في المكتبة"})
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        except Exception:
            LOGGER.exception("API error for %s", path)
            self._json(
                500,
                {"ok": False, "error": "صار خطأ غير متوقع. جرّب تحديث الصفحة أو إعادة فتح التطبيق."},
            )
