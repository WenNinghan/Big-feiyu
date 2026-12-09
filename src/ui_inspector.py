"""Real-time Windows UI Automation (UIAutomationCore.dll COM) Active-App Scene Recognizer.

When the user opens Chrome, Edge, VS Code, WeChat, Word, Explorer, Steam, etc.:
- Inspects the ACTUAL live foreground window's visible UI controls (tabs, buttons, sidebar items,
  search/input boxes, list items) via fast time-budgeted (<45ms) native COM ControlViewWalker BFS!
- Combines live UIA controls + unoccluded live desktop icons into a unified SceneSnapshot so
  JingJing seamlessly switches between:
    * DESKTOP mode (interacting natively with REAL unoccluded Windows desktop icons)
    * APP mode (hopping across real browser/editor tabs, climbing real app sidebars/window edges,
      leaning on real UI controls, and roasting what you are actually looking at right now!)
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from .desktop_scanner import AppWindow, DesktopIcon, DesktopScanner

ole32 = ctypes.windll.ole32
oleaut32 = ctypes.windll.oleaut32
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wt.DWORD),
        ("Data2", wt.WORD),
        ("Data3", wt.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _make_guid(s: str) -> _GUID:
    return _GUID.from_buffer_copy(uuid.UUID(s).bytes_le)


CLSID_CUIAutomation = _make_guid("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
IID_IUIAutomation = _make_guid("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")

ole32.CoCreateInstance.argtypes = [
    ctypes.POINTER(_GUID), ctypes.c_void_p, wt.DWORD, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)
]
ole32.CoCreateInstance.restype = ctypes.HRESULT

# Key UIA ControlType IDs
UIA_BUTTON = 50000
UIA_CHECKBOX = 50002
UIA_EDIT = 50004
UIA_HYPERLINK = 50005
UIA_LISTITEM = 50007
UIA_MENUITEM = 50011
UIA_TABITEM = 50019
UIA_TREEITEM = 50024
UIA_TOOLBAR = 50021
UIA_TITLEBAR = 50037

INTERESTING_TYPES = {
    UIA_BUTTON: "按钮",
    UIA_CHECKBOX: "开关",
    UIA_EDIT: "输入框",
    UIA_HYPERLINK: "链接",
    UIA_LISTITEM: "列表项",
    UIA_MENUITEM: "菜单",
    UIA_TABITEM: "标签页",
    UIA_TREEITEM: "树节点",
}

SKIP_GENERIC_NAMES = {
    "最小化", "最大化", "还原", "关闭", "系统", "Minimize", "Maximize", "Restore", "Close", "System",
}


@dataclass
class UIElement:
    name: str
    control_type: int
    kind_label: str
    x: int         # Logical Qt screen coordinates
    y: int
    width: int
    height: int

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
class SceneSnapshot:
    mode: str = "DESKTOP"  # "DESKTOP" | "APP" | "HYBRID"
    visible_icons: list[DesktopIcon] = field(default_factory=list)
    active_window: Optional[AppWindow] = None
    ui_elements: list[UIElement] = field(default_factory=list)
    timestamp: float = 0.0

    def app_short_name(self) -> str:
        if not self.active_window:
            return "桌面"
        proc = (self.active_window.process_name or "").lower()
        friendly = {
            "chrome.exe": "Chrome",
            "msedge.exe": "Edge",
            "firefox.exe": "Firefox",
            "code.exe": "VS Code",
            "cursor.exe": "Cursor",
            "wechat.exe": "微信",
            "weixin.exe": "微信",
            "qq.exe": "QQ",
            "explorer.exe": "文件资源管理器",
            "winword.exe": "Word",
            "powerpnt.exe": "PowerPoint",
            "excel.exe": "Excel",
            "steam.exe": "Steam",
            "steamwebhelper.exe": "Steam",
            "antigravity.exe": "Antigravity",
            "bilibili.exe": "哔哩哔哩",
            "wps.exe": "WPS",
            "notepad.exe": "记事本",
            "windowsterminal.exe": "终端",
        }
        if proc in friendly:
            return friendly[proc]
        t = self.active_window.title.strip()
        return t[:14] if t else (proc.replace(".exe", "") or "应用窗口")

    def banner_summary(self) -> str:
        if self.mode == "APP" and self.active_window:
            return f"🪟 {self.app_short_name()} ({len(self.ui_elements)}控件)"
        if self.mode == "HYBRID" and self.active_window:
            return f"🖥️ 桌面({len(self.visible_icons)}) + 🪟 {self.app_short_name()}"
        return f"🖥️ 桌面模式 ({len(self.visible_icons)}可见真图标)"

    def describe_for_llm(self) -> str:
        parts: list[str] = []
        if self.mode == "APP" and self.active_window:
            parts.append(f"主人当前正打开应用「{self.active_window.title[:48]}」({self.active_window.process_name})，遮住了桌面")
            tabs = [e.name for e in self.ui_elements if e.control_type == UIA_TABITEM][:6]
            btns = [e.name for e in self.ui_elements if e.control_type in (UIA_BUTTON, UIA_MENUITEM, UIA_LISTITEM)][:8]
            if tabs:
                parts.append(f"当前界面看到的真实标签页：{'、'.join(tabs)}")
            if btns:
                parts.append(f"界面里可见的按钮/列表元素：{'、'.join(btns)}")
        else:
            if self.active_window:
                parts.append(f"当前打开着窗口「{self.active_window.title[:38]}」")
            if self.visible_icons:
                names = [ic.name for ic in self.visible_icons[:10]]
                parts.append(f"桌面上此刻真实露在外面、未被挡住的图标有：{'、'.join(names)}")
        return "；".join(parts)


def _com_release(ptr: ctypes.c_void_p) -> None:
    if ptr and ptr.value:
        try:
            vt = ctypes.cast(ptr.value, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
            ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(vt[2])(ptr)
        except Exception:
            pass


def inspect_window_ui_elements(
    hwnd: int,
    win_rect: tuple[int, int, int, int],
    dpi_scale: float = 1.0,
    max_nodes: int = 190,
    max_depth: int = 6,
    time_budget_sec: float = 0.055,
) -> list[UIElement]:
    """Fast time-budgeted in-process UIA BFS extracting real visible interactive UI controls."""
    if not hwnd:
        return []
    scale = max(0.5, float(dpi_scale))
    w_left, w_top, w_right, w_bottom = win_rect
    elements: list[UIElement] = []
    seen_keys: set[tuple[str, int, int]] = set()

    hr_init = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    need_uninit = hr_init in (0, 1)
    p_uia = ctypes.c_void_p()
    p_walker = ctypes.c_void_p()
    p_root = ctypes.c_void_p()

    try:
        hr = ole32.CoCreateInstance(
            ctypes.byref(CLSID_CUIAutomation),
            None,
            1,
            ctypes.byref(IID_IUIAutomation),
            ctypes.byref(p_uia),
        )
        if hr != 0 or not p_uia.value:
            return []

        uia_vt = ctypes.cast(p_uia.value, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        elem_from_hwnd = ctypes.WINFUNCTYPE(
            ctypes.HRESULT, ctypes.c_void_p, wt.HWND, ctypes.POINTER(ctypes.c_void_p)
        )(uia_vt[6])
        get_walker = ctypes.WINFUNCTYPE(
            ctypes.HRESULT, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
        )(uia_vt[14])

        if elem_from_hwnd(p_uia, hwnd, ctypes.byref(p_root)) != 0 or not p_root.value:
            return []
        if get_walker(p_uia, ctypes.byref(p_walker)) != 0 or not p_walker.value:
            return []

        wvt = ctypes.cast(p_walker.value, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        first_child = ctypes.WINFUNCTYPE(
            ctypes.HRESULT, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
        )(wvt[4])
        next_sib = ctypes.WINFUNCTYPE(
            ctypes.HRESULT, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
        )(wvt[6])

        deadline = time.perf_counter() + time_budget_sec
        queue: list[tuple[ctypes.c_void_p, int]] = [(p_root, 0)]
        p_root = ctypes.c_void_p()  # Ownership transferred into queue
        visited = 0

        while queue and visited < max_nodes and time.perf_counter() < deadline:
            cur, depth = queue.pop(0)
            visited += 1
            try:
                evt = ctypes.cast(cur.value, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
                if depth > 0:
                    off = wt.BOOL()
                    ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.POINTER(wt.BOOL))(evt[38])(
                        cur, ctypes.byref(off)
                    )
                    if not off.value:
                        ct = wt.INT()
                        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.POINTER(wt.INT))(evt[21])(
                            cur, ctypes.byref(ct)
                        )
                        if ct.value in INTERESTING_TYPES:
                            rc = wt.RECT()
                            ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.POINTER(wt.RECT))(evt[43])(
                                cur, ctypes.byref(rc)
                            )
                            x = int(rc.left / scale)
                            y = int(rc.top / scale)
                            w = int((rc.right - rc.left) / scale)
                            h = int((rc.bottom - rc.top) / scale)
                            if (
                                18 <= w <= 560
                                and 16 <= h <= 180
                                and x >= w_left - 4
                                and y >= w_top - 4
                                and (x + w) <= w_right + 8
                                and (y + h) <= w_bottom + 8
                            ):
                                bstr = ctypes.c_void_p()
                                ctypes.WINFUNCTYPE(
                                    ctypes.HRESULT, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
                                )(evt[23])(cur, ctypes.byref(bstr))
                                name = ctypes.wstring_at(bstr.value).strip() if bstr.value else ""
                                if bstr.value:
                                    oleaut32.SysFreeString(bstr)
                                if name and name not in SKIP_GENERIC_NAMES:
                                    short_name = name[:28]
                                    key = (short_name, x // 12, y // 12)
                                    if key not in seen_keys:
                                        seen_keys.add(key)
                                        elements.append(
                                            UIElement(
                                                name=short_name,
                                                control_type=ct.value,
                                                kind_label=INTERESTING_TYPES[ct.value],
                                                x=x,
                                                y=y,
                                                width=w,
                                                height=h,
                                            )
                                        )

                if depth < max_depth and visited < max_nodes and time.perf_counter() < deadline:
                    ch = ctypes.c_void_p()
                    if first_child(p_walker, cur, ctypes.byref(ch)) == 0 and ch.value:
                        sib_count = 0
                        while ch.value and sib_count < 28 and len(queue) < max_nodes:
                            queue.append((ch, depth + 1))
                            sib_count += 1
                            nxt = ctypes.c_void_p()
                            if next_sib(p_walker, ch, ctypes.byref(nxt)) == 0 and nxt.value:
                                ch = nxt
                            else:
                                break
            finally:
                _com_release(cur)

        # Release any remaining queued elements cleanly
        for rem, _ in queue:
            _com_release(rem)
    except Exception:
        pass
    finally:
        _com_release(p_root)
        _com_release(p_walker)
        _com_release(p_uia)
        if need_uninit:
            ole32.CoUninitialize()

    return elements


class SceneAwareness:
    """Event-driven, cached, low-CPU SceneSnapshot engine (zero continuous polling!)."""

    def __init__(self, scanner: DesktopScanner) -> None:
        self.scanner = scanner
        self._lock = threading.Lock()
        self._snapshot = SceneSnapshot()
        self._scanning = False
        # Cache UIA elements by (hwnd, title) so unchanged windows cost 0ms CPU!
        self._uia_cache_key: tuple[int, str] = (0, "")
        self._uia_cache_elems: list[UIElement] = []
        self._uia_cache_ts: float = 0.0

    def current_snapshot(self) -> SceneSnapshot:
        with self._lock:
            return self._snapshot

    def refresh_async(self, screen_area: int, on_done=None) -> None:
        with self._lock:
            if self._scanning:
                return
            self._scanning = True
        threading.Thread(
            target=self._scan_worker,
            args=(screen_area, on_done),
            daemon=True,
        ).start()

    def refresh_sync(self, screen_area: int) -> SceneSnapshot:
        snap = self._compute_snapshot(screen_area)
        with self._lock:
            self._snapshot = snap
        return snap

    def _scan_worker(self, screen_area: int, on_done) -> None:
        try:
            snap = self._compute_snapshot(screen_area)
            with self._lock:
                self._snapshot = snap
            if on_done:
                on_done(snap)
        finally:
            with self._lock:
                self._scanning = False

    def _compute_snapshot(self, screen_area: int, force_uia: bool = False) -> SceneSnapshot:
        vis_icons = self.scanner.scan_desktop_icons(max_icons=100, filter_occluded=True)
        fg_win = self.scanner.get_foreground_window_info()
        ui_elems: list[UIElement] = []

        if fg_win is not None:
            now = time.time()
            cache_key = (fg_win.hwnd, fg_win.title)
            if (
                not force_uia
                and cache_key == self._uia_cache_key
                and (now - self._uia_cache_ts) < 12.0
            ):
                ui_elems = list(self._uia_cache_elems)
            else:
                ui_elems = inspect_window_ui_elements(
                    fg_win.hwnd,
                    (fg_win.left, fg_win.top, fg_win.right, fg_win.bottom),
                    dpi_scale=self.scanner.dpi_scale,
                    max_nodes=160,
                    max_depth=6,
                    time_budget_sec=0.040,
                )
                self._uia_cache_key = cache_key
                self._uia_cache_elems = list(ui_elems)
                self._uia_cache_ts = now

        # Decide live mode: APP if foreground window covers most of desktop OR hides desktop icons
        fg_covers_screen = (
            fg_win is not None
            and (fg_win.is_maximized or (screen_area > 0 and fg_win.area / screen_area >= 0.52))
        )
        if fg_win is not None and (len(vis_icons) < 2 or fg_covers_screen):
            mode = "APP"
        elif fg_win is not None and len(vis_icons) >= 2:
            mode = "HYBRID"
        else:
            mode = "DESKTOP"

        return SceneSnapshot(
            mode=mode,
            visible_icons=vis_icons,
            active_window=fg_win,
            ui_elements=ui_elems,
            timestamp=time.time(),
        )

    # ---- Spatial Planners for Active App UI Interactions ----
    @staticmethod
    def find_ui_hop_row(elems: list[UIElement], count: int = 4) -> list[UIElement]:
        """Find a neat horizontal row of real tabs or toolbar buttons inside the active app to hop across!"""
        # Prefer browser/editor tabs first, then buttons/menu items near top of window
        tabs = [e for e in elems if e.control_type == UIA_TABITEM]
        pool = tabs if len(tabs) >= 2 else [e for e in elems if e.control_type in (UIA_BUTTON, UIA_MENUITEM, UIA_TABITEM)]
        if len(pool) < 2:
            return []
        # Group into horizontal bands (within 26px vertically)
        bands: list[list[UIElement]] = []
        for el in pool:
            placed = False
            for b in bands:
                if abs(b[0].center_y - el.center_y) <= 26:
                    b.append(el)
                    placed = True
                    break
            if not placed:
                bands.append([el])
        valid = [sorted(b, key=lambda e: e.x) for b in bands if len(b) >= 2]
        if not valid:
            return []
        valid.sort(key=lambda b: (len(b), -b[0].y), reverse=True)
        row = valid[0]
        # Space out picks slightly so hops look crisp and bouncy
        picked = [row[0]]
        for item in row[1:]:
            if item.center_x - picked[-1].center_x >= 48:
                picked.append(item)
            if len(picked) >= count:
                break
        return picked if len(picked) >= 2 else row[:count]

    @staticmethod
    def find_ui_climb_column(elems: list[UIElement]) -> list[UIElement]:
        """Find a vertical sidebar column of real buttons/list items (e.g. VS Code / WeChat / Explorer) to climb!"""
        pool = [e for e in elems if e.control_type in (UIA_BUTTON, UIA_LISTITEM, UIA_TREEITEM, UIA_MENUITEM)]
        if len(pool) < 2:
            return []
        cols: list[list[UIElement]] = []
        for el in pool:
            placed = False
            for c in cols:
                if abs(c[0].center_x - el.center_x) <= 55:
                    c.append(el)
                    placed = True
                    break
            if not placed:
                cols.append([el])
        valid = [sorted(c, key=lambda e: e.y, reverse=True) for c in cols if len(c) >= 3]
        if not valid:
            return []
        # Ensure vertical span is tall enough for a real climb (>= 120px)
        tall = [c for c in valid if (c[0].y - c[-1].y) >= 120]
        if not tall:
            return []
        tall.sort(key=lambda c: len(c), reverse=True)
        return tall[0][:6]
