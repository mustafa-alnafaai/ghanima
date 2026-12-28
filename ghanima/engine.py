"""Keep the bundled claim engine usable in the app's dedicated browser profile.

Chromium 134+ disables unpacked extensions (the kind a launcher passes with
``--load-extension``) when Developer mode is off.  The setting lives in the
MAC-protected ``Secure Preferences`` file, so writing it from outside the
browser does not work.  A new profile therefore gets one short, invisible
warm-up: the app starts the browser headless, opens ``edge://extensions`` /
``chrome://extensions`` over the DevTools protocol and asks the browser itself
to turn Developer mode on.  Every normal launch after that keeps the bundled
extension enabled, so the dashboard bridge stays connected.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import socket
import struct
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any

from .browser import _browser_environment, find_app_browser, find_bundled_extension

LOGGER = logging.getLogger(__name__)

EXTENSION_ID = "onpijcckkoeakabbacgkcoieomkfaief"
# extensions::disable_reason::DISABLE_UNSUPPORTED_DEVELOPER_EXTENSION
UNSUPPORTED_DEVELOPER_EXTENSION = 1 << 24
__all__ = [
    "EXTENSION_ID",
    "developer_mode_enabled",
    "ensure_engine_enabled",
    "profile_engine_state",
]


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def profile_engine_state(profile_dir: str | os.PathLike[str]) -> dict[str, Any]:
    """Read what the dedicated profile says about the bundled extension."""
    profile = Path(profile_dir)
    secure = _read_json(profile / "Default" / "Secure Preferences") or {}
    extensions = secure.get("extensions") if isinstance(secure.get("extensions"), dict) else {}
    entry = None
    settings = extensions.get("settings") if isinstance(extensions.get("settings"), dict) else {}
    candidate = settings.get(EXTENSION_ID)
    if isinstance(candidate, dict):
        entry = candidate
    ui = extensions.get("ui") if isinstance(extensions.get("ui"), dict) else {}
    reasons = entry.get("disable_reasons") if entry else None
    return {
        "developer_mode": bool(ui.get("developer_mode") is True),
        "installed": entry is not None,
        "disable_reasons": [int(value) for value in reasons if isinstance(value, (int, float))]
        if isinstance(reasons, list)
        else [],
    }


def developer_mode_enabled(profile_dir: str | os.PathLike[str]) -> bool:
    return bool(profile_engine_state(profile_dir)["developer_mode"])


class _DevToolsSocket:
    """Tiny RFC 6455 text client, enough for the DevTools protocol."""

    def __init__(self, url: str, timeout: float = 10.0) -> None:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "ws" or not parsed.hostname:
            raise ValueError("Unsupported DevTools address")
        port = parsed.port or 80
        self._socket = socket.create_connection((parsed.hostname, port), timeout=timeout)
        self._socket.settimeout(timeout)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {parsed.hostname}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._socket.sendall(request.encode("ascii"))
        response = bytearray()
        while b"\r\n\r\n" not in response:
            chunk = self._socket.recv(4096)
            if not chunk:
                raise ConnectionError("DevTools closed the WebSocket handshake")
            response.extend(chunk)
            if len(response) > 65536:
                raise ConnectionError("DevTools handshake is too large")
        head, _, rest = bytes(response).partition(b"\r\n\r\n")
        lines = head.decode("latin-1", errors="replace").split("\r\n")
        if " 101" not in lines[0]:
            raise ConnectionError(f"DevTools refused the WebSocket: {lines[0]}")
        accept = ""
        for line in lines[1:]:
            name, _, value = line.partition(":")
            if name.strip().lower() == "sec-websocket-accept":
                accept = value.strip()
        expected = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        if accept != expected:
            raise ConnectionError("DevTools WebSocket handshake failed")
        self._buffer = bytearray(rest)

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack(">H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack(">Q", length))
        mask = os.urandom(4)
        header.extend(mask)
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        self._socket.sendall(bytes(header) + masked)

    def _read_exact(self, count: int) -> bytes:
        while len(self._buffer) < count:
            chunk = self._socket.recv(max(4096, count - len(self._buffer)))
            if not chunk:
                raise ConnectionError("DevTools connection closed")
            self._buffer.extend(chunk)
        data = bytes(self._buffer[:count])
        del self._buffer[:count]
        return data

    def _read_frame(self) -> tuple[int, bool, bytes]:
        first, second = self._read_exact(2)
        fin = bool(first & 0x80)
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read_exact(8))[0]
        if length > 16 * 1024 * 1024:
            raise ConnectionError("DevTools sent an oversized frame")
        mask = self._read_exact(4) if masked else b""
        payload = self._read_exact(length)
        if masked:
            payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        return opcode, fin, payload

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_text(self) -> str:
        fragments = bytearray()
        while True:
            opcode, fin, payload = self._read_frame()
            if opcode == 0x9:  # ping
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode == 0x8:
                raise ConnectionError("DevTools closed the connection")
            if opcode == 0x1:
                fragments = bytearray(payload)
            elif opcode == 0x0:
                fragments.extend(payload)
            else:
                continue
            if fin:
                return fragments.decode("utf-8", errors="replace")

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except Exception:
            pass
        try:
            self._socket.close()
        except Exception:
            pass


class _DevTools:
    def __init__(self, url: str, timeout: float = 10.0) -> None:
        self.socket = _DevToolsSocket(url, timeout=timeout)
        self._next_id = 0

    def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        session_id: str | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        self._next_id += 1
        message: dict[str, Any] = {"id": self._next_id, "method": method}
        if params:
            message["params"] = params
        if session_id:
            message["sessionId"] = session_id
        self.socket.send_text(json.dumps(message))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                reply = json.loads(self.socket.recv_text())
            except (socket.timeout, TimeoutError) as exc:
                raise TimeoutError(f"DevTools did not answer {method}") from exc
            if reply.get("id") != message["id"]:
                continue
            error = reply.get("error")
            if error:
                raise RuntimeError(str(error.get("message") if isinstance(error, dict) else error))
            result = reply.get("result")
            return result if isinstance(result, dict) else {}
        raise TimeoutError(f"DevTools command timed out: {method}")

    def close(self) -> None:
        self.socket.close()


_EXTENSIONS_PAGE_SCRIPT = """(async () => {
  try {
    if (!chrome || !chrome.developerPrivate) return {ready: false};
    await chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode: true});
    const config = await chrome.developerPrivate.getProfileConfiguration();
    return {ready: true, enabled: !!(config && config.inDeveloperMode)};
  } catch (error) {
    return {ready: true, enabled: false, error: String(error)};
  }
})()"""


def _enable_developer_mode(profile: Path, browser: Path, extension: Path, timeout: float) -> bool:
    port_file = profile / "DevToolsActivePort"
    try:
        port_file.unlink(missing_ok=True)
    except OSError:
        pass
    args = [
        str(browser),
        "--headless=new",
        "--remote-debugging-port=0",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--disable-background-mode",
        "--hide-crash-restore-bubble",
        "--disable-features=msEdgeFirstRunExperience,msEdgeSignin,msEdgeSidebarV2",
        f"--disable-extensions-except={extension}",
        f"--load-extension={extension}",
        "about:blank",
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    process: subprocess.Popen[bytes] | None = None
    devtools: _DevTools | None = None
    enabled = False
    try:
        process = subprocess.Popen(
            args,
            env=_browser_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
        deadline = time.monotonic() + timeout
        port: int | None = None
        ws_path = ""
        while time.monotonic() < deadline:
            if process.poll() is not None:
                LOGGER.warning("Engine warm-up browser exited early (%s)", process.returncode)
                break
            try:
                lines = port_file.read_text(encoding="utf-8").splitlines()
            except OSError:
                lines = []
            if len(lines) >= 2 and lines[0].strip().isdigit():
                port = int(lines[0].strip())
                ws_path = lines[1].strip()
                break
            time.sleep(0.2)
        if port is None or not ws_path:
            LOGGER.warning("Engine warm-up could not reach the browser's DevTools endpoint")
            return False
        devtools = _DevTools(f"ws://127.0.0.1:{port}{ws_path}", timeout=10.0)
        target = devtools.call("Target.createTarget", {"url": "edge://extensions/"})
        target_id = str(target.get("targetId") or "")
        if not target_id:
            raise RuntimeError("The extensions page was not created")
        attached = devtools.call("Target.attachToTarget", {"targetId": target_id, "flatten": True})
        session_id = str(attached.get("sessionId") or "")
        while time.monotonic() < deadline:
            result = devtools.call(
                "Runtime.evaluate",
                {
                    "expression": _EXTENSIONS_PAGE_SCRIPT,
                    "awaitPromise": True,
                    "returnByValue": True,
                },
                session_id=session_id or None,
                timeout=8.0,
            )
            value = (result.get("result") or {}).get("value")
            if isinstance(value, dict) and value.get("ready"):
                enabled = bool(value.get("enabled"))
                if not enabled:
                    LOGGER.warning("The browser refused to turn on Developer mode: %s", value.get("error"))
                break
            time.sleep(0.4)
        try:
            devtools.call("Target.closeTarget", {"targetId": target_id}, timeout=5.0)
        except Exception:
            pass
        if enabled:
            try:
                devtools.call("Browser.close", timeout=5.0)
            except Exception:
                pass
        return enabled
    finally:
        if devtools is not None:
            try:
                devtools.close()
            except Exception:
                pass
        if process is not None:
            try:
                process.wait(timeout=8)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
            try:
                port_file.unlink(missing_ok=True)
            except OSError:
                pass


def ensure_engine_enabled(
    profile_dir: str | os.PathLike[str],
    timeout: float = 35.0,
    browser: str | os.PathLike[str] | None = None,
    extension_dir: str | os.PathLike[str] | None = None,
) -> bool:
    """Make sure the bundled extension stays enabled in ``profile_dir``.

    Returns ``True`` when Developer mode is already on or was turned on by the
    warm-up.  Never raises: a warm-up failure only means the dashboard stays in
    its manual fallback, which the UI already explains.
    """
    profile = Path(profile_dir)
    try:
        if developer_mode_enabled(profile):
            return True
        extension = Path(extension_dir) if extension_dir else find_bundled_extension()
        if extension is None or not (extension / "manifest.json").is_file():
            LOGGER.warning("Bundled claim engine is missing; skipping engine setup")
            return False
        browser_path = Path(browser) if browser else find_app_browser()
        if browser_path is None or not browser_path.is_file():
            LOGGER.warning("No Chromium browser for the claim engine; skipping engine setup")
            return False
        profile.mkdir(parents=True, exist_ok=True)
        try:
            (profile / "First Run").touch(exist_ok=True)
        except OSError:
            pass
        LOGGER.info("Enabling the bundled claim engine in the app browser profile")
        # Source runs use this built-in DevTools warm-up. The packaged app is
        # started by launch.vbs, which runs ensure_engine.ps1 with the normal
        # system PowerShell first: a frozen PyInstaller process cannot start a
        # healthy Edge renderer in this setup, so the packaged exe skips this.
        enabled = _enable_developer_mode(profile, browser_path, extension, timeout)
        if enabled:
            # The browser flushes Secure Preferences when it exits.
            enabled = developer_mode_enabled(profile)
        LOGGER.info("Bundled claim engine setup %s", "succeeded" if enabled else "did not finish")
        return enabled
    except Exception:
        LOGGER.exception("Bundled claim engine setup failed")
        return False
