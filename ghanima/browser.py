"""Launch the local UI as a chromeless Edge/Chrome app window."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

LOGGER = logging.getLogger(__name__)

_APP_WINDOW_TITLES = frozenset(
    {"Ghanima — Automatic Free Game Claimer", "غنيمة — Ghanima"}
)
ENGINE_HOST_TITLE = "Ghanima Engine Host"


def _native_windows():
    """Return Win32 helpers only on Windows; ``None`` elsewhere."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.PostMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.PostMessageW.restype = wintypes.BOOL
    return ctypes, wintypes, user32


def titled_windows(titles: set[str] | frozenset[str]) -> list[int]:
    """Return top-level window handles whose title exactly matches ``titles``."""
    native = _native_windows()
    if native is None:
        return []
    ctypes, wintypes, user32 = native
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0 or length > 300:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        if buffer.value in titles:
            found.append(int(hwnd))
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return found


def hide_app_windows() -> int:
    """Hide Ghanima's own app windows without closing the browser process."""
    native = _native_windows()
    if native is None:
        return 0
    _ctypes, _wintypes, user32 = native
    handles = titled_windows(_APP_WINDOW_TITLES)
    hidden = 0
    for hwnd in handles:
        if user32.ShowWindow(hwnd, 0):  # SW_HIDE
            hidden += 1
    return hidden


def show_app_windows() -> int:
    """Restore/focus existing Ghanima UI windows; returns how many were found."""
    native = _native_windows()
    if native is None:
        return 0
    _ctypes, _wintypes, user32 = native
    handles = titled_windows(_APP_WINDOW_TITLES)
    for hwnd in handles:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    return len(handles)


def close_engine_host_window() -> int:
    """Ask the hidden engine-host window to close (the visible UI stays open)."""
    native = _native_windows()
    if native is None:
        return 0
    _ctypes, _wintypes, user32 = native
    handles = titled_windows({ENGINE_HOST_TITLE})
    for hwnd in handles:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return len(handles)


def _browser_environment() -> dict[str, str]:
    """Return a clean environment for the browser.

    A frozen (PyInstaller) launcher exposes internal ``_PYI_*`` variables and
    may inject a bundled ``PYTHONPATH``. Browser subprocesses should not inherit
    any of that, so remove them while keeping the user's normal Windows env.
    """
    env = os.environ.copy()
    for key in list(env):
        upper = key.upper()
        if upper.startswith("_PYI") or upper.startswith("PYI_"):
            env.pop(key, None)
        elif upper in {
            "_MEIPASS2",
            "PYTHONHOME",
            "PYTHONPATH",
            "PYTHONSTARTUP",
            "PYTHONINSPECT",
            "PYTHONUSERBASE",
            "VIRTUAL_ENV",
        }:
            env.pop(key, None)
    return env


