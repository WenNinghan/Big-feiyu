"""On-demand privacy-safe active-window capture for 鲸鲸's Multimodal Vision Peek.

Strictly NEVER runs automatically in the background! Only captures a single
in-memory JPEG (max 1024px) when the user explicitly clicks "👀 偷看我屏幕"
or asks 鲸鲸 to look at their screen/error.
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt
import io
import os
from typing import Optional

from PIL import Image, ImageGrab

user32 = ctypes.windll.user32
GW_HWNDNEXT = 2
SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def _window_info(hwnd: int) -> tuple[int, str, str, Optional[tuple[int, int, int, int]]]:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls_b = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, cls_b, 128)
    title_b = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, title_b, 256)
    rect = wt.RECT()
    ok = bool(user32.GetWindowRect(hwnd, ctypes.byref(rect)))
    box = (rect.left, rect.top, rect.right, rect.bottom) if ok else None
    return int(pid.value), cls_b.value, title_b.value.strip(), box


def find_user_top_window() -> tuple[str, Optional[tuple[int, int, int, int]]]:
    """Find the topmost real user application window (skipping 鲸鲸's own windows)."""
    own_pid = os.getpid()
    hwnd = int(user32.GetForegroundWindow() or 0)
    visited = 0
    while hwnd and visited < 64:
        visited += 1
        if bool(user32.IsWindowVisible(hwnd)) and not bool(user32.IsIconic(hwnd)):
            pid, cls_name, title, box = _window_info(hwnd)
            if pid != own_pid and cls_name not in SKIP_CLASSES and title and box:
                w = box[2] - box[0]
                h = box[3] - box[1]
                if w >= 240 and h >= 180:
                    return title, box
        hwnd = int(user32.GetWindow(hwnd, GW_HWNDNEXT) or 0)
    return "桌面", None


def _qt_grab_image(bbox: Optional[tuple[int, int, int, int]]) -> Optional[Image.Image]:
    """Primary capture path via Qt's native Windows DWM/GDI screen grabber (fast & DPI-safe)."""
    try:
        from PySide6 import QtCore, QtGui

        app = QtGui.QGuiApplication.instance()
        screen = QtGui.QGuiApplication.primaryScreen() if app is not None else None
        if screen is None:
            return None
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            pm = screen.grabWindow(0, int(x0), int(y0), max(1, int(x1 - x0)), max(1, int(y1 - y0)))
        else:
            pm = screen.grabWindow(0)
        if pm.isNull():
            return None
        ba = QtCore.QByteArray()
        qbuf = QtCore.QBuffer(ba)
        qbuf.open(QtCore.QIODevice.WriteOnly)
        pm.save(qbuf, "PNG")
        qbuf.close()
        return Image.open(io.BytesIO(bytes(ba)))
    except Exception:
        return None


def capture_screen_for_vision(max_side: int = 1024, quality: int = 76) -> tuple[str, str, int, int]:
    """Capture user's topmost real app window (or primary screen) to an in-memory base64 JPEG.

    Returns: (base64_jpeg, window_title, width, height)
    """
    title, box = find_user_top_window()
    clamped_box: Optional[tuple[int, int, int, int]] = None
    if box is not None:
        x0, y0, x1, y1 = box
        sw = int(user32.GetSystemMetrics(0))
        sh = int(user32.GetSystemMetrics(1))
        cx0 = max(0, min(sw - 10, x0))
        cy0 = max(0, min(sh - 10, y0))
        cx1 = max(cx0 + 10, min(sw, x1))
        cy1 = max(cy0 + 10, min(sh, y1))
        if (cx1 - cx0) >= 200 and (cy1 - cy0) >= 140:
            clamped_box = (cx0, cy0, cx1, cy1)

    img: Optional[Image.Image] = _qt_grab_image(clamped_box)
    if img is None and clamped_box is not None:
        try:
            img = ImageGrab.grab(bbox=clamped_box, all_screens=False)
        except Exception:
            img = None
    if img is None:
        img = _qt_grab_image(None)
    if img is None:
        img = ImageGrab.grab(all_screens=False)

    img = img.convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        w, h = img.size

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return b64, title, w, h
