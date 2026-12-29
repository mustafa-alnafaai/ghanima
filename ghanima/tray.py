"""Native Windows notification-area icon for background mode.

Uses only the standard library and Win32 APIs through ``ctypes`` so the
portable build does not need Pillow or an extra tray dependency.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import ctypes
import logging
import os
import threading
import time
from ctypes import wintypes
from pathlib import Path

LOGGER = logging.getLogger(__name__)

WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_COMMAND = 0x0111
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_NULL = 0x0000
WM_CONTEXTMENU = 0x007B
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

NIM_ADD = 0
NIM_DELETE = 2
NIF_MESSAGE = 0x1
NIF_ICON = 0x2
NIF_TIP = 0x4
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x10
LR_DEFAULTSIZE = 0x40

MF_STRING = 0
TPM_LEFTALIGN = 0x0000
TPM_RIGHTBUTTON = 0x0002
TPM_BOTTOMALIGN = 0x0020
TPM_RETURNCMD = 0x0100

ID_OPEN = 1001
ID_QUIT = 1002

if os.name == "nt":
    _LRESULT = ctypes.c_ssize_t
    _WNDPROC = ctypes.WINFUNCTYPE(
        _LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    )

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HANDLE),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
            ("guidItem", GUID),
            ("hBalloonIcon", wintypes.HANDLE),
        ]

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", _WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HANDLE),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HANDLE),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    _ole32 = ctypes.WinDLL("ole32", use_last_error=True)

    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    _user32.DefWindowProcW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    _user32.DefWindowProcW.restype = _LRESULT
    _user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    _user32.RegisterClassW.restype = wintypes.ATOM
    _user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.DestroyWindow.restype = wintypes.BOOL
    _user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
    ]
    _user32.GetMessageW.restype = ctypes.c_int
    _user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.PostQuitMessage.argtypes = [ctypes.c_int]
    _user32.PostMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    _user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.LoadImageW.restype = wintypes.HANDLE
    _user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    _user32.LoadIconW.restype = wintypes.HANDLE
    _user32.DestroyIcon.argtypes = [wintypes.HANDLE]
    _user32.CreatePopupMenu.restype = wintypes.HMENU
    _user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    _user32.AppendMenuW.restype = wintypes.BOOL
    _user32.TrackPopupMenu.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        ctypes.c_void_p,
    ]
    _user32.TrackPopupMenu.restype = wintypes.BOOL
    _user32.DestroyMenu.argtypes = [wintypes.HMENU]
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    _shell32.Shell_NotifyIconW.argtypes = [
        wintypes.DWORD,
        ctypes.POINTER(NOTIFYICONDATAW),
    ]
    _shell32.Shell_NotifyIconW.restype = wintypes.BOOL


class TrayIcon:
    """A notification-area icon with Open and Quit commands."""

    def __init__(
        self,
        *,
        tooltip: str,
        icon_path: str | os.PathLike[str],
        on_open,
        on_quit,
    ) -> None:
        self.tooltip = tooltip[:127]
        self.icon_path = str(icon_path)
        self._on_open = on_open
        self._on_quit = on_quit
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._hwnd: int | None = None
        self._class_name = f"GhanimaTray{os.getpid()}{id(self)}"
        self._wndproc_ref = None
        self.available = False

    def start(self, timeout: float = 4.0) -> bool:
        if os.name != "nt":
            return False
        if self._thread is not None:
            return self.available
        self._thread = threading.Thread(target=self._run, name="ghanima-tray", daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return self.available

    def stop(self, timeout: float = 4.0) -> None:
        hwnd = self._hwnd
        if os.name == "nt" and hwnd:
            try:
                _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                LOGGER.debug("Could not request tray shutdown", exc_info=True)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout)
            self._thread = None

    def _run(self) -> None:
        nid = NOTIFYICONDATAW()
        hwnd = None
        hicon = None
        file_icon = False
        try:
            try:
                _ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
            except Exception:
                LOGGER.debug("CoInitializeEx failed", exc_info=True)
            hinst = _kernel32.GetModuleHandleW(None)
            self._wndproc_ref = _WNDPROC(self._wndproc)
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc_ref
            wc.hInstance = hinst
            wc.lpszClassName = self._class_name
            _user32.RegisterClassW(ctypes.byref(wc))
            hwnd = _user32.CreateWindowExW(
                0, self._class_name, "Ghanima Tray", 0, 0, 0, 0, 0, None, None, hinst, None
            )
            if not hwnd:
                LOGGER.warning("Tray window creation failed: %s", ctypes.get_last_error())
                return
            self._hwnd = int(hwnd)
            load_flags = LR_LOADFROMFILE | LR_DEFAULTSIZE
            hicon = _user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0, load_flags)
            file_icon = bool(hicon)
            if not hicon:
                hicon = _user32.LoadIconW(None, ctypes.c_void_p(32512))
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = hwnd
            nid.uID = 1
            nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = WM_TRAY
            nid.hIcon = hicon
            nid.szTip = self.tooltip
            added = False
            last_error = 0
            for _attempt in range(5):
                if _shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
                    added = True
                    break
                last_error = ctypes.get_last_error()
                time.sleep(0.6)
            if not added:
                LOGGER.warning(
                    "Shell_NotifyIconW(NIM_ADD) failed: %s (hwnd=%s, hicon=%s, file_icon=%s)",
                    last_error, hwnd, hicon, file_icon,
                )
                _user32.DestroyWindow(hwnd)
                return
            self.available = True
            self._ready.set()
            msg = wintypes.MSG()
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                _user32.TranslateMessage(ctypes.byref(msg))
                _user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            LOGGER.exception("Tray thread failed")
        finally:
            self._ready.set()
            self.available = False
            if hwnd:
                try:
                    _shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
                except Exception:
                    pass
                try:
                    _user32.DestroyWindow(hwnd)
                except Exception:
                    pass
            if hicon:
                try:
                    _user32.DestroyIcon(hicon)
                except Exception:
                    pass
            self._hwnd = None

    def _invoke(self, callback) -> None:
        try:
            threading.Thread(target=callback, daemon=True).start()
        except Exception:
            LOGGER.exception("Could not start tray action")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = int(lparam) & 0xFFFF
                if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self._invoke(self._on_open)
                    return 0
                if event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._show_menu(hwnd)
                    return 0
            if msg == WM_COMMAND:
                command = int(wparam) & 0xFFFF
                if command == ID_OPEN:
                    self._invoke(self._on_open)
                    return 0
                if command == ID_QUIT:
                    self._invoke(self._on_quit)
                    return 0
            if msg == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                _user32.PostQuitMessage(0)
                return 0
        except Exception:
            LOGGER.exception("Tray window procedure failed")
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self, hwnd) -> None:
        menu = _user32.CreatePopupMenu()
        if not menu:
            return
        try:
            _user32.AppendMenuW(menu, MF_STRING, ID_OPEN, "Open Ghanima")
            _user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "Quit Ghanima")
            point = POINT()
            _user32.GetCursorPos(ctypes.byref(point))
            _user32.SetForegroundWindow(hwnd)
            command = _user32.TrackPopupMenu(
                menu,
                TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON | TPM_RETURNCMD,
                point.x,
                point.y,
                0,
                hwnd,
                None,
            )
            _user32.PostMessageW(hwnd, WM_NULL, 0, 0)
            if command == ID_OPEN:
                self._invoke(self._on_open)
            elif command == ID_QUIT:
                self._invoke(self._on_quit)
        finally:
            _user32.DestroyMenu(menu)


__all__ = ["TrayIcon"]
