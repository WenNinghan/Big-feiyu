"""Native Windows Desktop real-icon scanner, occlusion filter, and 32-bit live icon mover.

Strictly interacts with REAL Windows Desktop SysListView32 icons (ZERO fake drawn icons):
- Always queries live current icon positions & names (reflects user additions/renames/moves immediately)
- Performs exact Z-order window occlusion checking so JingJing NEVER interacts with desktop icons
  covered behind open applications (Chrome, VS Code, WeChat, etc.)
- Uses native LVM_SETITEMPOSITION32 (with safe temporary LVS_EX_SNAPTOGRID suspend/restore) +
  LVM_SETITEMSTATE (native selection highlight) + LVM_REDRAWITEMS so real desktop icons physically
  glide smoothly when dragged and bounce/wiggle elastically when stomped/climbed/leaned on!
- Always preserves original icon coordinates & Snap-to-Grid flags for guaranteed clean restoration.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import threading
import time
from dataclasses import dataclass
from typing import Optional

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi

# Win32 ListView & Window constants
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
LVS_AUTOARRANGE = 0x0100
LVS_EX_SNAPTOGRID = 0x00080000

LVM_GETITEMCOUNT = 0x1004
LVM_GETITEMRECT = 0x100E
LVM_SETITEMPOSITION = 0x100F
LVM_GETITEMPOSITION = 0x1010
LVM_REDRAWITEMS = 0x1015
LVM_SETITEMSTATE = 0x102B
LVM_SETITEMPOSITION32 = 0x1031
LVM_SETEXTENDEDLISTVIEWSTYLE = 0x1036
LVM_GETEXTENDEDLISTVIEWSTYLE = 0x1037
LVM_GETITEMTEXTW = 0x1073

LVIR_BOUNDS = 0
LVIF_STATE = 0x0008
LVIS_FOCUSED = 0x0001
LVIS_SELECTED = 0x0002

PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

# 64-bit safe ctypes signatures
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL
kernel32.VirtualAllocEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD, wt.DWORD]
kernel32.VirtualAllocEx.restype = ctypes.c_void_p
kernel32.VirtualFreeEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD]
kernel32.VirtualFreeEx.restype = wt.BOOL
kernel32.ReadProcessMemory.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
]
kernel32.ReadProcessMemory.restype = wt.BOOL
kernel32.WriteProcessMemory.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
]
kernel32.WriteProcessMemory.restype = wt.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)
]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL

user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wt.LONG


class LVITEMW64(ctypes.Structure):
    _fields_ = [
        ("mask", wt.UINT),
        ("iItem", ctypes.c_int),
        ("iSubItem", ctypes.c_int),
        ("state", wt.UINT),
        ("stateMask", wt.UINT),
        ("pszText", ctypes.c_uint64),
        ("cchTextMax", ctypes.c_int),
        ("iImage", ctypes.c_int),
        ("lParam", ctypes.c_int64),
        ("iIndent", ctypes.c_int),
        ("iGroupId", ctypes.c_int),
        ("cColumns", wt.UINT),
        ("puColumns", ctypes.c_uint64),
        ("piColFmt", ctypes.c_uint64),
        ("iGroup", ctypes.c_int),
    ]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


@dataclass
class DesktopIcon:
    index: int
    name: str
    x: int              # Logical Qt screen coordinates (top-left)
    y: int
    width: int
    height: int
    client_x: int = 0   # Raw SysListView32 client coordinates (physical px)
    client_y: int = 0
    is_visible: bool = True

    @property
    def center_x(self) -> int:
        return self.x + self.width // 2

    @property
    def center_y(self) -> int:
        return self.y + self.height // 2

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


@dataclass
class AppWindow:
    hwnd: int
    title: str
    process_name: str
    left: int
    top: int
    right: int
    bottom: int
    is_maximized: bool = False

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)


def _get_class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _get_window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(min(length + 1, 512))
    user32.GetWindowTextW(hwnd, buf, len(buf))
    return buf.value


def _get_process_name(hwnd: int) -> str:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wt.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
    finally:
        kernel32.CloseHandle(hproc)
    return ""


def get_user_idle_seconds() -> float:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if user32.GetLastInputInfo(ctypes.byref(lii)):
        tick = kernel32.GetTickCount()
        elapsed_ms = (tick - lii.dwTime) & 0xFFFFFFFF
        return elapsed_ms / 1000.0
    return 0.0


def find_desktop_listview() -> int:
    """Locate Windows Desktop SysListView32 across Windows 10 & 11 (including 24H2+)."""
    found: list[int] = []

    def search_children(parent_hwnd: int) -> None:
        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def child_cb(ch: int, _lp: int) -> bool:
            if _get_class_name(ch) == "SHELLDLL_DefView":
                lv = user32.FindWindowExW(ch, 0, "SysListView32", None)
                if lv:
                    found.append(lv)
                    return False
            return True

        user32.EnumChildWindows(parent_hwnd, child_cb, 0)

    progman = user32.FindWindowW("Progman", None)
    if progman:
        dv = user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None)
        if dv:
            lv = user32.FindWindowExW(dv, 0, "SysListView32", None)
            if lv:
                return lv
        search_children(progman)
        if found:
            return found[0]

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def top_cb(hwnd: int, _lp: int) -> bool:
        if _get_class_name(hwnd) == "WorkerW":
            dv = user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None)
            if dv:
                lv = user32.FindWindowExW(dv, 0, "SysListView32", None)
                if lv:
                    found.append(lv)
                    return False
        return True

    user32.EnumWindows(top_cb, 0)
    return found[0] if found else 0


class DesktopScanner:
    """Real-time native Windows Desktop icon & window occlusion scanner + real icon physics driver."""

    def __init__(self, dpi_scale: float = 1.0) -> None:
        self.dpi_scale = max(0.5, float(dpi_scale))
        self.own_pid = os.getpid()
        # Map icon_index -> (orig_client_x, orig_client_y, name) for safe restoration
        self._moved_originals: dict[int, tuple[int, int, str]] = {}
        self._snap_was_enabled: Optional[bool] = None
        self._lock = threading.Lock()

    def set_dpi_scale(self, scale: float) -> None:
        self.dpi_scale = max(0.5, float(scale))

    def is_auto_arrange_enabled(self) -> bool:
        lv = find_desktop_listview()
        if not lv:
            return False
        style = user32.GetWindowLongW(lv, GWL_STYLE)
        return bool(style & LVS_AUTOARRANGE)

    def suspend_snap_to_grid(self) -> None:
        """Temporarily pause LVS_EX_SNAPTOGRID so real desktop icons glide pixel-by-pixel smoothly."""
        lv = find_desktop_listview()
        if not lv:
            return
        with self._lock:
            if self._snap_was_enabled is None:
                ex = int(user32.SendMessageW(lv, LVM_GETEXTENDEDLISTVIEWSTYLE, 0, 0))
                self._snap_was_enabled = bool(ex & LVS_EX_SNAPTOGRID)
                if self._snap_was_enabled:
                    user32.SendMessageW(lv, LVM_SETEXTENDEDLISTVIEWSTYLE, LVS_EX_SNAPTOGRID, 0)

    def restore_snap_to_grid(self) -> None:
        """Restore the user's exact original Snap-to-Grid desktop preference."""
        lv = find_desktop_listview()
        with self._lock:
            if self._snap_was_enabled and lv:
                user32.SendMessageW(lv, LVM_SETEXTENDEDLISTVIEWSTYLE, LVS_EX_SNAPTOGRID, LVS_EX_SNAPTOGRID)
            self._snap_was_enabled = None

    def scan_desktop_icons(self, max_icons: int = 120, filter_occluded: bool = True) -> list[DesktopIcon]:
        """Always perform a fresh LIVE scan of Windows Desktop icons (+ Z-order occlusion filter)."""
        lv = find_desktop_listview()
        if not lv:
            return []

        count = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
        if count <= 0:
            return []

        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(lv, ctypes.byref(pid))
        if not pid.value:
            return []

        hproc = kernel32.OpenProcess(
            PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, False, pid.value
        )
        if not hproc:
            return []

        p_rect = p_pt = p_item = p_text = None
        icons: list[DesktopIcon] = []
        scale = self.dpi_scale

        try:
            p_rect = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(wt.RECT), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
            p_pt = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(wt.POINT), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
            p_item = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(LVITEMW64), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
            p_text = kernel32.VirtualAllocEx(hproc, None, 520, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
            if not all((p_rect, p_pt, p_item, p_text)):
                return []

            written = ctypes.c_size_t()
            read_sz = ctypes.c_size_t()

            for idx in range(min(count, max_icons)):
                user32.SendMessageW(lv, LVM_GETITEMPOSITION, idx, p_pt)
                pt_cli = wt.POINT()
                kernel32.ReadProcessMemory(hproc, p_pt, ctypes.byref(pt_cli), ctypes.sizeof(wt.POINT), ctypes.byref(read_sz))

                rect_req = wt.RECT(LVIR_BOUNDS, 0, 0, 0)
                kernel32.WriteProcessMemory(hproc, p_rect, ctypes.byref(rect_req), ctypes.sizeof(wt.RECT), ctypes.byref(written))
                ok_rect = user32.SendMessageW(lv, LVM_GETITEMRECT, idx, p_rect)

                if ok_rect:
                    rc = wt.RECT()
                    kernel32.ReadProcessMemory(hproc, p_rect, ctypes.byref(rc), ctypes.sizeof(wt.RECT), ctypes.byref(read_sz))
                    pt_tl = wt.POINT(rc.left, rc.top)
                    pt_br = wt.POINT(rc.right, rc.bottom)
                    user32.ClientToScreen(lv, ctypes.byref(pt_tl))
                    user32.ClientToScreen(lv, ctypes.byref(pt_br))
                    x = int(pt_tl.x / scale)
                    y = int(pt_tl.y / scale)
                    w = max(52, int((pt_br.x - pt_tl.x) / scale))
                    h = max(56, int((pt_br.y - pt_tl.y) / scale))
                else:
                    pt_sc = wt.POINT(pt_cli.x, pt_cli.y)
                    user32.ClientToScreen(lv, ctypes.byref(pt_sc))
                    x = int(pt_sc.x / scale)
                    y = int(pt_sc.y / scale)
                    w, h = 76, 86

                lvi = LVITEMW64()
                lvi.iSubItem = 0
                lvi.pszText = p_text
                lvi.cchTextMax = 256
                kernel32.WriteProcessMemory(hproc, p_item, ctypes.byref(lvi), ctypes.sizeof(LVITEMW64), ctypes.byref(written))
                user32.SendMessageW(lv, LVM_GETITEMTEXTW, idx, p_item)

                tbuf = ctypes.create_unicode_buffer(256)
                kernel32.ReadProcessMemory(hproc, p_text, tbuf, 512, ctypes.byref(read_sz))
                name = tbuf.value.strip()
                if name and w > 0 and h > 0 and x >= -30 and y >= -30:
                    icons.append(
                        DesktopIcon(
                            index=idx,
                            name=name,
                            x=x,
                            y=y,
                            width=w,
                            height=h,
                            client_x=pt_cli.x,
                            client_y=pt_cli.y,
                        )
                    )
        except Exception:
            pass
        finally:
            for ptr in (p_rect, p_pt, p_item, p_text):
                if ptr:
                    kernel32.VirtualFreeEx(hproc, ptr, 0, MEM_RELEASE)
            kernel32.CloseHandle(hproc)

        if not filter_occluded:
            return icons

        # Exact Z-order occlusion filter: hide any desktop icon covered by an open application window!
        open_windows = self.scan_visible_windows(max_windows=24)
        visible_icons: list[DesktopIcon] = []
        for ic in icons:
            covered = False
            cx, cy = ic.center_x, ic.center_y
            for w in open_windows:
                if w.left <= cx <= w.right and w.top <= cy <= w.bottom:
                    covered = True
                    break
            ic.is_visible = not covered
            if ic.is_visible:
                visible_icons.append(ic)
        return visible_icons

    def _set_icon_client_pos32(self, lv: int, index: int, cx: int, cy: int) -> bool:
        """Move real desktop icon via 32-bit LVM_SETITEMPOSITION32 in explorer.exe address space."""
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(lv, ctypes.byref(pid))
        if not pid.value:
            return False
        hproc = kernel32.OpenProcess(
            PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, False, pid.value
        )
        if not hproc:
            return False
        p_pt = None
        try:
            p_pt = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(wt.POINT), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
            if not p_pt:
                return False
            pt = wt.POINT(int(cx), int(cy))
            written = ctypes.c_size_t()
            kernel32.WriteProcessMemory(hproc, p_pt, ctypes.byref(pt), ctypes.sizeof(wt.POINT), ctypes.byref(written))
            user32.SendMessageW(lv, LVM_SETITEMPOSITION32, index, p_pt)
            user32.SendMessageW(lv, LVM_REDRAWITEMS, index, index)
            user32.UpdateWindow(lv)
            return True
        except Exception:
            return False
        finally:
            if p_pt:
                kernel32.VirtualFreeEx(hproc, p_pt, 0, MEM_RELEASE)
            kernel32.CloseHandle(hproc)

    def get_live_icon_screen_pos(self, index: int) -> Optional[tuple[float, float, int, int]]:
        """Read back an icon's ACTUAL live screen (logical_x, logical_y, client_x, client_y)."""
        lv = find_desktop_listview()
        if not lv:
            return None
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(lv, ctypes.byref(pid))
        hproc = kernel32.OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, False, pid.value)
        if not hproc:
            return None
        p_pt = None
        try:
            p_pt = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(wt.POINT), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
            if not p_pt:
                return None
            user32.SendMessageW(lv, LVM_GETITEMPOSITION, index, p_pt)
            pt_cli = wt.POINT()
            read_sz = ctypes.c_size_t()
            kernel32.ReadProcessMemory(hproc, p_pt, ctypes.byref(pt_cli), ctypes.sizeof(wt.POINT), ctypes.byref(read_sz))
            pt_sc = wt.POINT(pt_cli.x, pt_cli.y)
            user32.ClientToScreen(lv, ctypes.byref(pt_sc))
            return (pt_sc.x / self.dpi_scale, pt_sc.y / self.dpi_scale, pt_cli.x, pt_cli.y)
        except Exception:
            return None
        finally:
            if p_pt:
                kernel32.VirtualFreeEx(hproc, p_pt, 0, MEM_RELEASE)
            kernel32.CloseHandle(hproc)

    def set_icon_selected(self, index: int, selected: bool) -> None:
        """Toggle Windows' native translucent selection highlight glow on a real desktop icon."""
        lv = find_desktop_listview()
        if not lv:
            return
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(lv, ctypes.byref(pid))
        hproc = kernel32.OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, False, pid.value)
        if not hproc:
            return
        p_item = None
        try:
            p_item = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(LVITEMW64), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
            if not p_item:
                return
            lvi = LVITEMW64()
            lvi.mask = LVIF_STATE
            lvi.stateMask = LVIS_SELECTED | LVIS_FOCUSED
            lvi.state = (LVIS_SELECTED | LVIS_FOCUSED) if selected else 0
            written = ctypes.c_size_t()
            kernel32.WriteProcessMemory(hproc, p_item, ctypes.byref(lvi), ctypes.sizeof(LVITEMW64), ctypes.byref(written))
            user32.SendMessageW(lv, LVM_SETITEMSTATE, index, p_item)
            user32.SendMessageW(lv, LVM_REDRAWITEMS, index, index)
        except Exception:
            pass
        finally:
            if p_item:
                kernel32.VirtualFreeEx(hproc, p_item, 0, MEM_RELEASE)
            kernel32.CloseHandle(hproc)

    def move_real_icon_to_screen(self, icon: DesktopIcon, logical_x: float, logical_y: float) -> Optional[tuple[float, float]]:
        """Move the REAL native Windows desktop icon via LVM_SETITEMPOSITION32.

        Returns the ACTUAL live (logical_x, logical_y) read back from Windows Explorer,
        or None if desktop ListView is unavailable or Auto-Arrange is enabled.
        """
        lv = find_desktop_listview()
        if not lv:
            return None
        if self.is_auto_arrange_enabled():
            return None

        if icon.index not in self._moved_originals:
            live = self.get_live_icon_screen_pos(icon.index)
            if live:
                self._moved_originals[icon.index] = (live[2], live[3], icon.name)
            else:
                self._moved_originals[icon.index] = (icon.client_x, icon.client_y, icon.name)

        self.suspend_snap_to_grid()

        pt = wt.POINT(int(round(logical_x * self.dpi_scale)), int(round(logical_y * self.dpi_scale)))
        user32.ScreenToClient(lv, ctypes.byref(pt))
        cx = max(0, pt.x)
        cy = max(0, pt.y)

        if not self._set_icon_client_pos32(lv, icon.index, cx, cy):
            return None

        live_after = self.get_live_icon_screen_pos(icon.index)
        if live_after:
            return (live_after[0], live_after[1])
        return (logical_x, logical_y)

    def bounce_real_icon_async(self, icon: DesktopIcon, dx_px: int = 0, dy_px: int = 7) -> None:
        """Physically depress/wiggle a REAL desktop icon briefly and spring it right back!

        Creates the tactile feel of JingJing landing on, climbing, or leaning against a real icon.
        """
        if self.is_auto_arrange_enabled():
            # Even under Auto-Arrange, still pulse the native Windows selection glow briefly!
            def _glow_only() -> None:
                self.set_icon_selected(icon.index, True)
                time.sleep(0.26)
                self.set_icon_selected(icon.index, False)
            threading.Thread(target=_glow_only, daemon=True).start()
            return

        def _worker() -> None:
            lv = find_desktop_listview()
            if not lv:
                return
            live = self.get_live_icon_screen_pos(icon.index)
            if not live:
                return
            ox, oy = live[2], live[3]
            sdx = int(round(dx_px * self.dpi_scale))
            sdy = int(round(dy_px * self.dpi_scale))
            self.suspend_snap_to_grid()
            self.set_icon_selected(icon.index, True)
            try:
                # 3-step damped elastic spring impulse on the REAL desktop icon!
                for factor, pause in ((1.0, 0.085), (-0.35, 0.075), (0.0, 0.05)):
                    self._set_icon_client_pos32(lv, icon.index, max(0, int(ox + sdx * factor)), max(0, int(oy + sdy * factor)))
                    time.sleep(pause)
            finally:
                self._set_icon_client_pos32(lv, icon.index, max(0, ox), max(0, oy))
                self.set_icon_selected(icon.index, False)
                if not self._moved_originals:
                    self.restore_snap_to_grid()

        threading.Thread(target=_worker, daemon=True).start()

    def restore_icon(self, index: int) -> bool:
        orig = self._moved_originals.pop(index, None)
        if orig is None:
            return False
        lv = find_desktop_listview()
        if not lv:
            return False
        cx, cy, _ = orig
        self._set_icon_client_pos32(lv, index, max(0, cx), max(0, cy))
        self.set_icon_selected(index, False)
        if not self._moved_originals:
            self.restore_snap_to_grid()
        return True

    def restore_all_icons(self) -> int:
        lv = find_desktop_listview()
        count = 0
        for idx, (cx, cy, _) in list(self._moved_originals.items()):
            if lv:
                self._set_icon_client_pos32(lv, idx, max(0, cx), max(0, cy))
                self.set_icon_selected(idx, False)
                count += 1
        self._moved_originals.clear()
        self.restore_snap_to_grid()
        return count

    def find_climbable_column(self, icons: list[DesktopIcon]) -> list[DesktopIcon]:
        if len(icons) < 2:
            return []
        columns: list[list[DesktopIcon]] = []
        for ic in icons:
            placed = False
            for col in columns:
                if abs(col[0].center_x - ic.center_x) <= 65:
                    col.append(ic)
                    placed = True
                    break
            if not placed:
                columns.append([ic])
        valid = [sorted(c, key=lambda i: i.y, reverse=True) for c in columns if len(c) >= 2]
        if not valid:
            return []
        valid.sort(key=lambda c: len(c), reverse=True)
        return valid[0][:6]

    def find_hopping_chain(self, icons: list[DesktopIcon], start_x: float, count: int = 4) -> list[DesktopIcon]:
        if not icons:
            return []
        pool = list(icons)
        pool.sort(key=lambda ic: abs(ic.center_x - start_x))
        chain = [pool.pop(0)]
        while pool and len(chain) < count:
            cur = chain[-1]
            cands = sorted(
                pool,
                key=lambda ic: abs(((ic.center_x - cur.center_x) ** 2 + (ic.center_y - cur.center_y) ** 2) ** 0.5 - 165.0),
            )
            chain.append(cands[0])
            pool.remove(cands[0])
        return chain

    def scan_visible_windows(self, max_windows: int = 24) -> list[AppWindow]:
        """Return visible non-minimized, non-cloaked application windows in Z-order (topmost first)."""
        windows: list[AppWindow] = []
        scale = self.dpi_scale
        skip_classes = {
            "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
            "Windows.UI.Core.CoreWindow", "Shell_InputSwitchTopLevelWindow",
            "ForegroundStaging", "ApplicationManager_DesktopShellWindow",
        }
        skip_titles = {
            "NVIDIA GeForce Overlay", "Windows Input Experience", "Program Manager",
            "Default IME", "MSCTFIME UI", "Microsoft Text Input Application",
        }

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def enum_cb(hwnd: int, _lp: int) -> bool:
            if len(windows) >= max_windows:
                return False
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True

            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if ex_style & (WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE):
                return True

            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == self.own_pid:
                return True

            cls = _get_class_name(hwnd)
            if cls in skip_classes:
                return True

            cloaked = wt.DWORD(0)
            dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if cloaked.value != 0:
                return True

            title = _get_window_text(hwnd).strip()
            if not title or title in skip_titles:
                return True

            rc = wt.RECT()
            hr = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rc), ctypes.sizeof(rc))
            if hr != 0:
                user32.GetWindowRect(hwnd, ctypes.byref(rc))

            left = int(rc.left / scale)
            top = int(rc.top / scale)
            right = int(rc.right / scale)
            bottom = int(rc.bottom / scale)
            if (right - left) < 200 or (bottom - top) < 110:
                return True

            is_max = bool(user32.IsZoomed(hwnd))
            proc = _get_process_name(hwnd)
            windows.append(
                AppWindow(
                    hwnd=hwnd,
                    title=title,
                    process_name=proc,
                    left=left,
                    top=top,
                    right=right,
                    bottom=bottom,
                    is_maximized=is_max,
                )
            )
            return True

        try:
            user32.EnumWindows(enum_cb, 0)
        except Exception:
            pass
        return windows

    def get_foreground_window_info(self) -> Optional[AppWindow]:
        """Return full AppWindow metadata of the user's active foreground application (None if Desktop)."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd or user32.IsIconic(hwnd):
            return None
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == self.own_pid:
            # Our pet/chat panel is currently focused; fall back to the topmost other visible app window!
            wins = self.scan_visible_windows(max_windows=3)
            return wins[0] if wins else None

        cls = _get_class_name(hwnd)
        if cls in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return None

        title = _get_window_text(hwnd).strip()
        proc = _get_process_name(hwnd)
        if not title and not proc:
            return None

        rc = wt.RECT()
        hr = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rc), ctypes.sizeof(rc))
        if hr != 0:
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
        scale = self.dpi_scale
        left, top = int(rc.left / scale), int(rc.top / scale)
        right, bottom = int(rc.right / scale), int(rc.bottom / scale)
        if (right - left) < 180 or (bottom - top) < 100:
            return None
        return AppWindow(
            hwnd=hwnd,
            title=title,
            process_name=proc,
            left=left,
            top=top,
            right=right,
            bottom=bottom,
            is_maximized=bool(user32.IsZoomed(hwnd)),
        )

    def get_foreground_app(self) -> Optional[tuple[str, str]]:
        win = self.get_foreground_window_info()
        if win is None:
            return None
        return (win.title, win.process_name)

    def find_visible_icon_near(self, x: int, y: int, radius: int = 110) -> Optional[DesktopIcon]:
        """LIVE scan of unoccluded desktop icons near (x, y) — never matches hidden icons!"""
        icons = self.scan_desktop_icons(max_icons=100, filter_occluded=True)
        best: Optional[DesktopIcon] = None
        best_dist = radius * radius
        for ic in icons:
            dx = ic.center_x - x
            dy = ic.center_y - y
            d2 = dx * dx + dy * dy
            if d2 < best_dist:
                best_dist = d2
                best = ic
        return best
