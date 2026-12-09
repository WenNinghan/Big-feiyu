"""Zero-CPU event-driven Windows Foreground App & Tab Switch Watcher (Win32 SetWinEventHook).

Instead of expensive polling or screen capture, Windows natively notifies this watcher ONLY when:
1. EVENT_SYSTEM_FOREGROUND (0x0003): user switches to a different app or returns to Desktop
2. EVENT_OBJECT_NAMECHANGE (0x800C): the current foreground window changes title (e.g. browser/IDE tab switch!)

Idle CPU cost: 0.00%. Latency on app switch: instant (debounced 450ms to skip rapid Alt+Tab noise).
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os

from PySide6 import QtCore

user32 = ctypes.windll.user32

EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_OBJECT_NAMECHANGE = 0x800C
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002
OBJID_WINDOW = 0

WinEventProcType = ctypes.WINFUNCTYPE(
    None,
    wt.HANDLE,  # hWinEventHook
    wt.DWORD,   # event
    wt.HWND,    # hwnd
    wt.LONG,    # idObject
    wt.LONG,    # idChild
    wt.DWORD,   # dwEventThread
    wt.DWORD,   # dwmsEventTime
)

user32.SetWinEventHook.argtypes = [
    wt.DWORD, wt.DWORD, wt.HMODULE, WinEventProcType, wt.DWORD, wt.DWORD, wt.DWORD
]
user32.SetWinEventHook.restype = wt.HANDLE
user32.UnhookWinEvent.argtypes = [wt.HANDLE]
user32.UnhookWinEvent.restype = wt.BOOL


class WinEventAppWatcher(QtCore.QObject):
    """Installs lightweight Win32 hooks on the Qt GUI thread; emits `active_context_changed` debounced."""

    # Emits (hwnd: int, reason: str) where reason is 'foreground' | 'title_change'
    active_context_changed = QtCore.Signal(int, str)

    def __init__(self, debounce_ms: int = 480, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self.own_pid = os.getpid()
        self._hook_fg: int = 0
        self._hook_name: int = 0
        self._pending_hwnd: int = 0
        self._pending_reason: str = "foreground"
        self._last_emitted_sig: tuple[int, str] = (0, "")

        # Keep strong reference to ctypes callback so GC never collects it!
        self._cb_ref = WinEventProcType(self._on_win_event)

        self._debounce = QtCore.QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(debounce_ms)
        self._debounce.timeout.connect(self._flush_event)

    def start(self) -> bool:
        flags = WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS
        self._hook_fg = int(
            user32.SetWinEventHook(
                EVENT_SYSTEM_FOREGROUND,
                EVENT_SYSTEM_FOREGROUND,
                0,
                self._cb_ref,
                0,
                0,
                flags,
            )
            or 0
        )
        self._hook_name = int(
            user32.SetWinEventHook(
                EVENT_OBJECT_NAMECHANGE,
                EVENT_OBJECT_NAMECHANGE,
                0,
                self._cb_ref,
                0,
                0,
                flags,
            )
            or 0
        )
        return bool(self._hook_fg)

    def stop(self) -> None:
        self._debounce.stop()
        if self._hook_fg:
            user32.UnhookWinEvent(self._hook_fg)
            self._hook_fg = 0
        if self._hook_name:
            user32.UnhookWinEvent(self._hook_name)
            self._hook_name = 0

    def _on_win_event(
        self,
        _hook: int,
        event: int,
        hwnd: int,
        id_object: int,
        id_child: int,
        _thread: int,
        _time: int,
    ) -> None:
        if not hwnd:
            return
        if event == EVENT_SYSTEM_FOREGROUND:
            self._pending_hwnd = int(hwnd)
            self._pending_reason = "foreground"
            self._debounce.start()
        elif event == EVENT_OBJECT_NAMECHANGE:
            # Only react to top-level window title changes of the CURRENT foreground window (zero noise!)
            if id_object == OBJID_WINDOW and id_child == 0 and int(hwnd) == int(user32.GetForegroundWindow()):
                self._pending_hwnd = int(hwnd)
                if self._pending_reason != "foreground":
                    self._pending_reason = "title_change"
                self._debounce.start()

    def _flush_event(self) -> None:
        hwnd = self._pending_hwnd or int(user32.GetForegroundWindow())
        reason = self._pending_reason
        self._pending_reason = "title_change"
        if not hwnd:
            return
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == self.own_pid:
            return
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        sig = (hwnd, buf.value.strip())
        if sig == self._last_emitted_sig:
            return
        self._last_emitted_sig = sig
        self.active_context_changed.emit(hwnd, reason)
