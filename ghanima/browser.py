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
import time
import webbrowser
from pathlib import Path

LOGGER = logging.getLogger(__name__)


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