def find_app_browser() -> Path | None:
    override = os.environ.get("GHANIMA_BROWSER")
    if override and Path(override).is_file():
        return Path(override)
    candidates: list[Path] = []
    for env_name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env_name)
        if not base:
            continue
        for relative in (
            r"Microsoft\Edge\Application\msedge.exe",
            r"Google\Chrome\Application\chrome.exe",
        ):
            candidates.append(Path(base) / relative)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    for name in ("msedge", "chrome", "google-chrome"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def find_bundled_extension() -> Path | None:
    """Return the bundled auto-claim engine folder, if present."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parents[1]
    extension = base / "extension"
    if (extension / "manifest.json").is_file():
        return extension
    return None


def engine_fingerprint(extension_dir: Path) -> str:
    """Hash every bundled engine file except the per-run bridge secret."""
    if not extension_dir.is_dir():
        return ""
    digest = hashlib.sha256()
    for path in sorted(extension_dir.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(extension_dir).as_posix()
        if relative == "bridge-secret.json" or relative.startswith("bridge-secret.json."):
            continue
        if relative.endswith(".tmp"):
            continue
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        try:
            digest.update(path.read_bytes())
        except OSError:
            continue
    return digest.hexdigest()


def prepare_engine_cache(
    profile_dir: str | os.PathLike[str],
    extension_dir: str | os.PathLike[str],
    marker_path: str | os.PathLike[str],
) -> bool:
    """Drop a stale service-worker script cache once per bundled engine change.

    Chromium can keep running a cached service-worker script from an older
    unpacked engine even after the files change (a manifest version bump alone
    did not refresh it in testing). That leaves the dashboard talking to old
    bridge code, so the new verification steps never run. The dedicated
    browser profile belongs to Ghanima; removing its service-worker cache does
    not touch passwords, cookies or store sessions (those live elsewhere).

    Returns True when a cache directory was removed.
    """
    extension = Path(extension_dir)
    fingerprint = engine_fingerprint(extension)
    if not fingerprint:
        return False
    marker = Path(marker_path)
    previous = ""
    try:
        stored = json.loads(marker.read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            previous = str(stored.get("fingerprint") or "")
    except (OSError, ValueError):
        previous = ""
    if previous == fingerprint:
        return False
    cache_dir = Path(profile_dir) / "Default" / "Service Worker"
    cleared = False
    if cache_dir.exists():
        try:
            shutil.rmtree(cache_dir)
            cleared = True
        except OSError:
            LOGGER.exception("Could not clear the browser engine service-worker cache")
            return False  # retry on the next start; do not record this engine yet
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(
            json.dumps(
                {
                    "fingerprint": fingerprint,
                    "updated_at": int(time.time()),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    except OSError:
        LOGGER.exception("Could not write the engine cache marker")
    return cleared


def launch_app_window(
    url: str,
    profile_dir: str | os.PathLike[str],
    width: int = 1260,
    height: int = 780,
    *,
    minimized: bool = False,
) -> bool:
    """Open a dedicated-profile app window. Falls back to the default browser."""
    browser = find_app_browser()
    if browser is None:
        LOGGER.warning("No Edge/Chrome found; opening the UI in the default browser")
        try:
            return bool(webbrowser.open(url, new=2, autoraise=True))
        except Exception:
            LOGGER.exception("Default browser open failed")
            return False


    profile = Path(profile_dir)
    try:
        profile.mkdir(parents=True, exist_ok=True)
        # Suppress Chromium's first-run experience in this dedicated profile.
        try:
            (profile / "First Run").touch(exist_ok=True)
        except OSError:
            pass
        args = [
            str(browser),
            f"--app={url}",
            f"--user-data-dir={profile}",
            f"--window-size={width},{height}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--disable-background-mode",
            "--hide-crash-restore-bubble",
            "--disable-features=msEdgeFirstRunExperience,msEdgeSignin,msEdgeSidebarV2",
        ]
        if minimized:
            args.append("--start-minimized")
        extension = find_bundled_extension()
        if extension is not None:
            args.extend(
                [
                    f"--disable-extensions-except={extension}",
                    f"--load-extension={extension}",
                ]
            )
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            args,
            env=_browser_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
        return True
    except Exception:
        LOGGER.exception("App window launch failed; falling back to default browser")
        try:
            return bool(webbrowser.open(url, new=2, autoraise=True))
        except Exception:
            LOGGER.exception("Default browser open failed")
            return False


def launch_engine_host(
    url: str, profile_dir: str | os.PathLike[str], timeout: float = 15.0
) -> bool:
    """Keep a hidden/minimised browser window available for the claim engine.

    The visible dashboard can be closed while this window keeps the browser
    process (and the bundled extension's alarms) alive. It loads a minimal
    local page that only configures the engine bridge.
    """
    host_url = url.rstrip("/") + "/engine-host.html"
    existing = titled_windows({ENGINE_HOST_TITLE})
    if existing:
        for hwnd in existing:
            native = _native_windows()
            if native is not None:
                native[2].ShowWindow(hwnd, 0)
        return True
    if not launch_app_window(host_url, profile_dir, minimized=True):
        return False

    def hide_when_ready() -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            handles = titled_windows({ENGINE_HOST_TITLE})
            if handles:
                native = _native_windows()
                if native is not None:
                    for hwnd in handles:
                        native[2].ShowWindow(hwnd, 0)
                return
            time.sleep(0.25)
        LOGGER.warning("Engine host window was not found to hide (left minimised)")

    threading.Thread(target=hide_when_ready, name="ghanima-host-hide", daemon=True).start()
    return True


def open_or_focus_app_window(url: str, profile_dir: str | os.PathLike[str]) -> bool:
    """Reopen the dashboard, focusing an existing window when there is one."""
    if show_app_windows() > 0:
        return True
    return launch_app_window(url, profile_dir)


def close_ghanima_browser(
    profile_dir: str | os.PathLike[str], timeout: float = 15.0
) -> bool:
    """Close only the Edge/Chrome processes using Ghanima's dedicated profile."""
    if os.name != "nt":
        return False
    profile = str(Path(profile_dir).resolve()).replace("'", "''")
    script = (
        "$profile = '" + profile + "'; "
        "Get-CimInstance Win32_Process | Where-Object { "
        "($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') -and $_.CommandLine -and "
        "$_.CommandLine.IndexOf($profile, [System.StringComparison]::OrdinalIgnoreCase) -ge 0 "
        "} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            env=_browser_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return completed.returncode == 0
    except Exception:
        LOGGER.exception("Could not close Ghanima's browser profile")
        return False


def clear_store_sessions(profile_dir: str | os.PathLike[str]) -> list[str]:
    """Delete cookie/login/site data from Ghanima's profile, keeping the engine.

    The browser must be closed first. Preferences, the extension and its local
    extension settings are left in place so the bundled engine still loads.
    Returns the removed profile-relative paths.
    """
    profile = Path(profile_dir).resolve()
    targets = [
        "Default/Network/Cookies",
        "Default/Network/Cookies-journal",
        "Default/Cookies",
        "Default/Cookies-journal",
        "Default/Login Data",
        "Default/Login Data-journal",
        "Default/Login Data For Account",
        "Default/Login Data For Account-journal",
        "Default/Web Data",
        "Default/Web Data-journal",
        "Default/Session Storage",
        "Default/Local Storage",
        "Default/IndexedDB",
    ]
    removed: list[str] = []
    for relative in targets:
        target = profile / relative
        try:
            target.resolve(strict=False).relative_to(profile)
        except (OSError, ValueError):
            continue
        try:
            if target.is_dir():
                shutil.rmtree(target)
                removed.append(relative)
            elif target.exists():
                target.unlink()
                removed.append(relative)
        except OSError:
            LOGGER.warning("Could not remove session file %s", relative, exc_info=True)
    return removed
