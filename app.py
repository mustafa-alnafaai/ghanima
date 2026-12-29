"""Ghanima launcher.

Starts a loopback-only server and opens a chromeless Edge/Chrome app window.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
import ctypes
import json
import logging
import logging.handlers
import os
import secrets
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ghanima import __version__
from ghanima.background import BackgroundManager
from ghanima.browser import launch_app_window, prepare_engine_cache
from ghanima.controller import Controller
from ghanima.engine import ensure_engine_enabled
from ghanima.server import AppServer, RequestHandler
from ghanima.store import Store

LOGGER = logging.getLogger(__name__)


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _app_root() -> Path:
    if _is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _resource_root() -> Path:
    if _is_frozen():
        return Path(getattr(sys, "_MEIPASS", _app_root()))
    return Path(__file__).resolve().parent


def _extension_dir() -> Path:
    return _app_root() / "extension"


def _write_bridge_secret(extension_dir: Path, bridge_token: str) -> bool:
    """Give the bundled engine the per-launch token the dashboard will send."""
    if not (extension_dir / "manifest.json").is_file():
        return False
    try:
        target = extension_dir / "bridge-secret.json"
        temp = target.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps({"token": bridge_token, "version": 1}, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(temp, target)
        return True
    except OSError:
        LOGGER.warning("Could not write the engine bridge secret", exc_info=True)
        return False


def _remove_bridge_secret(extension_dir: Path, bridge_token: str) -> None:
    try:
        target = extension_dir / "bridge-secret.json"
        current = json.loads(target.read_text(encoding="utf-8"))
        if current.get("token") == bridge_token:
            target.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError):
        pass


def _is_writable_dir(candidate: Path) -> bool:
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        probe = candidate / f".write-test-{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def resolve_data_dir(explicit: str | None) -> Path:
    if explicit:
        candidate = Path(explicit).expanduser().resolve()
        if not _is_writable_dir(candidate):
            raise RuntimeError(f"Data directory is not writable: {candidate}")
        return candidate
    candidates = [_app_root() / "data"]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Ghanima" / "data")
    for candidate in candidates:
        if _is_writable_dir(candidate):
            return candidate.resolve()
    raise RuntimeError("No writable data directory is available.")


def setup_logging(data_dir: Path) -> None:
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "app.log"
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"
    )
    file_handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=1_000_000, backupCount=1, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    if sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)
    logging.getLogger("ghanima").setLevel(logging.INFO)


def _write_runtime(data_dir: Path, info: dict[str, Any]) -> Path:
    path = data_dir / "runtime.json"
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)
    return path


def _remove_runtime_if_ours(path: Path, token: str) -> None:
    try:
        current = json.loads(path.read_text(encoding="utf-8"))
        if current.get("token") == token:
            path.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError):
        pass


def _existing_instance_url(data_dir: Path, timeout: float = 1.6) -> str | None:
    runtime_path = data_dir / "runtime.json"
    try:
        info = json.loads(runtime_path.read_text(encoding="utf-8"))
        port = int(info["port"])
        token = str(info["token"])
        url = str(info["url"])
    except (OSError, ValueError, TypeError, KeyError):
        return None
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not token:
        return None
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/ping", headers={"X-App-Token": token}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if payload.get("ok") and payload.get("app") == "Ghanima":
            return url
    except Exception:
        return None
    return None


def _fatal_message(title: str, message: str) -> None:
    if _is_frozen() and os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
            return
        except Exception:
            pass
    if sys.stderr is not None:
        print(f"{title}: {message}", file=sys.stderr)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ghanima — automatic free game claimer")
    parser.add_argument("--data-dir", default=None, help="Override the portable data folder")
    parser.add_argument("--port", type=int, default=0, help="Loopback port (0 = automatic)")
    parser.add_argument("--no-browser", action="store_true", help="Run the server only")
    parser.add_argument(
        "--no-tray",
        action="store_true",
        help="Do not start the notification-area icon or hidden background engine host",
    )
    parser.add_argument(
        "--block-external",
        action="store_true",
        help="Do not open real store pages (used by automated tests)",
    )
    parser.add_argument("--version", action="version", version=f"Ghanima {__version__}")
    return parser


def run(args: argparse.Namespace) -> int:
    data_dir = resolve_data_dir(args.data_dir)
    setup_logging(data_dir)
    LOGGER.info("Starting Ghanima %s (data=%s)", __version__, data_dir)
    profile_dir = data_dir / ".browser-profile"

    existing_url = _existing_instance_url(data_dir)
    if existing_url:
        if args.no_browser:
            LOGGER.info("App is already running for this data folder; nothing to start")
            return 0
        LOGGER.info("App is already running; opening another UI window")
        launch_app_window(existing_url, profile_dir)
        return 0

    block_external = bool(args.block_external or os.environ.get("GHANIMA_BLOCK_EXTERNAL") == "1")
    if not block_external and not _is_frozen():
        # Chromium disables unpacked extensions unless the profile has Developer
        # mode on. Do the one-time, invisible setup before runtime.json is
        # written: launch.vbs waits for that file before opening the window.
        # The packaged app is prepared by launch.vbs with ensure_engine.ps1
        # instead (a frozen PyInstaller process cannot start Edge reliably).
        try:
            ensure_engine_enabled(profile_dir, timeout=15.0)
        except Exception:
            LOGGER.exception("Could not prepare the bundled claim engine")

    store = Store(data_dir)
    controller = Controller(store, block_external=block_external)
    resources = _resource_root()
    token = secrets.token_urlsafe(32)
    bridge_token = secrets.token_urlsafe(32)
    extension_dir = _extension_dir()
    # The official launch.vbs opens the browser only after runtime.json exists,
    # so this runs while the dedicated profile is closed. Clear a stale engine
    # service-worker cache once whenever the bundled engine files change.
    try:
        prepare_engine_cache(profile_dir, extension_dir, data_dir / "engine-cache.json")
    except Exception:
        LOGGER.exception("Could not prepare the browser engine cache")
    _write_bridge_secret(extension_dir, bridge_token)
    started_at = time_now_iso()

    try:
        server = AppServer(
            ("127.0.0.1", args.port),
            RequestHandler,
            controller=controller,
            static_dir=resources / "web",
            favicon_path=resources / "assets" / "icon.ico",
            token=token,
            version=__version__,
            bridge_token=bridge_token,
        )
    except OSError as exc:
        raise RuntimeError("تعذر حجز منفذ محلي للتطبيق. أغلق النسخة القديمة وحاول مرة أخرى.") from exc

    port = int(server.server_address[1])
    url = f"http://127.0.0.1:{port}/"
    runtime_path = _write_runtime(
        data_dir,
        {
            "pid": os.getpid(),
            "port": port,
            "token": token,
            "url": url,
            "started_at": started_at,
            "version": __version__,
        },
    )
    server.start_lifecycle_monitor()
    background: BackgroundManager | None = None
    allow_tray = (
        os.name == "nt"
        and not args.no_tray
        and os.environ.get("GHANIMA_NO_TRAY") != "1"
    )
    if allow_tray:
        background = BackgroundManager(
            url=url,
            profile_dir=profile_dir,
            icon_path=resources / "assets" / "icon.ico",
            enabled=bool(store.get_settings().get("background_mode", True)),
            on_quit=server.shutdown,
        )
        server.background = background
        server.stay_alive = background.keep_alive
        if not background.start():
            LOGGER.warning("Notification-area icon unavailable; background mode is off for this run")
    try:
        if not args.no_browser:
            launched = launch_app_window(url, profile_dir)
            if not launched:
                raise RuntimeError("تعذر فتح واجهة التطبيق. تأكد من وجود Microsoft Edge أو متصفح افتراضي.")
        LOGGER.info("Ghanima UI is ready at %s", url)
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        LOGGER.info("Interrupted; shutting down")
    finally:
        server.stop_lifecycle_monitor()
        server.server_close()
        if background is not None:
            background.stop()
        _remove_runtime_if_ours(runtime_path, token)
        _remove_bridge_secret(extension_dir, bridge_token)
        LOGGER.info("Ghanima stopped")
    return 0


def time_now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        return run(args)
    except Exception as exc:
        LOGGER.exception("Fatal startup error")
        _fatal_message(
            "تعذر تشغيل Ghanima",
            "صار خطأ أثناء تشغيل التطبيق.\n"
            f"{exc}\n\n"
            "التفاصيل محفوظة في مجلد logs داخل مجلد بيانات التطبيق.",
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
