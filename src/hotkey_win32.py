"""System-wide Win32 global hotkey manager integrated cleanly into PySide6."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from PySide6 import QtCore

user32 = ctypes.windll.user32

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

MOD_MAP = {
    "Alt": MOD_ALT,
    "Ctrl": MOD_CONTROL,
    "Control": MOD_CONTROL,
    "Shift": MOD_SHIFT,
    "Win": MOD_WIN,
}


def key_to_vk(key: str) -> int:
    k = key.strip().upper()
    if len(k) == 1 and ("A" <= k <= "Z" or "0" <= k <= "9"):
        return ord(k)
    special = {
        "SPACE": 0x20,
        "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73,
        "F5": 0x74, "F6": 0x75, "F7": 0x76, "F8": 0x77,
        "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
        "TAB": 0x09,
        "`": 0xC0,
    }
    return special.get(k, ord("J"))


class GlobalHotkeyFilter(QtCore.QAbstractNativeEventFilter, QtCore.QObject):
    """Receives WM_HOTKEY messages system-wide and emits a Qt signal."""

    triggered = QtCore.Signal(int)

    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        QtCore.QObject.__init__(self, parent)
        QtCore.QAbstractNativeEventFilter.__init__(self)
        self._registered_ids: set[int] = set()

    def register(self, hotkey_id: int, modifiers: list[str], key: str) -> bool:
        self.unregister(hotkey_id)
        mod_flags = MOD_NOREPEAT
        for m in modifiers:
            mod_flags |= MOD_MAP.get(m, 0)
        vk = key_to_vk(key)
        ok = bool(user32.RegisterHotKey(None, hotkey_id, mod_flags, vk))
        if ok:
            self._registered_ids.add(hotkey_id)
        return ok

    def unregister(self, hotkey_id: int) -> None:
        if hotkey_id in self._registered_ids:
            user32.UnregisterHotKey(None, hotkey_id)
            self._registered_ids.discard(hotkey_id)

    def unregister_all(self) -> None:
        for hid in list(self._registered_ids):
            user32.UnregisterHotKey(None, hid)
        self._registered_ids.clear()

    def nativeEventFilter(self, event_type, message):  # type: ignore[override]
        try:
            if bytes(event_type) == b"windows_generic_MSG":
                msg = wt.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam in self._registered_ids:
                    self.triggered.emit(int(msg.wParam))
                    return True, 0
        except Exception:
            pass
        return False, 0
