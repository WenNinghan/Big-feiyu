"""Zero-overhead Fullscreen Game / Video / Presentation Auto-Hide Guard for Windows.

Uses Win32 `SHQueryUserNotificationState` + foreground monitor coverage check
(strictly ignoring Windows Desktop & our own PID) to auto-hide 鲸鲸 smoothly
when the user plays fullscreen games, watches fullscreen video, or shares PPT slides.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import time
from typing import Optional

from PySide6 import QtCore

shell32 = ctypes.windll.shell32
user32 = ctypes.windll.user32

# QUERY_USER_NOTIFICATION_STATE values
QUNS_NOT_PRESENT = 1
QUNS_BUSY = 2
QUNS_RUNNING_D3D_FULL_SCREEN = 3
QUNS_PRESENTATION_MODE = 4
QUNS_ACCEPTS_NOTIFICATIONS = 5
QUNS_QUIET_TIME = 6
QUNS_APP = 7

MONITOR_DEFAULTTONEAREST = 2
DESKTOP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", wt.RECT),
        ("rcWork", wt.RECT),
        ("dwFlags", wt.DWORD),
    ]


def _get_fg_app_info() -> tuple[int, int, str, str, Optional[wt.RECT]]:
    hwnd = int(user32.GetForegroundWindow() or 0)
    if not hwnd:
        return 0, 0, "", "", None
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls_buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, cls_buf, 128)
    title_buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, title_buf, 256)
    rect = wt.RECT()
    ok = bool(user32.GetWindowRect(hwnd, ctypes.byref(rect)))
    return hwnd, int(pid.value), cls_buf.value, title_buf.value.strip(), (rect if ok else None)


def is_fullscreen_active(own_pid: int) -> tuple[bool, str]:
    """Return (is_fullscreen, active_app_title) with near-zero CPU cost."""
    hwnd, pid, cls_name, title, rect = _get_fg_app_info()
    if not hwnd or pid == own_pid or cls_name in DESKTOP_CLASSES:
        return False, ""

    # 1. Official Windows notification state (catches D3D fullscreen games, PPT slideshows, fullscreen browsers!)
    state = ctypes.c_int(0)
    try:
        hr = shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if hr == 0 and state.value in (QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE):
            return True, title or "全屏应用"
    except Exception:
        pass

    # 2. Geometric fullscreen check (covers borderless windowed games, Bilibili/YouTube/Netflix fullscreen)
    if rect is not None and bool(user32.IsWindowVisible(hwnd)):
        # Also ignore minimized/cloaked or tiny windows
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w >= 640 and h >= 480:
            hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
            if hmon:
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    mr = mi.rcMonitor
                    mw = mr.right - mr.left
                    mh = mr.bottom - mr.top
                    # Window covers entire physical monitor including taskbar (true fullscreen, NOT maximized!)
                    if (
                        rect.left <= mr.left + 2
                        and rect.top <= mr.top + 2
                        and rect.right >= mr.right - 2
                        and rect.bottom >= mr.bottom - 2
                        and w >= mw - 4
                        and h >= mh - 4
                    ):
                        # Exclude explorer/taskbar/UWP desktop host
                        if cls_name not in ("ApplicationFrameWindow", "Windows.UI.Core.CoreWindow") or bool(title):
                            return True, title or "全屏视频/游戏"
    return False, ""


class FullscreenAutoHideGuard(QtCore.QObject):
    """Emits clean signals when user enters/exits fullscreen game or video."""

    fullscreen_entered = QtCore.Signal(str)
    fullscreen_exited = QtCore.Signal(str, float)

    def __init__(self, enabled: bool = True, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self.enabled = enabled
        self._own_pid = os.getpid()
        self._in_fullscreen = False
        self._fs_app = ""
        self._fs_enter_ts = 0.0
        self._miss_streak = 0

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(1400)
        self._timer.timeout.connect(self._poll)

    @property
    def is_hidden_for_fullscreen(self) -> bool:
        return self._in_fullscreen

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled and self._in_fullscreen:
            dur = max(0.0, time.monotonic() - self._fs_enter_ts)
            app = self._fs_app
            self._in_fullscreen = False
            self._fs_app = ""
            self.fullscreen_exited.emit(app, dur)

    def _poll(self) -> None:
        if not self.enabled:
            return
        fs, app_name = is_fullscreen_active(self._own_pid)
        if fs:
            self._miss_streak = 0
            if not self._in_fullscreen:
                self._in_fullscreen = True
                self._fs_app = app_name
                self._fs_enter_ts = time.monotonic()
                self.fullscreen_entered.emit(app_name)
        else:
            if self._in_fullscreen:
                # Require 2 consecutive non-fullscreen checks (~2.8s) to ignore Alt-Tab flicker
                self._miss_streak += 1
                if self._miss_streak >= 2:
                    dur = max(0.0, time.monotonic() - self._fs_enter_ts)
                    app = self._fs_app
                    self._in_fullscreen = False
                    self._fs_app = ""
                    self._miss_streak = 0
                    self.fullscreen_exited.emit(app, dur)
