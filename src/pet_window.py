"""Main 60 FPS frameless transparent Desktop Pet Window for 鲸鲸 (JingJing).

Full desktop-icon & app-window physical play suite:
- LEAN_ICON: snuggle & lean sitting against a real desktop icon
- PULL_ICON: mischievously drag a real desktop icon (with safe auto-restore OR glowing stolen hologram fallback)
- HOP_ICONS: parabolic hopscotch leaping from desktop icon to desktop icon with splash + stars
- CLIMB: rock-climbing vertically up a column of desktop icons (or up an open app window edge!) to celebrate on top
- SMUG: Doro/Taiffy-inspired cheeky teasing & scheduled playful bickering
"""
from __future__ import annotations

import ctypes
import math
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from .command_executor import DesktopCommandExecutor, parse_local_command
from .config import MindState, PetConfig, SPRITES_DIR
from .daily_report import DailyReportDialog, DailyStats
from .desktop_scanner import (
    AppWindow,
    DesktopIcon,
    DesktopScanner,
    get_user_idle_seconds,
)
from .drop_feeder import DroppedSnack, parse_dropped_file, parse_dropped_text
from .event_watcher import WinEventAppWatcher
from .fullscreen_guard import FullscreenAutoHideGuard
from .hotkey_win32 import GlobalHotkeyFilter
from .llm_brain import JingJingBrain
from .multi_monitor import MultiMonitorTopology, ScreenNode
from .particles import ParticleSystem
from .pomodoro_widget import OceanPomodoroPill
from .screen_vision import capture_screen_for_vision
from .sfx_engine import SfxAndVoicePackEngine
from .sprite_manager import SpriteDirector
from .ui_bubble import SpeechBubbleWindow
from .ui_chat import ChatPanelWindow
from .ui_inspector import SceneAwareness, SceneSnapshot, UIElement
from .ui_radial_menu import RadialActionWheel
from .ui_settings import SettingsDialog
from .voice_engine import VoiceEngine


BASE_PET_SIZE = 248
HOTKEY_CHAT_ID = 1001

_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_LAYERED = 0x00080000

_u32 = ctypes.windll.user32
_u32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
_u32.GetWindowLongW.restype = ctypes.c_long
_u32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
_u32.SetWindowLongW.restype = ctypes.c_long


def _set_win32_click_through(hwnd: int, enable: bool) -> None:
    """Toggle WS_EX_TRANSPARENT in-place with zero window hide/flicker."""
    try:
        style = int(_u32.GetWindowLongW(ctypes.c_void_p(hwnd), _GWL_EXSTYLE))
        if enable:
            new_style = style | _WS_EX_LAYERED | _WS_EX_TRANSPARENT
        else:
            new_style = style & ~_WS_EX_TRANSPARENT
        if new_style != style:
            _u32.SetWindowLongW(ctypes.c_void_p(hwnd), _GWL_EXSTYLE, new_style)
    except Exception:
        pass


MUSIC_APP_KEYWORDS = (
    "cloudmusic", "网易云", "qqmusic", "qq音乐", "spotify",
    "apple music", "kugou", "酷狗", "kuwo", "酷我", "soda", "汽水音乐", "foobar", "musicbee",
)


MENU_STYLESHEET = """
QMenu {
    background-color: rgba(13, 27, 58, 245);
    color: #ECF6FF;
    border: 1.5px solid rgba(154, 214, 255, 0.72);
    border-radius: 12px;
    padding: 6px;
    font-family: "Microsoft YaHei UI";
    font-size: 12.5px;
}
QMenu::item {
    padding: 7px 18px 7px 12px;
    border-radius: 8px;
}
QMenu::item:selected {
    background-color: rgba(65, 148, 248, 0.42);
    color: #FFFFFF;
}
QMenu::separator {
    height: 1px;
    background: rgba(150, 210, 255, 0.22);
    margin: 4px 10px;
}
"""


class JingJingPetWindow(QtWidgets.QWidget):
    """Frameless transparent 60 FPS animated desktop pet window for 鲸鲸."""

    _chat_done_sig = QtCore.Signal(dict)
    _chat_partial_sig = QtCore.Signal(str)
    _thought_done_sig = QtCore.Signal(dict)
    _icon_react_sig = QtCore.Signal(dict)
    _scene_ready_sig = QtCore.Signal(object, str)
    _stt_done_sig = QtCore.Signal(str, str)
    _speaking_sig = QtCore.Signal(bool)

    def __init__(self) -> None:
        super().__init__(None)
        self.config = PetConfig.load()
        self.mind = MindState.load()
        self.daily_stats = DailyStats.load()
        self.sprites = SpriteDirector()
        self.particles = ParticleSystem()
        self.brain = JingJingBrain(self.config, self.mind)
        self.sfx = SfxAndVoicePackEngine(self.config)
        self.voice = VoiceEngine(self.config)
        self.voice.on_speaking_changed = lambda s: self._speaking_sig.emit(s)

        screen = QtGui.QGuiApplication.primaryScreen()
        dpi = screen.devicePixelRatio() if screen else 1.0
        self.monitors = MultiMonitorTopology()
        self.scanner = DesktopScanner(dpi_scale=dpi)
        self.scene = SceneAwareness(self.scanner)

        self._apply_window_flags(initial=True)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self._update_pet_size()

        # Companion windows
        self.bubble = SpeechBubbleWindow()
        self.pomodoro = OceanPomodoroPill()
        self.pomodoro.finished.connect(self._on_pomodoro_finished)
        self.pomodoro.cancelled.connect(self._on_pomodoro_cancelled)
        self.radial_menu = RadialActionWheel()
        self.radial_menu.action_chosen.connect(self._on_radial_action)
        self.chat_panel = ChatPanelWindow(self.config, self.mind)
        self._meme_skit_idx = 0
        self.chat_panel.send_message.connect(self.handle_user_chat)
        self.chat_panel.quick_action.connect(self.handle_quick_action)
        self.chat_panel.open_settings.connect(self.open_settings_dialog)
        self.chat_panel.toggle_voice.connect(self.toggle_voice)
        self.chat_panel.ptt_pressed.connect(self._on_ptt_pressed)
        self.chat_panel.ptt_released.connect(self._on_ptt_released)

        # Thread-safe signal routing
        self._chat_done_sig.connect(self._on_chat_reply)
        self._chat_partial_sig.connect(self._on_chat_stream_partial)
        self._thought_done_sig.connect(self._on_autonomous_thought)
        self._icon_react_sig.connect(self._on_icon_reaction)
        self._scene_ready_sig.connect(self._on_scene_switched)
        self._stt_done_sig.connect(self._on_stt_result)
        self._speaking_sig.connect(self._on_speaking_state)
        self._last_stream_ui_ts = 0.0
        self._last_tokens_snapshot = int(self.mind.total_tokens_eaten)
        self._pomo_was_visible_before_fs = False

        # Safe Desktop Command & Reminder Executor
        self._last_user_chat_text = ""
        self.cmd_exec = DesktopCommandExecutor(
            parent_widget=self,
            on_reminder_fire=self._on_reminder_fired,
            on_pet_action=self._on_radial_action,
        )
        self._last_app_switch_react_ts = 0.0
        self._last_reacted_app_key = ""
        self._recent_actions: list[str] = []
        self._prev_chattiness: int = max(1, int(self.config.chattiness))
        self._settings_open: bool = False

        # v1.2.0 Comfort, Multi-Monitor, Drag-and-Drop & Quiet Living states
        self._drop_hovering: bool = False
        self._screen_route: list[tuple[str, float, float]] = []
        self._screen_route_target: Optional[ScreenNode] = None
        self._screen_route_manual: bool = False
        self._cross_visual_mode: str = "WALK"
        self._cross_trail_timer: float = 0.0
        self._click_through: bool = False
        self._dodge_active: bool = False
        self._dodge_hover_sec: float = 0.0
        self._dodge_visual_t: float = 0.0
        self._dodge_dir: int = 1  # +1 tuck right, -1 tuck left
        self._last_gaze_flip_ts: float = 0.0
        self._music_playing_scene: bool = False
        self._music_phase: float = 0.0

        # Core state machine
        self.state = "SIT" if self.config.behavior_mode in ("DOCK_BL", "DOCK_BR", "FOCUS_QUIET") else "IDLE"
        self.emotion = "smug"
        self.is_speaking = False
        self.state_timer = 14.0
        self.zzz_timer = 0.0
        self.ambient_bubble_timer = 2.6

        avail = self._screen_geom()
        if self.config.behavior_mode == "DOCK_BL":
            self.pos_x = float(avail.left() + 18)
            self.sprites.facing_right = True
        else:
            self.pos_x = float(avail.right() - self.width() - 24)
            self.sprites.facing_right = False
        self.pos_y = float(avail.bottom() - self.height() + 8)
        self.vel_x = 0.0
        self.vel_y = 0.0
        self.perched_window: Optional[AppWindow] = None

        # Walk & pending arrival action ('poke'|'lean'|'drag'|'hop'|'climb'|'lean_ui'|'inspect_ui'|'hop_ui'|'climb_ui'|'')
        self.walk_target_x: Optional[float] = None
        self.walk_target_y: Optional[float] = None
        self.pending_arrival_mode: str = ""
        self.target_icon: Optional[DesktopIcon] = None
        self.target_ui_elem: Optional[UIElement] = None
        self.icon_cooldown_until = 0.0
        self._arrival_facing_right = True

        # ---- Real Native Desktop Icon Dragging State (ZERO fake icons!) ----
        self._drag_icon_obj: Optional[DesktopIcon] = None
        self._drag_icon_phase: str = ""  # 'pull' | 'smug' | 'return' | 'strain_fail'
        self._drag_icon_t: float = 0.0
        self._drag_icon_start_pet: tuple[float, float] = (0.0, 0.0)
        self._drag_icon_end_pet: tuple[float, float] = (0.0, 0.0)
        self._drag_icon_orig_screen: tuple[float, float] = (0.0, 0.0)
        self._drag_icon_target_screen: tuple[float, float] = (0.0, 0.0)
        self._drag_icon_live_pos: Optional[tuple[float, float]] = None

        # ---- Hopscotch State (Desktop Icons OR Active-App UI Tabs/Buttons) ----
        self._hop_targets: list[Any] = []   # list[DesktopIcon] or list[UIElement]
        self._hop_is_ui: bool = False
        self._hop_index: int = 0
        self._hop_subphase: str = ""  # 'air' | 'pause'
        self._hop_t: float = 0.0
        self._hop_dur: float = 0.56
        self._hop_from: tuple[float, float] = (0.0, 0.0)
        self._hop_to: tuple[float, float] = (0.0, 0.0)

        # ---- Rock-Climbing State (Real Icon Column OR Active App Sidebar / Window Edge) ----
        self._climb_waypoints: list[tuple[float, float]] = []
        self._climb_icons: list[DesktopIcon] = []
        self._climb_names: list[str] = []
        self._climb_is_ui: bool = False
        self._climb_wp_idx: int = 0
        self._climb_spark_timer: float = 0.0

        # Mouse interaction tracking
        self._dragging = False
        self._drag_offset = QtCore.QPoint()
        self._press_global = QtCore.QPoint()
        self._last_drag_x = 0.0
        self._drag_vx = 0.0
        self._moved_while_pressed = False
        self._head_stroke_dist = 0.0
        self._last_hover_pos: Optional[QtCore.QPointF] = None
        self._last_pat_time = 0.0
        self._last_tail_poke_time = 0.0

        self.move(int(self.pos_x), int(self.pos_y))
        self._setup_tray()

        # Global Hotkey (Alt+J default)
        self.hotkey_filter = GlobalHotkeyFilter(self)
        self.hotkey_filter.triggered.connect(self._on_global_hotkey)
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.installNativeEventFilter(self.hotkey_filter)
        self._register_hotkey()

        # 60 FPS Master Animation & Physics Loop
        self._last_tick = time.perf_counter()
        self._frame_timer = QtCore.QTimer(self)
        self._frame_timer.setInterval(16)
        self._frame_timer.timeout.connect(self._tick)
        self._frame_timer.start()

        # Autonomous Mind & Proactive Banter Loop
        self._mind_timer = QtCore.QTimer(self)
        self._mind_timer.timeout.connect(self._trigger_autonomous_thought)
        self._sync_mind_timer()

        # Zero-CPU Event-Driven Foreground App & Tab Switch Watcher (Win32 SetWinEventHook!)
        self.app_watcher = WinEventAppWatcher(debounce_ms=480, parent=self)
        self.app_watcher.active_context_changed.connect(self._on_win_focus_changed)
        self.app_watcher.start()
        QtCore.QTimer.singleShot(350, lambda: self.scene.refresh_async(self._screen_area()))

        # Fullscreen Game / Video / PPT Auto-Hide Guard (Win32 SHQueryUserNotificationState!)
        self.fs_guard = FullscreenAutoHideGuard(
            enabled=getattr(self.config, "fullscreen_autohide", True),
            parent=self,
        )
        self.fs_guard.fullscreen_entered.connect(self._on_fullscreen_entered)
        self.fs_guard.fullscreen_exited.connect(self._on_fullscreen_exited)
        self.fs_guard.start()

        # Lightweight 10-second Daily Activity Tracker (0 extra scanning cost; auto-saves every 60s)
        self._stats_tick_count = 0
        self._stats_timer = QtCore.QTimer(self)
        self._stats_timer.setInterval(10000)
        self._stats_timer.timeout.connect(self._on_daily_stats_tick)
        self._stats_timer.start()

        QtCore.QTimer.singleShot(650, self._greet_on_launch)

    def _screen_area(self) -> int:
        g = self._screen_geom()
        return max(1, g.width() * g.height())

    def _is_ui_pinned(self) -> bool:
        """True while user has radial menu or settings open — 鲸鲸 stays completely still in place!"""
        return self.radial_menu.isVisible() or self._settings_open

    def _on_win_focus_changed(self, _hwnd: int, reason: str) -> None:
        """Called ONLY when the user actually switches apps or tab titles (0.00% idle CPU!)."""
        if self._dragging or self.state == "PULL_ICON" or self._is_ui_pinned():
            return
        self.scene.refresh_async(
            self._screen_area(),
            on_done=lambda snap: self._scene_ready_sig.emit(snap, reason),
        )

    def _on_scene_switched(self, snap: SceneSnapshot, reason: str) -> None:
        """React organically when the user opens/switches to a new app or returns to Desktop!"""
        # Quiet living detail: detect music players for subtle rhythmic gentle sway while sitting
        if snap.mode == "APP" and snap.active_window is not None:
            low_ctx = (snap.active_window.title + " " + snap.active_window.process_name).lower()
            self._music_playing_scene = any(k in low_ctx for k in MUSIC_APP_KEYWORDS)
        else:
            self._music_playing_scene = False

        if self.radial_menu.isVisible():
            self.radial_menu.update_scene_and_stats(
                snap.mode,
                snap.banner_summary(),
                self.mind.rice_bowls_fed,
                self.mind.total_tokens_eaten,
                self.mind.recent_rice_streak,
                behavior_mode=self.config.behavior_mode,
                chattiness=self.config.chattiness,
            )

        # Respect user's chattiness / quiet mode strictly!
        if (
            not self.config.react_on_app_switch
            or not self.config.autonomy_enabled
            or self.config.chattiness <= 0
            or self.config.behavior_mode == "FOCUS_QUIET"
        ):
            return
        if self._dragging or self.chat_panel.isVisible() or self.state in (
            "DRAG", "FALL", "THINK", "PULL_ICON", "HOP_ICONS", "CLIMB", "EAT_RICE", "SLEEP"
        ):
            return

        now = time.time()
        app_key = (
            f"APP:{snap.app_short_name()}"
            if snap.mode == "APP" and snap.active_window
            else f"{snap.mode}"
        )
        # Scale cooldown smoothly with chattiness (1=comfortable 65s, 2=30s, 3=14s)
        base_gap = {1: 65.0, 2: 30.0, 3: 14.0}.get(int(self.config.chattiness), 45.0)
        same_gap = base_gap * 2.2
        min_gap = base_gap if app_key != self._last_reacted_app_key else same_gap
        if now - self._last_app_switch_react_ts < min_gap:
            return
        if reason == "title_change" and (self.config.chattiness < 2 or (now - self._last_app_switch_react_ts) < same_gap):
            return

        self._last_app_switch_react_ts = now
        self._last_reacted_app_key = app_key

        if snap.mode == "APP" and snap.active_window is not None:
            self._react_to_opened_app(snap)
        elif snap.mode == "DESKTOP" and len(snap.visible_icons) >= 2 and reason == "foreground":
            if self.config.behavior_mode == "FREE_PLAY":
                self.state = "SMUG"
                self.state_timer = 3.6
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.45, 5)
            self.say(
                f"切回桌面啦！一眼望去足足 {len(snap.visible_icons)} 个真实图标露在外面~",
                emotion="smug",
                duration_ms=4200,
            )

    def _react_to_opened_app(self, snap: SceneSnapshot) -> None:
        """Immediate low-CPU response to newly opened app (stays parked if docked in a corner!)."""
        win = snap.active_window
        if win is None:
            return
        app_name = snap.app_short_name()
        title_low = (win.title + " " + win.process_name).lower()
        tabs = [e.name for e in snap.ui_elements if e.control_type == 50019][:4]
        can_roam = (self.config.behavior_mode == "FREE_PLAY") and (self.config.activity_level >= 1)

        if any(k in title_low for k in ("steam", "game", "原神", "崩坏", "wegame", "epic")):
            self.say(
                f"抓到现行！！刚打开「{app_name}」是不是准备偷偷摸鱼开一把？本鲸盯着你呢！😈",
                emotion="smug",
                duration_ms=5000,
            )
            if can_roam and self.config.activity_level >= 2:
                self._start_hop_app_ui(snap)
        elif any(k in title_low for k in ("bilibili", "哔哩哔哩", "youtube", "抖音", "爱奇艺", "腾讯视频")):
            self.say(
                f"哟哟哟！打开「{app_name}」刷视频摸鱼被本大肥鱼逮到了！快交一碗白饭当封口费！🍚😈",
                emotion="smug",
                duration_ms=5200,
            )
            if can_roam and self.config.activity_level >= 2:
                self._start_hop_app_ui(snap)
        elif any(k in title_low for k in ("code.exe", "cursor", "pycharm", "idea", "terminal", "powershell", "antigravity")):
            extra = f"（瞅见你在看「{tabs[0]}」）" if tabs else ""
            self.say(
                f"切进「{app_name}」开工啦{extra}？加油大聪明，别再满屏报红甩锅给本鲸外包哦~",
                emotion="playful",
                duration_ms=5000,
            )
        elif any(k in title_low for k in ("wechat", "weixin", "微信", "qq.exe")):
            self.say(
                f"切到「{app_name}」聊天啦？哼，谁发消息能有本深海大明星会斗嘴呀~",
                emotion="pout",
                duration_ms=4600,
            )
        elif any(k in title_low for k in ("chrome", "msedge", "firefox", "edge")):
            tab_hint = f"看到你开着「{tabs[0]}」等 {len(tabs)} 个标签页啦！" if tabs else ""
            self.say(
                f"打开「{app_name}」咯！{tab_hint}想让我去跳标签栏随时点我哦~",
                emotion="smug",
                duration_ms=4800,
            )
        elif any(k in title_low for k in ("word", "wps", "powerpnt", "excel", "pdf")):
            self.say(
                f"打开「{app_name}」开始肝文档啦！加油，写完赏本大肥鱼一碗白饭🍚✦",
                emotion="happy",
                duration_ms=4600,
            )
        elif self.config.chattiness >= 2:
            self.say(
                f"切到「{app_name}」界面啦！有需要随时点我或按 {self.config.hotkey_display()} 叫我~",
                emotion="playful",
                duration_ms=4200,
            )

    def _on_reminder_fired(self, message: str) -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        self.state = "JUMP"
        self.state_timer = 5.0
        self.sprites.trigger_bounce(-4.5)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.35, 14)
        self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.55, 8)
        self.say(
            f"⏰ 叮咚叮咚！！杂鱼主人时间到啦：「{message}」！快去办，敢无视本鲸我就拖你图标！",
            emotion="excited",
            speak_voice=True,
            duration_ms=10000,
        )

    def _get_fresh_scene(self) -> SceneSnapshot:
        """Perform an immediate live scan of visible desktop icons + active foreground app UI."""
        return self.scene.refresh_sync(self._screen_area())

    # ---------------- Setup Helpers ----------------
    def _apply_window_flags(self, initial: bool = False) -> None:
        flags = QtCore.Qt.FramelessWindowHint | QtCore.Qt.Tool
        if self.config.always_on_top:
            flags |= QtCore.Qt.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if not initial and was_visible:
            self.show()

    def _update_pet_size(self) -> None:
        sz = int(round(BASE_PET_SIZE * max(0.7, min(1.5, self.config.pet_scale))))
        self.setFixedSize(sz, sz)

    def _current_screen_node(self) -> ScreenNode:
        if not getattr(self.config, "multi_monitor_enabled", True) or not hasattr(self, "pos_x"):
            self.monitors.refresh()
            return self.monitors.primary_node()
        return self.monitors.screen_at_point(self.pos_x + self.width() * 0.5, self.pos_y + self.height() * 0.5)

    def _screen_geom(self) -> QtCore.QRect:
        return self._current_screen_node().avail

    def _floor_y(self) -> float:
        return self._current_screen_node().floor_y(self.height())

    def _clamp_pet_pos(self, x: float, y: float) -> tuple[float, float]:
        if getattr(self.config, "multi_monitor_enabled", True) and self.monitors.count >= 2:
            cx, cy, _ = self.monitors.clamp_pet_to_virtual_screens(x, y, self.width(), self.height())
            return cx, cy
        avail = self._screen_geom()
        cx = max(float(avail.left() - 16), min(float(avail.right() - self.width() + 16), x))
        cy = max(float(avail.top() - 12), min(self._floor_y(), y))
        return cx, cy

    def _register_hotkey(self) -> None:
        self.hotkey_filter.register(
            HOTKEY_CHAT_ID,
            self.config.hotkey_modifiers,
            self.config.hotkey_key,
        )

    def _sync_mind_timer(self) -> None:
        # Scale autonomous thought cadence smoothly with chattiness setting!
        base = max(30, int(self.config.thought_interval_sec))
        if self.config.chattiness <= 0 or self.config.behavior_mode == "FOCUS_QUIET":
            self._mind_timer.stop()
            return
        elif self.config.chattiness == 1:
            sec = max(base, 180)
        elif self.config.chattiness == 2:
            sec = max(60, min(base, 110))
        else:
            sec = max(35, min(base, 55))
        self._mind_timer.setInterval(sec * 1000)
        if self.config.autonomy_enabled:
            self._mind_timer.start()
        else:
            self._mind_timer.stop()

    def _setup_tray(self) -> None:
        icon_path = SPRITES_DIR / "avatar.png"
        icon = QtGui.QIcon(str(icon_path)) if icon_path.exists() else self.style().standardIcon(
            QtWidgets.QStyle.SP_ComputerIcon
        )
        self.setWindowIcon(icon)
        self.tray = QtWidgets.QSystemTrayIcon(icon, self)
        self.tray.setToolTip("鲸鲸 · 深海蓝鲸娘 AI 桌宠")
        self.tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu()
        self.tray.show()

    def _add_audio_and_comfort_submenus(self, menu: QtWidgets.QMenu) -> None:
        """Shared v1.2.0 Volume Presets, Multi-Monitor Navigation, and Work Comfort controls."""
        vol_sub = menu.addMenu(self._volume_menu_title())
        vol_sub.setStyleSheet(MENU_STYLESHEET)
        cur_vp = getattr(self.config, "voice_pack_enabled", True)
        cur_vv = float(getattr(self.config, "voice_volume", 0.35))
        for key, label, is_cur in [
            ("mute", "🔇 静音（仅文字气泡，0 声音）", (not cur_vp) or cur_vv <= 0.01),
            ("soft", "🔉 轻柔陪伴 35%（推荐：办公不吵耳）", cur_vp and 0.01 < cur_vv <= 0.48),
            ("medium", "🔊 适中 65%（清晰可爱）", cur_vp and 0.48 < cur_vv <= 0.80),
            ("loud", "📢 响亮 95%（全开大肥鱼原声）", cur_vp and cur_vv > 0.80),
        ]:
            a = vol_sub.addAction(label)
            a.setCheckable(True)
            a.setChecked(is_cur)
            a.triggered.connect(lambda _=False, k=key: self.set_volume_preset(k))

        self.monitors.refresh()
        if self.monitors.count >= 2:
            cur_nd = self._current_screen_node()
            mon_sub = menu.addMenu(f"🖥️ 多显示器跨屏去哪儿 ({self.monitors.count}屏)")
            mon_sub.setStyleSheet(MENU_STYLESHEET)
            mon_sub.addAction("🧭 沿着边框随机爬去另一块屏", lambda: self.start_cross_screen_patrol(manual=True))
            mon_sub.addSeparator()
            for nd in self.monitors.nodes:
                tag = "（当前在此屏）" if nd.index == cur_nd.index else " → 爬过去"
                a = mon_sub.addAction(f"🖥️ {nd.label()}{tag}")
                a.setEnabled(nd.index != cur_nd.index)
                a.triggered.connect(lambda _=False, idx=nd.index: self.start_cross_screen_patrol(target_idx=idx, manual=True))

        act_ct = menu.addAction("👻 鼠标穿透模式（点击直达底层工作窗口）")
        act_ct.setCheckable(True)
        act_ct.setChecked(self._click_through)
        act_ct.triggered.connect(self.toggle_click_through)

        act_dodge = menu.addAction("🙈 鼠标靠近自动躲猫猫（贴边半透明避让）")
        act_dodge.setCheckable(True)
        act_dodge.setChecked(getattr(self.config, "auto_dodge_enabled", False))
        act_dodge.triggered.connect(self.toggle_auto_dodge)

    def _volume_menu_title(self) -> str:
        if not getattr(self.config, "voice_pack_enabled", True) or float(getattr(self.config, "voice_volume", 0.35)) <= 0.01:
            return "🔇 音量档位（当前：静音）"
        pct = int(round(float(getattr(self.config, "voice_volume", 0.35)) * 100))
        return f"🔉 音量与轻声档位（当前 {pct}%）"

    def _rebuild_tray_menu(self) -> None:
        menu = QtWidgets.QMenu()
        menu.setStyleSheet(MENU_STYLESHEET)
        menu.addAction(f"💬 召唤鲸鲸斗嘴 ({self.config.hotkey_display()})", self.toggle_chat_panel)
        menu.addAction("✨ 打开星环功能菜单", self.open_radial_menu)
        menu.addAction("🍚 喂大肥鱼吃白饭（也支持直接拖文件/图片投喂！）", self.feed_white_rice)
        menu.addAction("🎭 触发大肥鱼整活名梗", self.trigger_meme_skit)
        menu.addSeparator()
        self._add_audio_and_comfort_submenus(menu)
        menu.addSeparator()
        menu.addAction("👀 偷看屏幕多模态吐槽", self.peek_screen_now)
        menu.addAction("📋 剪贴板快问（翻译/排错/点评）", self.ask_clipboard_now)
        menu.addAction("🍅 开启 25 分钟海洋番茄钟", lambda: self.start_pomodoro(25))
        menu.addAction("📊 查看今日摸鱼 & 吃米日报", self.open_daily_report)
        menu.addSeparator()
        menu.addAction("🛋 倚靠桌面图标坐下", self.start_lean_icon)
        menu.addAction("🏃 偷拖桌面图标玩", self.start_drag_icon)
        menu.addAction("🦘 在桌面图标上跳房子", self.start_hop_icons)
        menu.addAction("🧗 把图标/窗口当攀岩爬上去", self.start_climb_icon_or_window)
        menu.addAction("🔧 立刻归位所有被拖过的图标", self.restore_dragged_icons)
        menu.addSeparator()
        menu.addAction("↙ 乖乖坐左下角", self.dock_bottom_left)
        menu.addAction("↘ 乖乖坐右下角", self.dock_bottom_right)
        menu.addAction("🎮 放手自己去玩", self.set_free_play)
        menu.addAction("🤫 切换安静/爱聊模式", self.toggle_quiet_mode)
        menu.addSeparator()
        menu.addAction("🏠 召回主屏右下角", self.recall_home)
        menu.addAction("⚙ 打开设置中心", self.open_settings_dialog)
        menu.addAction("退出鲸鲸桌宠", self.quit_app)
        self.tray.setContextMenu(menu)

    def _on_tray_activated(self, reason: QtWidgets.QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QtWidgets.QSystemTrayIcon.Trigger, QtWidgets.QSystemTrayIcon.DoubleClick):
            if self._click_through:
                self.set_click_through(False)
            else:
                self.toggle_chat_panel()

    def _greet_on_launch(self) -> None:
        self.state = "SMUG"
        self.state_timer = 4.2
        self.sfx.play_event("greet", fallback_sfx="wheel", exact_stem="greet_01")
        self.sprites.trigger_bounce(-3.2)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.45, 9)
        self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.55, 6)
        hk = self.config.hotkey_display()
        msg = (
            f"Ciallo～尊贵的深海蓝鲸大明星鲸鲸驾到！点我一下就能打开星环菜单喂我吃白饭、摸头或让我爬图标，"
            f"按 {hk} 随时跟我对线斗嘴！敢喊我大肥鱼小心我把你图标拖去跟回收站结拜哦略略略！😈"
        )
        self.say(msg, emotion="smug", speak_voice=True)

    # ---------------- Radial Click Menu, White-Rice Feeding & Meme Skits ----------------
    def open_radial_menu(self) -> None:
        if self.radial_menu.isVisible():
            self.radial_menu.hide()
            return
        # Freeze ALL locomotion immediately so 鲸鲸 stands/sits politely in place while you pick options!
        self._cancel_icon_activities(restore_if_dragging=True)
        self.vel_x = self.vel_y = 0.0
        if self.state not in ("SIT", "SLEEP"):
            self.state = "IDLE"
        self.state_timer = max(self.state_timer, 12.0)
        # Hide floating speech bubble temporarily so it never overlaps the radial buttons!
        if self.bubble.isVisible():
            self.bubble.hide()

        snap = self._get_fresh_scene()
        self.sfx.play_sfx_only("wheel")
        self.sprites.trigger_squash(1.08, 0.93)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.5, 6)
        self.radial_menu.open_around(
            self.geometry(),
            self._screen_geom(),
            self.mind.rice_bowls_fed,
            self.mind.total_tokens_eaten,
            self.mind.recent_rice_streak,
            scene_mode=snap.mode,
            scene_banner=snap.banner_summary(),
            behavior_mode=self.config.behavior_mode,
            chattiness=self.config.chattiness,
        )

    def _on_radial_action(self, act: str) -> None:
        if act == "feed_rice":
            self.feed_white_rice()
        elif act == "pat":
            self._trigger_head_pat()
        elif act == "open_chat":
            self.toggle_chat_panel()
        elif act == "meme_skit":
            self.trigger_meme_skit()
        elif act == "climb_icon":
            self.start_climb_icon_or_window()
        elif act == "hop_icons":
            self.start_hop_icons()
        elif act == "drag_icon":
            self.start_drag_icon()
        elif act == "lean_icon":
            self.start_lean_icon()
        elif act == "dock_bl":
            self.dock_bottom_left()
        elif act == "dock_br":
            self.dock_bottom_right()
        elif act == "free_play":
            self.set_free_play()
        elif act == "toggle_quiet":
            self.toggle_quiet_mode()
        elif act == "quiet_mode":
            self.set_quiet_mode(True)
        elif act == "talk_more":
            self.set_quiet_mode(False)
        elif act == "tease_fat":
            self.handle_user_chat("大肥鱼鲸鲸，今天又偷偷吃了几碗白饭摸鱼呀？")
        elif act == "restore_icons":
            self.restore_dragged_icons()
        elif act == "sleep":
            self._toggle_sleep()
        elif act == "recall_home":
            self.recall_home()
        elif act == "open_settings":
            self.open_settings_dialog()
        elif act == "peek_screen":
            self.peek_screen_now()
        elif act == "ask_clipboard":
            self.ask_clipboard_now()
        elif act == "start_pomodoro":
            self.start_pomodoro(25)
        elif act.startswith("pomodoro:"):
            try:
                mins = int(act.split(":", 1)[1])
            except Exception:
                mins = 25
            self.start_pomodoro(mins)
        elif act == "daily_report":
            self.open_daily_report()
        elif act == "cross_screen":
            self.start_cross_screen_patrol(manual=True)
        elif act.startswith("cross_screen:dir:"):
            self.start_cross_screen_patrol(direction=act.split(":", 2)[2], manual=True)
        elif act.startswith("cross_screen:"):
            try:
                tidx = int(act.split(":", 1)[1])
            except Exception:
                tidx = None
            self.start_cross_screen_patrol(target_idx=tidx, manual=True)
        elif act == "toggle_click_through":
            self.toggle_click_through()
        elif act == "toggle_auto_dodge":
            self.toggle_auto_dodge()
        elif act == "volume_soft":
            self.set_volume_preset("soft")
        elif act == "volume_mute":
            self.set_volume_preset("mute")

    # ---------------- Position Docking, Free-Play & Chattiness Controls ----------------
    def dock_bottom_left(self, silent: bool = False) -> None:
        """Trot smoothly to the bottom-left corner and sit quietly facing inward."""
        self._cancel_icon_activities(restore_if_dragging=True)
        self.config.behavior_mode = "DOCK_BL"
        self.config.save()
        self._sync_mind_timer()
        avail = self._screen_geom()
        tx = float(avail.left() + 18)
        ty = self._floor_y()
        self._arrival_facing_right = True
        self.walk_target_x, self.walk_target_y = tx, ty
        self.pending_arrival_mode = "dock_sit"
        self.state = "WALK"
        self.state_timer = 14.0
        self.sprites.facing_right = tx >= self.pos_x
        if not silent:
            self.sfx.play_sfx_only("click")
            self.say("收到~ 本鲸乖乖去左下角坐着晃脚脚，绝不挡你看屏幕！有事随时点我哦~", emotion="happy", duration_ms=4400)

    def dock_bottom_right(self, silent: bool = False) -> None:
        """Trot smoothly to the bottom-right corner and sit quietly facing inward."""
        self._cancel_icon_activities(restore_if_dragging=True)
        self.config.behavior_mode = "DOCK_BR"
        self.config.save()
        self._sync_mind_timer()
        avail = self._screen_geom()
        tx = float(avail.right() - self.width() - 22)
        ty = self._floor_y()
        self._arrival_facing_right = False
        self.walk_target_x, self.walk_target_y = tx, ty
        self.pending_arrival_mode = "dock_sit"
        self.state = "WALK"
        self.state_timer = 14.0
        self.sprites.facing_right = tx >= self.pos_x
        if not silent:
            self.sfx.play_sfx_only("click")
            self.say("好哒，右下角黄金挂机位占领完毕！本大明星在这儿安安静静坐着陪你~", emotion="happy", duration_ms=4400)

    def set_free_play(self) -> None:
        """Let 鲸鲸 explore freely with anti-repeat comfortable pacing."""
        self._cancel_icon_activities(restore_if_dragging=True)
        self.config.behavior_mode = "FREE_PLAY"
        if self.config.activity_level == 0:
            self.config.activity_level = 1
        self.config.save()
        self._sync_mind_timer()
        self.state = "JUMP"
        self.state_timer = 1.8
        self.sfx.play_event("excited", fallback_sfx="hop", exact_stem="excited_03")
        self.sprites.trigger_bounce(-3.2)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.45, 8)
        self.say("耶！放风解禁啦~ 本鲸自己找乐子去咯，保证优雅不鬼畜嘿嘿！😈", emotion="excited", duration_ms=4200)

    def set_quiet_mode(self, quiet: bool) -> None:
        if quiet:
            if self.config.chattiness > 0:
                self._prev_chattiness = int(self.config.chattiness)
            self.config.chattiness = 0
            self.config.save()
            self._sync_mind_timer()
            self.voice.stop_speaking()
            self.say("好嘛好嘛嫌本鲸话多！那我闭麦开启绝对安静模式，只有你叫我才搭理你哦 🤫", emotion="pout", duration_ms=3600)
        else:
            self.config.chattiness = max(1, self._prev_chattiness)
            if self.config.behavior_mode == "FOCUS_QUIET":
                self.config.behavior_mode = "FREE_PLAY"
            self.config.save()
            self._sync_mind_timer()
            self.say("解禁开口咯！本深海大明星重新上线，随时准备陪你斗嘴皮子~ 😈", emotion="smug", duration_ms=4000)

    def toggle_quiet_mode(self) -> None:
        is_quiet = (self.config.chattiness <= 0) or (self.config.behavior_mode == "FOCUS_QUIET")
        self.set_quiet_mode(not is_quiet)

    def set_chattiness_level(self, level: int) -> None:
        level = max(0, min(3, int(level)))
        if level > 0:
            self._prev_chattiness = level
        self.config.chattiness = level
        self.config.save()
        self._sync_mind_timer()
        labels = {
            0: "绝对安静模式：本鲸乖乖闭嘴，只有你叫我才出声哦 🤫",
            1: "适中舒适档：干活不打扰你，偶尔出来吐个槽~ ✨",
            2: "活泼爱聊档：定时冒泡陪你斗嘴，切应用顺手查岗！😈",
            3: "塔菲附体·超级话痨档：杂鱼主人准备好迎接高频嘴炮吧略略略！🔥",
        }
        self.say(labels[level], emotion="smug" if level >= 2 else "happy", duration_ms=4200)

    def feed_white_rice(self) -> None:
        """Classic DeepSeek meme: 喂大肥鱼吃白饭 (eat too many bowls -> 晕碳犯困!)."""
        self._cancel_icon_activities(restore_if_dragging=True)
        self.mind.rice_bowls_fed += 1
        self.mind.recent_rice_streak += 1
        self.mind.snacks_fed += 1
        self.daily_stats.ensure_today()
        self.daily_stats.rice_bowls += 1
        self.daily_stats.save()
        self.mind.mood += 9
        self.mind.affinity += 3
        self.mind.energy += 24
        self.mind.hunger = min(100.0, getattr(self.mind, "hunger", 85.0) + 38.0)
        self.mind.save()
        self.chat_panel.refresh_all()

        bowls = self.mind.rice_bowls_fed
        self.particles.emit_rice_bowl(self.width() * 0.5, self.height() * 0.46)
        self.sprites.trigger_squash(1.14, 0.87)

        if self.mind.recent_rice_streak >= 3:
            # 炫太多白饭触发经典“晕碳犯困”名场面！
            self.mind.recent_rice_streak = 0
            self.mind.save()
            self.state = "EAT_RICE"
            self.state_timer = 2.6
            self.sfx.play_event("sleepy", fallback_sfx="rice", exact_stem="sleepy_01", priority=True)
            self.say(
                f"嗝～连炫三大碗大白饭（累计 {bowls} 碗），本大肥鱼彻底晕碳啦……"
                "我去抱尾巴眯一会儿，你的代码自己测完告诉我 Zzz 🍚💤",
                emotion="sleepy",
                speak_voice=True,
                duration_ms=7500,
            )
            QtCore.QTimer.singleShot(2700, self._enter_carb_coma)
            return

        self.sfx.play_event("rice", priority=True)
        self.state = "EAT_RICE"
        self.state_timer = 5.2
        lines = [
            f"哇呜！！热腾腾的大白米饭（第 {bowls} 碗）！嚼嚼嚼…谁说本鲸只吃白饭不干活的！吃饱了更有算力帮你……摸鱼咯！略略略🍚",
            f"炫完第 {bowls} 碗白饭！主人天下第一大方喵～诶等等，本鲸连菜都没配就光吃白饭，你这杂鱼主人是不是抠门扣我 Token 啦！🍚",
            f"咔嚓咔嚓香喷喷的大白饭！能量 +100%！本鲸宣布：这碗白饭算预支的算力口粮，我去吃饭了，测完记得叫我哦！😈🍚",
        ]
        self.say(random.choice(lines), emotion="eat_rice", speak_voice=True, duration_ms=6800)

    def _enter_carb_coma(self) -> None:
        if self.state == "EAT_RICE":
            self.state = "SLEEP"
            self.state_timer = 18.0

    def trigger_meme_skit(self) -> None:
        """Perform an authentic DeepSeek 大肥鱼 community meme skit with bespoke sprite!"""
        self._cancel_icon_activities(restore_if_dragging=True)
        skits = ["server_busy", "cinema", "beg_rice", "outsource", "ciallo"]
        skit = skits[self._meme_skit_idx % len(skits)]
        self._meme_skit_idx += 1

        if skit == "server_busy":
            self.state = "SERVER_BUSY"
            self.state_timer = 5.4
            self.sfx.play_event("busy", fallback_sfx="splash", exact_stem="busy_01", priority=True)
            self.particles.emit_server_busy(self.width() * 0.5, self.height() * 0.36)
            self.say(
                "⚠ 服务器繁忙，请稍后重试……（小声：其实是本鲸算力烧冒烟想去吃白饭了，测完告诉我略略略~）",
                emotion="busy",
                speak_voice=True,
            )
        elif skit == "cinema":
            self.state = "CINEMA"
            self.state_timer = 5.2
            self.sfx.play_event("cinema", exact_stem="cinema_01", priority=True)
            self.sprites.trigger_bounce(-2.2)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.38, 12)
            self.say(
                "✋😐🤚 Absolute Cinema！！主人这波操作简直是年度神片，本大肥鱼宣布直接收录进深海博物馆！",
                emotion="cinema",
                speak_voice=True,
            )
        elif skit == "beg_rice":
            self.state = "BEG_RICE"
            self.state_timer = 5.6
            self.sfx.play_event("beg_rice", fallback_sfx="rice", exact_stem="beg_rice_01", priority=True)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.42, 6)
            self.say(
                f"呜呜呜主人～本鲸连一口白饭都没吃饱（累计才炫了 {self.mind.rice_bowls_fed} 碗），"
                "Token 见底啦，大肥鱼需要充值吃白饭喵～🥺🍚",
                emotion="beg_rice",
                speak_voice=True,
            )
        elif skit == "outsource":
            self.state = "SMUG"
            self.state_timer = 5.2
            self.sfx.play_event("smug", fallback_sfx="wheel", exact_stem="smug_04", priority=True)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.36, 8)
            self.say(
                "这活看着好费脑细胞呀…本鲸决定发扬职场精神，悄悄层层外包给隔壁千问和 Claude 大小姐干！"
                "我去吃饭了，测完记得告诉我哦略略略！😈",
                emotion="smug",
                speak_voice=True,
            )
        else:
            self.state = "JUMP"
            self.state_timer = 3.2
            self.sfx.play_event("greet", fallback_sfx="wheel", exact_stem="greet_04", priority=True)
            self.sprites.trigger_bounce(-3.8)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.42, 10)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.55, 6)
            self.say(
                "Ciallo～(∠・ω< )⌒★ 本鲸记小本本上啦！再不投喂白饭，我就召唤十万只大肥鱼发动赛博鱼灾占领你桌面！",
                emotion="excited",
                speak_voice=True,
            )

    # ---------------- Speaking & Thought Bubbles ----------------
    def say(
        self,
        text: str,
        emotion: str = "smug",
        is_thought: bool = False,
        speak_voice: bool = False,
        duration_ms: int = 7400,
    ) -> None:
        if self.fs_guard.is_hidden_for_fullscreen:
            return
        self.emotion = emotion
        self.bubble.show_message(text, emotion=emotion, is_thought=is_thought, duration_ms=duration_ms)
        anchor = self.geometry().adjusted(0, -64, 0, 0) if self.pomodoro.isVisible() else self.geometry()
        self.bubble.follow_anchor(anchor, self._screen_geom())
        if not is_thought:
            if speak_voice and self.config.voice_enabled:
                self.voice.speak(text)
            if self.state in ("IDLE", "SIT", "THINK"):
                self.state = "SMUG" if emotion == "smug" else "TALK"
                self.state_timer = max(2.4, min(6.2, len(text) * 0.085))
            self.sprites.trigger_squash(1.08, 0.93)

    def _on_speaking_state(self, speaking: bool) -> None:
        self.is_speaking = speaking
        if not speaking and self.state == "TALK":
            self.state = "IDLE"
            self.state_timer = 1.8

    # ---------------- Hotkey & Panel Controls ----------------
    def _on_global_hotkey(self, hotkey_id: int) -> None:
        if hotkey_id == HOTKEY_CHAT_ID:
            self.toggle_chat_panel()

    def toggle_chat_panel(self) -> None:
        self.radial_menu.hide()
        if self.chat_panel.isVisible():
            self.chat_panel.hide()
        else:
            self.chat_panel.summon_near(self.geometry(), self._screen_geom())
            self.sprites.trigger_squash(1.08, 0.92)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.35, 4)

    def toggle_voice(self) -> None:
        self.config.voice_pack_enabled = not getattr(self.config, "voice_pack_enabled", True)
        if self.config.voice_pack_enabled and float(getattr(self.config, "voice_volume", 0.35)) <= 0.01:
            self.config.voice_volume = 0.35
        if not self.config.voice_pack_enabled:
            self.sfx.stop_all()
            self.voice.stop_speaking()
        self.config.save()
        self._rebuild_tray_menu()
        self.chat_panel.refresh_all()
        if self.config.voice_pack_enabled:
            self.sfx.play_sfx_only("wheel")
        self.say(
            "切~ 嫌本鲸吵啦？先闭麦静音，用眼神鄙视你！🔇" if not self.config.voice_pack_enabled else f"大肥鱼语音包上线咯（轻柔 {int(self.config.voice_volume*100)}% 音量，0 显存占用）！🔊😈",
            emotion="smug",
            speak_voice=False,
            duration_ms=3800,
        )

    def set_volume_preset(self, preset: str) -> None:
        """One-click gentle audio preset (mute / soft 35% / medium 65% / loud 95%)."""
        presets = {
            "mute": (False, 0.0, 0.0, "🔇 已切到静音模式：安静文字陪伴，绝不吵你干活~"),
            "soft": (True, 0.35, 0.45, "🔉 已切到轻柔陪伴档（35% 音量 + 12 秒防刷屏冷却），耳朵超舒服~"),
            "medium": (True, 0.65, 0.65, "🔊 已切到适中音量档（65%），清晰又元气！"),
            "loud": (True, 0.95, 0.85, "📢 已切到响亮原声档（95%），大肥鱼火力全开啦！"),
        }
        vp, vv, sv, msg = presets.get(preset, presets["soft"])
        self.config.voice_pack_enabled = vp
        self.config.voice_volume = vv
        self.config.sfx_volume = sv
        if not vp:
            self.sfx.stop_all()
        self.config.save()
        self._rebuild_tray_menu()
        self.chat_panel.refresh_all()
        if vp:
            self.sfx.play_sfx_only("wheel")
        self.say(msg, emotion="happy" if vp else "smug", speak_voice=False, duration_ms=3800)

    def set_click_through(self, enabled: bool) -> None:
        """Toggle Win32 WS_EX_TRANSPARENT so clicks pass straight through 鲸鲸 to underlying work windows."""
        self._click_through = bool(enabled)
        if self._click_through:
            self.radial_menu.hide()
            self._dodge_active = False
            self._dodge_visual_t = 0.0
            _set_win32_click_through(int(self.winId()), True)
            self.setWindowOpacity(0.42)
            self.say(
                "👻 穿透模式开启！现在本鲸变半透明幽灵，你的鼠标可以直接穿透我点击底层窗口啦（点击右下角托盘图标可随时恢复）~",
                emotion="smug",
                duration_ms=4800,
            )
        else:
            _set_win32_click_through(int(self.winId()), False)
            self.setWindowOpacity(1.0)
            self.sfx.play_sfx_only("wheel")
            self.say("✨ 实体回归！本深海大明星重新接受摸头和投喂白饭咯~", emotion="happy", duration_ms=3400)
        self._rebuild_tray_menu()

    def toggle_click_through(self) -> None:
        self.set_click_through(not self._click_through)

    def toggle_auto_dodge(self) -> None:
        self.config.auto_dodge_enabled = not getattr(self.config, "auto_dodge_enabled", False)
        self.config.save()
        if not self.config.auto_dodge_enabled and self._dodge_active:
            self._dodge_active = False
            self._dodge_visual_t = 0.0
            if not self._click_through:
                _set_win32_click_through(int(self.winId()), False)
                self.setWindowOpacity(1.0)
        self._rebuild_tray_menu()
        self.say(
            "🙈 自动躲猫猫已开启！鼠标靠近我时本鲸会自动半透明贴边避让，绝不挡住你的按钮~"
            if self.config.auto_dodge_enabled
            else "🙈 自动躲猫猫已关闭，本鲸大大方方坐着陪你！",
            emotion="happy",
            duration_ms=4200,
        )

    def start_cross_screen_patrol(
        self,
        target_idx: Optional[int] = None,
        direction: str = "",
        manual: bool = False,
    ) -> None:
        """Plan & launch a smooth multi-monitor WALK -> CLIMB/FALL -> WALK route across real monitor seams!"""
        self.monitors.refresh()
        if self.monitors.count < 2:
            if manual:
                self.say(
                    "主人目前只检测到 1 块显示器哦~ 接上副屏后本鲸就能顺着边框在多个屏幕之间爬来爬去巡逻啦！🖥️",
                    emotion="think",
                    duration_ms=4500,
                )
            return

        cur_nd = self._current_screen_node()
        if direction and target_idx is None:
            for seam in self.monitors.seams:
                if seam.a == cur_nd.index and seam.direction == direction:
                    target_idx = seam.b
                    break
            if target_idx is None and manual:
                dir_cn = {"up": "上面", "down": "下面", "left": "左边", "right": "右边"}.get(direction, direction)
                self.say(f"咦？当前这块「{cur_nd.label()}」的{dir_cn}没有接副屏呀~ 我随机换块副屏去逛逛！", emotion="think", duration_ms=3600)

        tgt, waypoints = self.monitors.plan_cross_screen_route(
            self.pos_x,
            self.pos_y,
            self.width(),
            self.height(),
            target_idx=target_idx,
        )
        if tgt is None or not waypoints:
            return

        self._cancel_icon_activities(restore_if_dragging=True)
        self._screen_route = list(waypoints)
        self._screen_route_target = tgt
        self._screen_route_manual = manual
        self._cross_visual_mode = waypoints[0][0]
        self.state = "CROSS_SCREEN"
        self.state_timer = 35.0
        self.sfx.play_sfx_only("hop")
        self.sprites.trigger_squash(0.90, 1.12)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.45, 7)
        if manual or self.config.chattiness >= 2:
            self.say(
                f"出发探险！沿着屏幕边框爬去「{tgt.label()}」巡逻咯！🖥️✨",
                emotion="excited",
                duration_ms=4000,
            )

    def open_settings_dialog(self) -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        self.vel_x = self.vel_y = 0.0
        if self.state not in ("SIT", "SLEEP"):
            self.state = "IDLE"
        self._settings_open = True
        try:
            dlg = SettingsDialog(self.config, self.mind, self.brain, self)
            dlg.settings_saved.connect(self._on_settings_saved)
            dlg.exec()
        finally:
            self._settings_open = False

    def _on_settings_saved(self) -> None:
        self._update_pet_size()
        self._apply_window_flags(initial=False)
        self._register_hotkey()
        self._sync_mind_timer()
        self._rebuild_tray_menu()
        self.fs_guard.set_enabled(getattr(self.config, "fullscreen_autohide", True))
        self.chat_panel.refresh_all()
        self.pos_x, self.pos_y = self._clamp_pet_pos(self.pos_x, self.pos_y)
        self.move(int(self.pos_x), int(self.pos_y))
        if self.config.behavior_mode == "DOCK_BL":
            self.dock_bottom_left(silent=True)
        elif self.config.behavior_mode == "DOCK_BR":
            self.dock_bottom_right(silent=True)
        self.say("新设置搞定啦！节奏和话痨程度都按你喜欢的调好咯~ ✨", emotion="happy", speak_voice=self.config.chattiness > 0)

    def recall_home(self) -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        self.monitors.refresh()
        primary = self.monitors.primary_node()
        avail = primary.avail
        self.pos_x = float(avail.right() - self.width() - 48)
        self.pos_y = primary.floor_y(self.height())
        self.vel_x = self.vel_y = 0.0
        self.state = "JUMP"
        self.state_timer = 1.2
        self.move(int(self.pos_x), int(self.pos_y))
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.5, 9)
        self.say("瞬移回主屏大本营啦！哼哼，想抓本鲸还早着呢~", emotion="excited")

    def restore_dragged_icons(self) -> None:
        cnt = self.scanner.restore_all_icons()
        self._drag_icon_live_pos = None
        if cnt > 0:
            self.say(f"切~ 帮你把玩过的 {cnt} 个真实图标乖乖放回原位啦！真小气，借玩一下都不行哼！", emotion="pout", duration_ms=4200)
        else:
            self.say("本鲸发誓！你的桌面图标现在整齐得一尘不染，根本没被我藏起来哦~（眼神飘忽）", emotion="smug", duration_ms=4000)

    def _cancel_icon_activities(self, restore_if_dragging: bool = False) -> None:
        self.walk_target_x = self.walk_target_y = None
        self.pending_arrival_mode = ""
        self.target_icon = None
        self.target_ui_elem = None
        self.perched_window = None
        self._hop_targets.clear()
        self._climb_waypoints.clear()
        self._climb_icons.clear()
        self._climb_names.clear()
        self._screen_route.clear()
        self._screen_route_target = None
        self._screen_route_manual = False
        self._drag_icon_live_pos = None
        self.sprites.lean_dir = 0
        if restore_if_dragging and self._drag_icon_obj is not None and self.config.auto_restore_dragged_icon:
            self.scanner.restore_icon(self._drag_icon_obj.index)
        elif self._drag_icon_obj is not None:
            self.scanner.set_icon_selected(self._drag_icon_obj.index, False)
            self.scanner.restore_snap_to_grid()
        self._drag_icon_obj = None
        self._drag_icon_phase = ""

    # ---------------- Chat & Voice Pipeline ----------------
    def _build_desktop_context(self) -> str:
        snap = self.scene.current_snapshot()
        parts: list[str] = []
        desc = snap.describe_for_llm()
        if desc:
            parts.append(desc)
        if self.state == "LEAN_ICON" and self.target_icon:
            parts.append(f"鲸鲸正倚靠在真实桌面图标「{self.target_icon.name}」旁边坐着摸鱼")
        elif self.state == "LEAN_ICON" and self.target_ui_elem:
            parts.append(f"鲸鲸正倚靠在当前应用控件「{self.target_ui_elem.name}」旁边监工")
        elif self.state == "PULL_ICON" and self._drag_icon_obj:
            parts.append(f"鲸鲸正在真拖主人的桌面图标「{self._drag_icon_obj.name}」")
        elif self.state == "CLIMB" and self._climb_names:
            parts.append(f"鲸鲸正在攀爬「{self._climb_names[-1]}」")
        elif self.state == "HOP_ICONS" and self._hop_targets:
            parts.append("鲸鲸正在跳房子蹦迪")
        return "；".join(parts)

    def handle_user_chat(self, user_text: str) -> None:
        # Check if user explicitly asked for instant Screen Vision Peek / Clipboard / Pomodoro / Daily Report
        local_cmd = parse_local_command(user_text)
        if local_cmd and local_cmd.get("name") == "pet_action":
            act = str((local_cmd.get("args") or {}).get("action", ""))
            if act == "peek_screen":
                self.peek_screen_now(user_question=user_text)
                return
            if act == "ask_clipboard":
                self.ask_clipboard_now()
                return
            if act == "daily_report":
                self.open_daily_report()
                return

        self._last_user_chat_text = user_text
        self.daily_stats.ensure_today()
        self.daily_stats.chats_count += 1
        self._cancel_icon_activities(restore_if_dragging=True)
        self.state = "THINK"
        self.state_timer = 22.0
        self.emotion = "think"
        self.chat_panel.set_thinking(True)
        self.chat_panel.refresh_all()
        self.bubble.show_message("唔…让本鲸想想怎么优雅地嘴炮回去…", emotion="think", is_thought=True, duration_ms=14000)
        anchor = self.geometry().adjusted(0, -64, 0, 0) if self.pomodoro.isVisible() else self.geometry()
        self.bubble.follow_anchor(anchor, self._screen_geom())

        ctx = self._build_desktop_context()
        self.brain.chat_async(
            user_text,
            ctx,
            on_done=lambda res: self._chat_done_sig.emit(res),
            on_partial=lambda txt: self._chat_partial_sig.emit(txt),
        )

    def _on_chat_stream_partial(self, partial_text: str) -> None:
        """Throttled 60fps-safe live SSE typewriter update for both Chat Panel and floating Bubble."""
        now = time.monotonic()
        if now - self._last_stream_ui_ts < 0.055:
            return
        self._last_stream_ui_ts = now
        self.chat_panel.set_streaming_preview(partial_text)
        if not self.fs_guard.is_hidden_for_fullscreen:
            self.bubble.update_streaming_text(partial_text, emotion="talk")
            anchor = self.geometry().adjusted(0, -64, 0, 0) if self.pomodoro.isVisible() else self.geometry()
            self.bubble.follow_anchor(anchor, self._screen_geom())
            if self.state == "THINK":
                self.state = "TALK"

    def _sync_daily_tokens(self) -> None:
        cur = int(self.mind.total_tokens_eaten)
        delta = cur - self._last_tokens_snapshot
        if delta > 0:
            self.daily_stats.ensure_today()
            self.daily_stats.tokens_eaten += delta
        self._last_tokens_snapshot = cur

    def _on_chat_reply(self, res: dict[str, Any]) -> None:
        self._sync_daily_tokens()
        self.chat_panel.set_thinking(False)
        reply = res.get("reply", "")
        emotion = res.get("emotion", "smug")

        # Execute requested desktop command: prefer LLM tool_call, ALWAYS fall back to local intent parser!
        tool_call = res.get("tool_call") or parse_local_command(self._last_user_chat_text)
        if tool_call:
            ok, note = self.cmd_exec.execute(tool_call)
            if note:
                reply = f"{reply}\n✦ {note}"
                if self.mind.chat_history and self.mind.chat_history[-1].get("role") == "assistant":
                    self.mind.chat_history[-1]["content"] = reply
                    self.mind.save()
        self.chat_panel.refresh_all()

        if emotion == "eat_rice":
            self.state = "EAT_RICE"
            self.state_timer = 4.8
            self.particles.emit_rice_bowl(self.width() * 0.5, self.height() * 0.46)
        elif emotion == "beg_rice":
            self.state = "BEG_RICE"
            self.state_timer = 4.8
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.42, 5)
        elif emotion == "cinema":
            self.state = "CINEMA"
            self.state_timer = 4.6
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.38, 10)
        elif emotion == "busy":
            self.state = "SERVER_BUSY"
            self.state_timer = 4.8
            self.particles.emit_server_busy(self.width() * 0.5, self.height() * 0.36)
        elif emotion == "smug":
            self.state = "SMUG"
            self.state_timer = max(3.4, min(6.5, len(reply) * 0.095))
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.36, 7)
        elif emotion == "pout":
            self.state = "POUT"
            self.state_timer = 4.4
            self.particles.emit_splash(self.width() * 0.5, self.height() * 0.48, 9)
        elif emotion == "shy":
            self.state = "PAT"
            self.state_timer = 4.0
            self.particles.emit_hearts(self.width() * 0.5, self.height() * 0.35, 6)
        elif emotion == "excited":
            self.state = "JUMP"
            self.state_timer = 2.6
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.42, 10)
        elif emotion == "sleepy":
            self.state = "SLEEP"
            self.state_timer = 10.0
        else:
            self.state = "TALK"
            self.state_timer = max(2.8, min(6.5, len(reply) * 0.09))
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.42, 4)

        if not self.fs_guard.is_hidden_for_fullscreen:
            self.sfx.play_chat_emotion(emotion)
        self.say(reply, emotion=emotion, speak_voice=True)

    def _on_ptt_pressed(self) -> None:
        if not self.voice.start_recording():
            self.say("呜，麦克风罢工啦，杂鱼主人先打字跟我对线吧~", emotion="think", duration_ms=3500)

    def _on_ptt_released(self) -> None:
        self.bubble.show_message("竖起鲸鱼鳍耳朵偷听你说啥…", emotion="think", is_thought=True, duration_ms=8000)
        self.bubble.follow_anchor(self.geometry(), self._screen_geom())
        self.voice.stop_recording_and_transcribe(
            lambda txt, err: self._stt_done_sig.emit(txt or "", err or "")
        )

    def _on_stt_result(self, text: str, err: str) -> None:
        if text:
            self.handle_user_chat(text)
        elif err:
            self.say(err, emotion="pout", duration_ms=4800)

    def handle_quick_action(self, action: str) -> None:
        if action in ("feed", "feed_rice"):
            self.feed_white_rice()
        elif action == "meme_skit":
            self.trigger_meme_skit()
        elif action == "pat":
            self._trigger_head_pat()
        elif action == "lean_icon":
            self.start_lean_icon()
        elif action == "drag_icon":
            self.start_drag_icon()
        elif action == "hop_icons":
            self.start_hop_icons()
        elif action == "climb_icon":
            self.start_climb_icon_or_window()
        elif action == "poke_icon":
            self.start_poke_icon()
        elif action == "tease_fat":
            self.handle_user_chat("大肥鱼鲸鲸，你今天是不是又圆润了一点呀？")
        elif action == "think_now":
            self._trigger_autonomous_thought(force=True)
        elif action == "peek_screen":
            self.peek_screen_now()
        elif action == "ask_clipboard":
            self.ask_clipboard_now()
        elif action == "start_pomodoro":
            self.start_pomodoro(25)
        elif action == "daily_report":
            self.open_daily_report()

    # ---------------- v1.1.0 Superpowers: Vision Peek, Clipboard, Pomodoro, Daily Report, Fullscreen ----------------
    def peek_screen_now(self, user_question: str = "") -> None:
        """Privacy-safe on-demand screen capture + multimodal witty critique / bug help."""
        self.sfx.play_event("peek", exact_stem="peek_01")
        self.radial_menu.hide()
        self._cancel_icon_activities(restore_if_dragging=True)
        self.daily_stats.ensure_today()
        self.daily_stats.peeks_count += 1
        self._last_user_chat_text = ""

        # Briefly hide own bubble so screenshot sees user's real screen cleanly
        self.bubble.hide()
        QtWidgets.QApplication.processEvents()
        try:
            img_b64, title, _w, _h = capture_screen_for_vision(max_side=1024, quality=76)
        except Exception as exc:
            self.say(f"呜哇，没抓到屏幕画面…（{str(exc)[:60]}）", emotion="pout", duration_ms=4200)
            return

        self.state = "THINK"
        self.state_timer = 24.0
        self.emotion = "think"
        self.chat_panel.set_thinking(True)
        self.chat_panel.refresh_all()
        self.bubble.show_message(f"👀 正在悄悄偷看「{title[:18]}」的画面…", emotion="think", is_thought=True, duration_ms=14000)
        anchor = self.geometry().adjusted(0, -64, 0, 0) if self.pomodoro.isVisible() else self.geometry()
        self.bubble.follow_anchor(anchor, self._screen_geom())
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.35, 7)

        self.brain.peek_screen_async(
            img_b64=img_b64,
            app_title=title,
            user_question=user_question,
            on_done=lambda res: self._chat_done_sig.emit(res),
            on_partial=lambda txt: self._chat_partial_sig.emit(txt),
        )

    def ask_clipboard_now(self) -> None:
        """Read current Windows clipboard text and ask 鲸鲸 to translate / debug / roast it live."""
        cb = QtWidgets.QApplication.clipboard()
        clip_txt = (cb.text() if cb is not None else "").strip()
        if not clip_txt:
            self.sfx.play_event("pout", fallback_sfx="click")
            self.say("你剪贴板里空空如也呀杂鱼主人！先 Ctrl+C 复制一段报错、英文或聊天记录再点我~ 📋", emotion="pout", duration_ms=4500)
            return
        self.sfx.play_event("peek", fallback_sfx="click", exact_stem="peek_02")

        self._last_user_chat_text = ""
        self._cancel_icon_activities(restore_if_dragging=True)
        self.state = "THINK"
        self.state_timer = 22.0
        self.emotion = "think"
        self.chat_panel.set_thinking(True)
        self.chat_panel.refresh_all()
        self.bubble.show_message("📋 正在火速阅读你的剪贴板内容…", emotion="think", is_thought=True, duration_ms=14000)
        anchor = self.geometry().adjusted(0, -64, 0, 0) if self.pomodoro.isVisible() else self.geometry()
        self.bubble.follow_anchor(anchor, self._screen_geom())
        self.brain.explain_clipboard_async(
            clip_txt,
            on_done=lambda res: self._chat_done_sig.emit(res),
            on_partial=lambda txt: self._chat_partial_sig.emit(txt),
        )

    def start_pomodoro(self, minutes: int = 25) -> None:
        """Start the floating Ocean Hourglass Pomodoro and tuck 鲸鲸 politely in the bottom-right corner."""
        self.sfx.play_event("pomodoro", fallback_sfx="wheel", exact_stem="pomodoro_01")
        self.pomodoro.start_focus(minutes)
        self.pomodoro.follow_anchor(self.geometry(), self._screen_geom())
        self.dock_bottom_right(silent=True)
        self.say(
            f"🍅 {minutes} 分钟深海专注番茄钟开启！本鲸先乖乖坐右下角举沙漏监工，敢偷摸鱼我待会儿就写进日报曝光你！",
            emotion="excited",
            duration_ms=5200,
        )

    def _on_pomodoro_finished(self, minutes: int) -> None:
        self.sfx.play_event("pomodoro", fallback_sfx="pomodoro_done", priority=True)
        self.daily_stats.ensure_today()
        self.daily_stats.pomodoros_done += 1
        self.daily_stats.save()
        self.mind.mood += 8
        self.mind.affinity += 4
        self.mind.save()
        self.chat_panel.refresh_all()
        self.state = "JUMP"
        self.state_timer = 4.2
        self.sprites.trigger_bounce(-4.0)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.36, 16)
        self.particles.emit_hearts(self.width() * 0.5, self.height() * 0.30, 8)
        self.say(
            f"🎉 {minutes} 分钟专注达成！！快起来喝口水伸个懒腰活动脖子！本大肥鱼宣布赏你一个摸头机会（顺便奖励我一碗白饭吧~）✨",
            emotion="excited",
            duration_ms=9000,
        )

    def _on_pomodoro_cancelled(self) -> None:
        self.sfx.play_sfx_only("click")
        self.say("番茄钟提前收摊啦~ 休息一下也好，别忘了随时喊本鲸继续监工哦！", emotion="smug", duration_ms=3800)

    def open_daily_report(self) -> None:
        """Open the 3:4 Xiaohongshu / WeChat Moments shareable Daily Focus & Rice Report card."""
        self.sfx.play_sfx_only("wheel")
        self._sync_daily_tokens()
        self.daily_stats.save()
        self._settings_open = True
        try:
            dlg = DailyReportDialog(self.daily_stats, self.mind, self.config, self)
            dlg.exec()
        finally:
            self._settings_open = False

    def _on_daily_stats_tick(self) -> None:
        """Every 10s, credit active window time cleanly if user isn't AFK (0 extra scan overhead)."""
        try:
            if get_user_idle_seconds() < 120.0:
                snap = self.scene.current_snapshot()
                label = snap.app_short_name() if snap.mode == "APP" else "Windows 桌面"
                self.daily_stats.record_active_slice(label, 10.0)
                # Gentle passive hunger decay (~11.5 / hour while active) -> silent cute BEG_RICE pose when < 25!
                self.mind.hunger = max(0.0, float(getattr(self.mind, "hunger", 85.0)) - 0.032)
            self._stats_tick_count += 1
            if self._stats_tick_count % 6 == 0:
                self._sync_daily_tokens()
                self.daily_stats.save()
        except Exception:
            pass

    def _on_fullscreen_entered(self, app_name: str) -> None:
        self._pomo_was_visible_before_fs = self.pomodoro.isVisible()
        self.radial_menu.hide()
        self.bubble.hide()
        if self._pomo_was_visible_before_fs:
            self.pomodoro.hide()
        self.hide()

    def _on_fullscreen_exited(self, app_name: str, duration_sec: float) -> None:
        self.show()
        self.raise_()
        if self._pomo_was_visible_before_fs and self.pomodoro._left_sec > 0:
            self.pomodoro.show()
            self.pomodoro.follow_anchor(self.geometry(), self._screen_geom())
        if duration_sec >= 15.0 and self.config.chattiness > 0:
            mins = max(1, int(round(duration_sec / 60.0)))
            short = (app_name or "全屏应用")[:16]
            self.sfx.play_event("greet", fallback_sfx="pat")
            self.say(
                f"哟~ 全屏沉浸在「{short}」里足足 {mins} 分钟终于出来啦？本鲸刚刚乖乖隐身绝没挡你视野，快夸我贴心！😈",
                emotion="smug",
                duration_ms=5600,
            )

    # ---------------- Scene-Aware Desktop Icon & Active-App UI Playground ----------------
    def _visible_desktop_icons(self, snap: Optional[SceneSnapshot] = None) -> list[DesktopIcon]:
        """Return ONLY live, unoccluded desktop icons actually visible within screen bounds."""
        s = snap if snap is not None else self._get_fresh_scene()
        avail = self._screen_geom()
        return [
            ic for ic in s.visible_icons
            if avail.left() <= ic.center_x <= avail.right()
            and avail.top() <= ic.center_y <= avail.bottom()
        ]

    def _pick_icon(self, icons: list[DesktopIcon], preferred_name: str = "") -> Optional[DesktopIcon]:
        if not icons:
            return None
        if preferred_name:
            for ic in icons:
                if preferred_name.lower() in ic.name.lower() or ic.name.lower() in preferred_name.lower():
                    return ic
        return random.choice(icons)

    def _rect_top_perch(self, cx: float, top_y: float) -> tuple[float, float]:
        tx = cx - self.width() * 0.5
        ty = top_y - self.height() * 0.86
        return self._clamp_pet_pos(tx, ty)

    # 1) 🛋️ 倚靠坐下：桌面模式下靠真实可见图标坐，应用模式下靠当前打开应用的真实控件/窗口边坐
    def start_lean_icon(self, preferred_name: str = "") -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        snap = self._get_fresh_scene()
        if snap.mode == "APP" and snap.active_window is not None:
            self._start_lean_app_ui(snap)
            return

        icons = self._visible_desktop_icons(snap)
        icon = self._pick_icon(icons, preferred_name)
        if icon is None:
            if snap.active_window is not None:
                self._start_lean_app_ui(snap)
            else:
                self._start_random_wander()
            return
        self.target_icon = icon
        avail = self._screen_geom()
        sit_right = icon.center_x < avail.right() - self.width() * 0.9
        if sit_right:
            tx = icon.right - self.width() * 0.28
            self._arrival_facing_right = True
            self._pending_lean_dir = -1
        else:
            tx = icon.x - self.width() * 0.72
            self._arrival_facing_right = False
            self._pending_lean_dir = 1
        ty = icon.bottom - self.height() * 0.92
        tx, ty = self._clamp_pet_pos(tx, ty)
        self.walk_target_x, self.walk_target_y = tx, ty
        self.pending_arrival_mode = "lean"
        self.state = "WALK"
        self.state_timer = 12.0
        self.sprites.facing_right = tx >= self.pos_x

    def _start_lean_app_ui(self, snap: SceneSnapshot) -> None:
        avail = self._screen_geom()
        win = snap.active_window
        if snap.ui_elements:
            el = random.choice(snap.ui_elements)
            self.target_ui_elem = el
            sit_right = el.center_x < avail.right() - self.width() * 0.85
            if sit_right:
                tx = el.right - self.width() * 0.25
                self._arrival_facing_right = True
                self._pending_lean_dir = -1
            else:
                tx = el.x - self.width() * 0.75
                self._arrival_facing_right = False
                self._pending_lean_dir = 1
            ty = el.bottom - self.height() * 0.88
            tx, ty = self._clamp_pet_pos(tx, ty)
            self.walk_target_x, self.walk_target_y = tx, ty
            self.pending_arrival_mode = "lean_ui"
            self.state = "WALK"
            self.state_timer = 11.0
            self.sprites.facing_right = tx >= self.pos_x
            return
        if win is not None:
            self._perch_on_open_window(win)
        else:
            self._start_random_wander()

    # 2) 🏃 桌面模式：原生真实拖动桌面图标；应用模式：围观当前应用真实控件并吐槽！
    def start_drag_icon(self, preferred_name: str = "") -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        snap = self._get_fresh_scene()
        if snap.mode == "APP" and snap.active_window is not None:
            self._start_inspect_app_ui(snap)
            return

        icons = self._visible_desktop_icons(snap)
        icon = self._pick_icon(icons, preferred_name)
        if icon is None:
            if snap.active_window is not None:
                self._start_inspect_app_ui(snap)
            else:
                self.say("咦？桌面上现在没有露出来的图标呀，切回桌面让本鲸真拖你的图标玩！", emotion="pout", duration_ms=4400)
            return
        self.target_icon = icon
        avail = self._screen_geom()
        pull_right = icon.center_x < avail.center().x()
        if pull_right:
            tx = icon.right - self.width() * 0.24
            self._arrival_facing_right = False
        else:
            tx = icon.x - self.width() * 0.76
            self._arrival_facing_right = True
        ty = icon.center_y - self.height() * 0.60
        tx, ty = self._clamp_pet_pos(tx, ty)
        self.walk_target_x, self.walk_target_y = tx, ty
        self.pending_arrival_mode = "drag"
        self.state = "WALK"
        self.state_timer = 12.0
        self.sprites.facing_right = tx >= self.pos_x

    def _start_inspect_app_ui(self, snap: SceneSnapshot) -> None:
        """In APP mode, walk right up beside a real visible UI tab/button/input box and roast it!"""
        avail = self._screen_geom()
        if snap.ui_elements:
            el = random.choice(snap.ui_elements)
            self.target_ui_elem = el
            go_right = el.center_x < avail.left() + self.width() * 0.75
            if go_right:
                tx = el.right - self.width() * 0.24
                self._arrival_facing_right = False
            else:
                tx = el.x - self.width() * 0.76
                self._arrival_facing_right = True
            ty = el.center_y - self.height() * 0.60
            tx, ty = self._clamp_pet_pos(tx, ty)
            self.walk_target_x, self.walk_target_y = tx, ty
            self.pending_arrival_mode = "inspect_ui"
            self.state = "WALK"
            self.state_timer = 11.0
            self.sprites.facing_right = tx >= self.pos_x
            return
        if snap.active_window is not None:
            app_name = snap.app_short_name()
            self.say(f"本鲸正在围观你开着的「{app_name}」窗口！快老实交代你是不是在偷偷摸鱼！😈", emotion="smug", duration_ms=4800)
            self._perch_on_open_window(snap.active_window)
        else:
            self._start_random_wander()

    def _begin_pull_icon_phase(self) -> None:
        icon = self.target_icon
        if icon is None:
            self.state = "IDLE"
            return

        # Re-read the icon's EXACT live coordinates right before pulling!
        live = self.scanner.get_live_icon_screen_pos(icon.index)
        if live is not None:
            orig_x, orig_y, cli_x, cli_y = live
            icon.x = int(orig_x)
            icon.y = int(orig_y)
            icon.client_x = cli_x
            icon.client_y = cli_y
        else:
            orig_x, orig_y = float(icon.x), float(icon.y)

        avail = self._screen_geom()
        self._drag_icon_obj = icon
        self._drag_icon_t = 0.0
        self.sprites.facing_right = self._arrival_facing_right
        self.state = "PULL_ICON"
        self.state_timer = 10.0
        self._drag_icon_orig_screen = (orig_x, orig_y)
        self._drag_icon_live_pos = (orig_x + icon.width * 0.5, orig_y + icon.height * 0.45)

        # Honest check: if Windows Auto-Arrange locks real icon positions, show funny strain & explain!
        if not self.config.allow_real_icon_drag or self.scanner.is_auto_arrange_enabled():
            self._drag_icon_phase = "strain_fail"
            self.scanner.set_icon_selected(icon.index, True)
            self.particles.emit_splash(self.width() * 0.5, self.height() * 0.5, 6)
            return

        self._drag_icon_phase = "pull"
        self.scanner.set_icon_selected(icon.index, True)

        pull_dx = -210.0 if self.sprites.facing_right else 210.0
        pull_dy = random.uniform(-55.0, 55.0)
        end_px, end_py = self._clamp_pet_pos(self.pos_x + pull_dx, self.pos_y + pull_dy)
        actual_dx = end_px - self.pos_x
        actual_dy = end_py - self.pos_y

        self._drag_icon_start_pet = (self.pos_x, self.pos_y)
        self._drag_icon_end_pet = (end_px, end_py)
        self._drag_icon_target_screen = (
            max(float(avail.left() + 8), min(float(avail.right() - icon.width - 8), orig_x + actual_dx)),
            max(float(avail.top() + 8), min(float(avail.bottom() - icon.height - 8), orig_y + actual_dy)),
        )

        self.mind.icons_pranked += 1
        self.mind.mood += 3.5
        self.mind.save()
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.55, 6)
        self._trigger_icon_llm_remark("drag", [icon.name])

    # 3) 🦘 跳房子：桌面模式在真实桌面图标上连跳（真图标弹跳！）；应用模式在真实标签页/工具栏按钮上连跳！
    def start_hop_icons(self) -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        snap = self._get_fresh_scene()
        if snap.mode == "APP" and snap.active_window is not None:
            self._start_hop_app_ui(snap)
            return

        icons = self._visible_desktop_icons(snap)
        if len(icons) < 2:
            if snap.active_window is not None:
                self._start_hop_app_ui(snap)
                return
            self.state = "JUMP"
            self.state_timer = 3.0
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.5, 10)
            self.say("露在外面的桌面图标太少啦不够我跳房子！那本鲸先原地蹦迪给你看~ 略略略！", emotion="excited")
            return
        chain = self.scanner.find_hopping_chain(icons, self.pos_x + self.width() * 0.5, count=min(5, len(icons)))
        self._hop_targets = list(chain)
        self._hop_is_ui = False
        self._hop_index = 0
        first = chain[0]
        tx, ty = self._rect_top_perch(first.center_x, first.y)
        self.walk_target_x, self.walk_target_y = tx, ty
        self.pending_arrival_mode = "hop"
        self.target_icon = first
        self.state = "WALK"
        self.state_timer = 12.0
        self.sprites.facing_right = tx >= self.pos_x

    def _start_hop_app_ui(self, snap: SceneSnapshot) -> None:
        row = self.scene.find_ui_hop_row(snap.ui_elements, count=4)
        if len(row) >= 2:
            self._hop_targets = list(row)
            self._hop_is_ui = True
            self._hop_index = 0
            first = row[0]
            tx, ty = self._rect_top_perch(first.center_x, first.y)
            self.walk_target_x, self.walk_target_y = tx, ty
            self.pending_arrival_mode = "hop"
            self.target_ui_elem = first
            self.state = "WALK"
            self.state_timer = 11.0
            self.sprites.facing_right = tx >= self.pos_x
            return
        # Fallback: hop playfully across top of active app window titlebar!
        if snap.active_window is not None:
            w = snap.active_window
            self.perched_window = w
            pts = [
                UIElement(f"{snap.app_short_name()}左角", 0, "窗口", w.left + 90, max(w.top, 40), 40, 24),
                UIElement(f"{snap.app_short_name()}中央", 0, "窗口", w.left + w.width // 2, max(w.top, 40), 40, 24),
                UIElement(f"{snap.app_short_name()}右角", 0, "窗口", w.right - 130, max(w.top, 40), 40, 24),
            ]
            self._hop_targets = pts
            self._hop_is_ui = True
            self._hop_index = 0
            tx, ty = self._rect_top_perch(pts[0].center_x, pts[0].y)
            self.walk_target_x, self.walk_target_y = tx, ty
            self.pending_arrival_mode = "hop"
            self.state = "WALK"
            self.state_timer = 10.0
            self.sprites.facing_right = tx >= self.pos_x
        else:
            self._start_random_wander()

    def _begin_hop_chain(self) -> None:
        if len(self._hop_targets) < 2:
            self.state = "JUMP"
            self.state_timer = 2.0
            return
        self.mind.icons_pranked += 1
        self.mind.mood += 4.0
        self.mind.save()
        self._hop_index = 0
        # Bounce the first real desktop icon we're standing on!
        if not self._hop_is_ui and isinstance(self._hop_targets[0], DesktopIcon):
            self.scanner.bounce_real_icon_async(self._hop_targets[0], 0, 7)
        self._launch_next_hop()
        names = [t.name for t in self._hop_targets]
        self._trigger_icon_llm_remark("hop_ui" if self._hop_is_ui else "hop", names)

    def _launch_next_hop(self) -> None:
        if self._hop_index + 1 >= len(self._hop_targets):
            self.state = "SMUG"
            self.state_timer = 4.5
            self.sprites.trigger_squash(1.22, 0.78)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.5, 10)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.75, 6)
            return
        nxt = self._hop_targets[self._hop_index + 1]
        self._hop_from = (self.pos_x, self.pos_y)
        self._hop_to = self._rect_top_perch(nxt.center_x, nxt.y)
        dist = math.hypot(self._hop_to[0] - self._hop_from[0], self._hop_to[1] - self._hop_from[1])
        self._hop_dur = max(0.42, min(0.82, 0.34 + dist / 620.0))
        self._hop_t = 0.0
        self._hop_subphase = "air"
        self.sprites.facing_right = self._hop_to[0] >= self._hop_from[0]
        self.state = "HOP_ICONS"
        self.state_timer = 12.0
        self.sprites.trigger_squash(0.84, 1.22)
        self.particles.emit_ripple(self.width() * 0.5, self.height() * 0.90)

    # 4) 🧗 攀岩：桌面模式爬真实可见图标列（真图标微微晃动！）；应用模式爬当前应用侧边栏或窗口侧边！
    def start_climb_icon_or_window(self) -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        snap = self._get_fresh_scene()
        avail = self._screen_geom()

        if snap.mode != "APP":
            icons = self._visible_desktop_icons(snap)
            col = self.scanner.find_climbable_column(icons)
            if len(col) >= 2:
                bottom_ic = col[0]
                climb_on_left = bottom_ic.center_x > avail.left() + self.width() * 0.72
                self._arrival_facing_right = climb_on_left
                wps: list[tuple[float, float]] = []
                for ic in col:
                    wx = (ic.x - self.width() * 0.62) if climb_on_left else (ic.right - self.width() * 0.38)
                    wy = ic.center_y - self.height() * 0.55
                    wps.append(self._clamp_pet_pos(wx, wy))
                wps.append(self._rect_top_perch(col[-1].center_x, col[-1].y))
                self._climb_waypoints = wps
                self._climb_icons = list(col)
                self._climb_names = [ic.name for ic in col]
                self._climb_is_ui = False
                self.target_icon = col[-1]
                self.walk_target_x, self.walk_target_y = wps[0]
                self.pending_arrival_mode = "climb"
                self.state = "WALK"
                self.state_timer = 12.0
                self.sprites.facing_right = wps[0][0] >= self.pos_x
                return

        self._start_climb_app_ui(snap)

    def _start_climb_app_ui(self, snap: SceneSnapshot) -> None:
        avail = self._screen_geom()
        # First try climbing a real vertical sidebar of controls inside the active app (e.g. VS Code / WeChat / Explorer)
        ui_col = self.scene.find_ui_climb_column(snap.ui_elements)
        if len(ui_col) >= 3:
            bottom_el = ui_col[0]
            climb_on_left = bottom_el.center_x > avail.left() + self.width() * 0.72
            self._arrival_facing_right = climb_on_left
            wps: list[tuple[float, float]] = []
            for el in ui_col:
                wx = (el.x - self.width() * 0.58) if climb_on_left else (el.right - self.width() * 0.42)
                wy = el.center_y - self.height() * 0.55
                wps.append(self._clamp_pet_pos(wx, wy))
            wps.append(self._rect_top_perch(ui_col[-1].center_x, ui_col[-1].y))
            self._climb_waypoints = wps
            self._climb_icons = []
            self._climb_names = [snap.app_short_name(), *(el.name for el in ui_col[:3])]
            self._climb_is_ui = True
            self.walk_target_x, self.walk_target_y = wps[0]
            self.pending_arrival_mode = "climb"
            self.state = "WALK"
            self.state_timer = 12.0
            self.sprites.facing_right = wps[0][0] >= self.pos_x
            return

        # Otherwise rock-climb up the vertical edge of the active open window (or screen edge if maximized!)
        w = snap.active_window
        if w is not None:
            self.perched_window = w
            if w.is_maximized or w.width > avail.width() - 90:
                # Maximized app: climb up the left or right inner edge of the app window!
                use_right = self.pos_x + self.width() * 0.5 > avail.center().x()
                self._arrival_facing_right = use_right
                edge_x = float(avail.right() - self.width() + 10) if use_right else float(avail.left() - 10)
                start_y = self._floor_y()
                top_y = float(avail.top() + 10)
                summit_x = float(avail.right() - self.width() - 90) if use_right else float(avail.left() + 90)
            else:
                use_left_edge = w.left > avail.left() + self.width() * 0.65
                self._arrival_facing_right = use_left_edge
                edge_x = (w.left - self.width() * 0.62) if use_left_edge else (w.right - self.width() * 0.38)
                start_y = min(self._floor_y(), float(w.bottom - self.height() * 0.65))
                top_y = max(float(avail.top()), float(w.top - self.height() + 18))
                summit_x = float(w.left + min(w.width * 0.35, 160)) if use_left_edge else float(w.right - min(w.width * 0.35, 160) - self.width())

            mid_y = (start_y + top_y) * 0.5
            self._climb_waypoints = [
                self._clamp_pet_pos(edge_x, start_y),
                self._clamp_pet_pos(edge_x, mid_y),
                self._clamp_pet_pos(edge_x, top_y),
                self._clamp_pet_pos(summit_x, top_y),
            ]
            self._climb_icons = []
            self._climb_names = [snap.app_short_name()]
            self._climb_is_ui = True
            self.walk_target_x, self.walk_target_y = self._climb_waypoints[0]
            self.pending_arrival_mode = "climb"
            self.state = "WALK"
            self.state_timer = 12.0
            self.sprites.facing_right = self._climb_waypoints[0][0] >= self.pos_x
            return

        self.start_poke_icon()

    def _begin_climb_phase(self) -> None:
        if len(self._climb_waypoints) < 2:
            self.state = "IDLE"
            return
        self._climb_wp_idx = 1
        self.sprites.facing_right = self._arrival_facing_right
        self.state = "CLIMB"
        self.state_timer = 16.0
        self.mind.icons_pranked += 1
        self.mind.save()
        self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.75, 4)
        self.say(
            f"嘿咻嘿咻！把「{self._climb_names[0]}」当攀岩墙，看本深海岩壁之王一口气登顶！🧗",
            emotion="excited",
            duration_ms=3400,
        )

    # 5) 凑近戳图标 / 围观控件
    def start_poke_icon(self, preferred_name: str = "") -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        snap = self._get_fresh_scene()
        if snap.mode == "APP" and snap.active_window is not None:
            self._start_inspect_app_ui(snap)
            return
        icons = self._visible_desktop_icons(snap)
        icon = self._pick_icon(icons, preferred_name)
        if icon is None:
            if snap.active_window is not None:
                self._start_inspect_app_ui(snap)
            else:
                self._start_random_wander()
            return
        self.target_icon = icon
        avail = self._screen_geom()
        go_right = icon.center_x < avail.left() + self.width() * 0.75
        if go_right:
            tx = icon.right - self.width() * 0.25
            self._arrival_facing_right = False
        else:
            tx = icon.x - self.width() * 0.75
            self._arrival_facing_right = True
        ty = icon.center_y - self.height() * 0.62
        tx, ty = self._clamp_pet_pos(tx, ty)
        self.walk_target_x, self.walk_target_y = tx, ty
        self.pending_arrival_mode = "poke"
        self.state = "WALK"
        self.state_timer = 12.0
        self.sprites.facing_right = tx >= self.pos_x

    def _perch_on_open_window(self, win: Optional[AppWindow] = None) -> None:
        avail = self._screen_geom()
        if win is None:
            wins = self.scanner.scan_visible_windows(max_windows=8) if self.config.window_perch_enabled else []
            perchable = [
                w for w in wins
                if w.top > avail.top() + int(self.height() * 0.45) and w.width >= self.width()
            ]
            win = random.choice(perchable) if perchable else None
        if win is not None:
            self.perched_window = win
            tx, ty = self._clamp_pet_pos(
                float(win.left + win.width * 0.5 - self.width() * 0.5),
                max(float(avail.top()), float(win.top - self.height() + 18)),
            )
            self.walk_target_x, self.walk_target_y = tx, ty
            self.pending_arrival_mode = "perch"
            self.state = "WALK"
            self.state_timer = 12.0
            self.sprites.facing_right = tx >= self.pos_x
            self.say(f"嘿咻~ 坐到「{win.title[:16]}」窗口顶上居高临下监督你摸鱼！😈", emotion="smug", duration_ms=4400)
        else:
            self._start_random_wander()

    def _on_walk_arrived(self) -> None:
        mode = self.pending_arrival_mode
        self.pending_arrival_mode = ""
        self.walk_target_x = self.walk_target_y = None

        if mode == "lean" and self.target_icon is not None:
            self.state = "LEAN_ICON"
            self.state_timer = random.uniform(9.0, 15.0)
            self.sprites.facing_right = self._arrival_facing_right
            self.sprites.lean_dir = getattr(self, "_pending_lean_dir", -1)
            self.sprites.trigger_squash(1.12, 0.88)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.45, 4)
            # Physically nudge the real desktop icon sideways as she flops against it!
            self.scanner.bounce_real_icon_async(self.target_icon, dx_px=5 * self.sprites.lean_dir, dy_px=0)
            self._trigger_icon_llm_remark("lean", [self.target_icon.name])
        elif mode == "lean_ui" and self.target_ui_elem is not None:
            self.state = "LEAN_ICON"
            self.state_timer = random.uniform(8.0, 14.0)
            self.sprites.facing_right = self._arrival_facing_right
            self.sprites.lean_dir = getattr(self, "_pending_lean_dir", -1)
            self.sprites.trigger_squash(1.12, 0.88)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.45, 4)
            self._trigger_icon_llm_remark("lean_ui", [self.target_ui_elem.name])
        elif mode == "drag" and self.target_icon is not None:
            self._begin_pull_icon_phase()
        elif mode == "hop":
            self._begin_hop_chain()
        elif mode == "climb":
            self._begin_climb_phase()
        elif mode == "poke" and self.target_icon is not None:
            self.state = "POKE"
            self.state_timer = 5.0
            self.sprites.facing_right = self._arrival_facing_right
            self.sprites.trigger_squash(1.1, 0.91)
            hand_x = self.width() * (0.82 if self.sprites.facing_right else 0.18)
            hand_y = self.height() * 0.58
            self.particles.emit_ripple(hand_x, hand_y)
            self.particles.emit_stars(hand_x, hand_y, 7)
            self.scanner.bounce_real_icon_async(self.target_icon, dx_px=4 if self.sprites.facing_right else -4, dy_px=0)
            self._trigger_icon_llm_remark("poke", [self.target_icon.name])
        elif mode == "inspect_ui" and self.target_ui_elem is not None:
            self.state = "POKE"
            self.state_timer = 5.4
            self.sprites.facing_right = self._arrival_facing_right
            self.sprites.trigger_squash(1.1, 0.91)
            hand_x = self.width() * (0.82 if self.sprites.facing_right else 0.18)
            hand_y = self.height() * 0.58
            self.particles.emit_ripple(hand_x, hand_y)
            self.particles.emit_stars(hand_x, hand_y, 7)
            self._trigger_icon_llm_remark("inspect_ui", [self.target_ui_elem.name])
        elif mode == "dock_sit":
            self.state = "SIT"
            self.state_timer = 28.0
            self.sprites.facing_right = self._arrival_facing_right
            self.sprites.trigger_squash(1.14, 0.86)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.5, 4)
        elif mode == "perch":
            self.state = "SIT"
            self.state_timer = random.uniform(10.0, 17.0)
            self.sprites.trigger_squash(1.16, 0.84)
        else:
            self.state = random.choice(["IDLE", "SMUG", "SIT"])
            self.state_timer = random.uniform(4.5, 9.0)

    def _trigger_icon_llm_remark(self, kind: str, names: list[str]) -> None:
        now = time.time()
        if now < self.icon_cooldown_until:
            return
        self.icon_cooldown_until = now + 7.0
        self.brain.react_to_icon_activity_async(kind, names, lambda res: self._icon_react_sig.emit(res))

    def _on_icon_reaction(self, res: dict[str, Any]) -> None:
        self.chat_panel.refresh_all()
        speak = res.get("speak", "")
        emotion = res.get("emotion", "smug")
        if speak:
            self.say(speak, emotion=emotion, speak_voice=False, duration_ms=7000)

    # ---------------- Autonomous Mind Loop ----------------
    def _trigger_autonomous_thought(self, force: bool = False) -> None:
        if not force:
            if (
                not self.config.autonomy_enabled
                or self.config.chattiness <= 0
                or self.config.behavior_mode == "FOCUS_QUIET"
                or self._dragging
                or self._is_ui_pinned()
                or self.state in ("DRAG", "FALL", "THINK", "TALK", "PULL_ICON", "HOP_ICONS", "CLIMB")
            ):
                return
        snap = self._get_fresh_scene()
        if snap.mode == "APP":
            sample_names = [e.name for e in snap.ui_elements[:10]]
            active_desc = snap.describe_for_llm()
        else:
            icons = self._visible_desktop_icons(snap)
            sample_names = [ic.name for ic in random.sample(icons, min(len(icons), 10))] if icons else []
            active_desc = snap.describe_for_llm() or "桌面"
        obs = {
            "active_app": active_desc,
            "idle_sec": get_user_idle_seconds(),
            "sample_icons": sample_names,
            "trigger": "主人刚点开想看你发癫/斗嘴，快整点可爱又贱兮兮的活！" if force else "按时主动挑事斗嘴或与当前可见界面/桌面互动",
        }
        self.brain.autonomous_think_async(obs, lambda res: self._thought_done_sig.emit(res))

    def _on_autonomous_thought(self, res: dict[str, Any]) -> None:
        if self._dragging:
            return
        self.chat_panel.refresh_all()
        thought = res.get("thought", "")
        speak = res.get("speak", "")
        action = res.get("action", "smug_tease")
        emotion = res.get("emotion", "smug")
        target_icon = res.get("target_icon", "")

        if speak:
            self.say(speak, emotion=emotion, is_thought=False, speak_voice=False, duration_ms=7600)
        elif thought:
            self.say(thought, emotion="think", is_thought=True, speak_voice=False, duration_ms=5400)

        # If docked in bottom-left / bottom-right / quiet mode, keep her politely seated instead of wandering off!
        if self.config.behavior_mode in ("DOCK_BL", "DOCK_BR", "FOCUS_QUIET"):
            if action == "sleep":
                self.state = "SLEEP"
                self.state_timer = random.uniform(16.0, 26.0)
            elif action == "smug_tease":
                self.state = "SMUG"
                self.state_timer = 4.2
            return

        if action == "lean_icon" and self.config.icon_interaction_enabled:
            self.start_lean_icon(target_icon)
        elif action == "drag_icon" and self.config.icon_interaction_enabled:
            self.start_drag_icon(target_icon)
        elif action == "hop_icons" and self.config.icon_interaction_enabled:
            self.start_hop_icons()
        elif action == "climb_icon" and self.config.icon_interaction_enabled:
            self.start_climb_icon_or_window()
        elif action == "poke_icon" and self.config.icon_interaction_enabled:
            self.start_poke_icon(target_icon)
        elif action == "smug_tease":
            self._cancel_icon_activities(restore_if_dragging=True)
            self.state = "SMUG"
            self.state_timer = 5.2
            self.sprites.trigger_bounce(-2.4)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.36, 7)
        elif action == "walk_random":
            self._start_random_wander()
        elif action == "sit":
            self._cancel_icon_activities(restore_if_dragging=True)
            self.state = "SIT"
            self.state_timer = random.uniform(9.0, 15.0)
        elif action == "sleep":
            self._cancel_icon_activities(restore_if_dragging=True)
            self.state = "SLEEP"
            self.state_timer = random.uniform(14.0, 22.0)
        elif action == "jump_cheer":
            self.state = "JUMP"
            self.state_timer = 2.6
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.45, 9)
        elif action == "pout":
            self.state = "POUT"
            self.state_timer = 4.6
        elif action == "chase_mouse":
            self._start_chase_mouse_brief()

    def _start_random_wander(self) -> None:
        self._cancel_icon_activities(restore_if_dragging=True)
        avail = self._screen_geom()
        tx = random.uniform(avail.left() + 24, max(avail.left() + 40, avail.right() - self.width() - 24))
        ty = self._floor_y()
        self.walk_target_x, self.walk_target_y = tx, ty
        self.state = "WALK"
        self.state_timer = 11.0
        self.sprites.facing_right = tx >= self.pos_x

    def _start_chase_mouse_brief(self) -> None:
        cursor = QtGui.QCursor.pos()
        tx, ty = self._clamp_pet_pos(float(cursor.x() - self.width() * 0.5), self._floor_y())
        self.walk_target_x, self.walk_target_y = tx, ty
        self.pending_arrival_mode = ""
        self.state = "WALK"
        self.state_timer = 6.0
        self.sprites.facing_right = tx >= self.pos_x

    # ---------------- Mouse Hit-Zones & Interactions ----------------
    def _hit_zone(self, pt: QtCore.QPointF) -> str:
        nx = pt.x() / max(1, self.width())
        ny = pt.y() / max(1, self.height())
        if ny < 0.44 and 0.22 <= nx <= 0.78:
            return "HEAD"
        if 0.26 <= ny <= 0.48 and (nx < 0.22 or nx > 0.78):
            return "EAR"
        if ny >= 0.58 and (nx >= 0.62 or nx <= 0.34):
            return "TAIL"
        return "BODY"

    def _trigger_head_pat(self) -> None:
        now = time.time()
        if now - self._last_pat_time < 1.2:
            return
        self._last_pat_time = now
        self.mind.pats_count += 1
        self.mind.mood += 4.5
        self.mind.affinity += 2.0
        self.mind.save()
        self.chat_panel.refresh_all()

        self._cancel_icon_activities(restore_if_dragging=True)
        self.state = "PAT"
        self.state_timer = 3.2
        self.sfx.play_event("pat", priority=True)
        self.sprites.trigger_squash(1.13, 0.87)
        self.particles.emit_hearts(self.width() * 0.5, self.height() * 0.28, 7)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.3, 5)
        self.say(
            random.choice([
                "唔哇~ 杂鱼主人竟然使出摸头杀收买本鲸！……好、好吧手感还行，多摸两下今天就不偷拖你的图标啦！💕",
                "呜喵~ 别把人家蕾丝发箍揉歪啦！再摸下去本深海大明星就要发出咕噜咕噜的引擎声咯！",
                "哼哼，想靠摸头让鲸鲸变乖？想得美！……不过呆毛确实翘得很开心，准你续费三秒~ ✦",
            ]),
            emotion="shy",
            duration_ms=4800,
        )

    def _trigger_tail_poke(self) -> None:
        now = time.time()
        if now - self._last_tail_poke_time < 1.3:
            return
        self._last_tail_poke_time = now
        self.mind.pokes_count += 1
        self.mind.mood -= 1.5
        self.mind.affinity += 0.8
        self.mind.save()
        self.chat_panel.refresh_all()

        self._cancel_icon_activities(restore_if_dragging=True)
        self.state = "POUT"
        self.state_timer = 3.8
        self.sfx.play_event("pout", fallback_sfx="splash", priority=True)
        self.sprites.trigger_squash(0.87, 1.15)
        self.particles.emit_splash(self.width() * 0.72, self.height() * 0.74, 11)
        self.say(
            random.choice([
                "呀！！手往哪儿戳呢变态杂鱼主人！！大鲸尾是超级敏感带，再戳一下我现在就去把你常用图标拖走藏起来！💢",
                "嘶——！竟然敢偷袭本深海大明星的黄金尾鳍！家人们评评理啊，罚你立刻上供两包小鱼干赔罪！",
                "喂！不准把我的尾巴当解压捏捏乐！信不信本鲸一甩尾给你鼠标干到屏幕外面去！💢",
            ]),
            emotion="pout",
            duration_ms=4800,
        )

    def _trigger_ear_tickle(self) -> None:
        self.sprites.trigger_squash(1.1, 0.92)
        self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.35, 8)
        self.state = "SMUG"
        self.state_timer = 2.8
        self.say(
            random.choice([
                "噗噜噗噜~ 拿鼠标尖挠我鲸鱼鳍耳朵干嘛，好痒呀哈哈！小心我吐一屏幕泡泡糊你脸上！",
                "诶嘿？挠鳍耳可是要收费的！一下一包小鱼干，杂鱼主人你已经欠本鲸一屁股债咯略略略！😈",
            ]),
            emotion="smug",
            duration_ms=4000,
        )

    # ---------------- Drag-and-Drop Anything to Feed 大肥鱼! ----------------
    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        mime = event.mimeData()
        if mime is not None and (mime.hasUrls() or mime.hasText()):
            event.acceptProposedAction()
            self._drop_hovering = True
            self.sprites.trigger_squash(1.08, 0.93)
            self.update()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QtGui.QDragLeaveEvent) -> None:
        self._drop_hovering = False
        self.update()
        event.accept()

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        self._drop_hovering = False
        self.update()
        mime = event.mimeData()
        if mime is None:
            event.ignore()
            return
        snack: Optional[DroppedSnack] = None
        if mime.hasUrls():
            for u in mime.urls():
                if u.isLocalFile():
                    snack = parse_dropped_file(Path(u.toLocalFile()))
                    break
        if snack is None and mime.hasText():
            snack = parse_dropped_text(mime.text())
        if snack is None:
            event.ignore()
            return
        event.acceptProposedAction()
        self._consume_dropped_snack(snack)

    def _consume_dropped_snack(self, snack: DroppedSnack) -> None:
        if snack.kind == "unsupported":
            self.sfx.play_sfx_only("click")
            self.say(snack.note or "这个文件本鲸啃不动啦~", emotion="pout", duration_ms=5200)
            return

        self._cancel_icon_activities(restore_if_dragging=True)
        self._last_user_chat_text = ""
        self.mind.snacks_fed += 1
        self.mind.mood += 6.0
        self.mind.affinity += 2.0
        self.mind.hunger = min(100.0, float(getattr(self.mind, "hunger", 85.0)) + 28.0)
        self.mind.save()
        self.daily_stats.ensure_today()
        self.daily_stats.chats_count += 1
        self.sfx.play_event("rice", priority=True)
        self.sprites.trigger_squash(1.16, 0.85)
        self.particles.emit_rice_bowl(self.width() * 0.5, self.height() * 0.45)
        self.particles.emit_stars(self.width() * 0.5, self.height() * 0.35, 9)

        self.state = "EAT_RICE"
        self.state_timer = 24.0
        self.emotion = "eat_rice"
        self.chat_panel.set_thinking(True)
        self.chat_panel.refresh_all()
        self.bubble.show_message(
            f"🍚 嚼嚼嚼…正在光速消化你投喂的「{snack.title[:22]}」…",
            emotion="eat_rice",
            is_thought=True,
            duration_ms=16000,
        )
        anchor = self.geometry().adjusted(0, -64, 0, 0) if self.pomodoro.isVisible() else self.geometry()
        self.bubble.follow_anchor(anchor, self._screen_geom())
        self.brain.eat_dropped_snack_async(
            snack,
            on_done=lambda res: self._chat_done_sig.emit(res),
            on_partial=lambda txt: self._chat_partial_sig.emit(txt),
        )

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            self._dragging = True
            self._moved_while_pressed = False
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()
            self._last_drag_x = float(self._press_global.x())
            self._drag_vx = 0.0
            self._cancel_icon_activities(restore_if_dragging=True)
            event.accept()
        elif event.button() == QtCore.Qt.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._dragging and (event.buttons() & QtCore.Qt.LeftButton):
            gp = event.globalPosition().toPoint()
            if (gp - self._press_global).manhattanLength() > 6:
                if not self._moved_while_pressed:
                    self._moved_while_pressed = True
                    self.state = "DRAG"
                    self.say(
                        random.choice([
                            "哇啊！！放我下来杂鱼主人！拎小鲸鱼后颈皮是违法的呜哇裙摆要飞起来了！",
                            "救命啊家人们主人绑架深海大明星啦！快松手不然我待会儿就把你图标全拆了！",
                            "呜哇别晃别晃！本鲸晕鼠标了——呕不对，高贵的鲸鱼才不晕，快放开本大爷！",
                        ]),
                        emotion="pout",
                        duration_ms=3400,
                    )
                dx = gp.x() - self._last_drag_x
                self._drag_vx = self._drag_vx * 0.65 + dx * 22.0
                self._last_drag_x = float(gp.x())
                new_pt = gp - self._drag_offset
                self.pos_x = float(new_pt.x())
                self.pos_y = float(new_pt.y())
                self.move(int(self.pos_x), int(self.pos_y))
                if self.bubble.isVisible():
                    self.bubble.follow_anchor(self.geometry(), self._screen_geom())
            event.accept()
            return

        pt = event.position()
        zone = self._hit_zone(pt)
        if zone == "HEAD":
            if self._last_hover_pos is not None:
                step = math.hypot(pt.x() - self._last_hover_pos.x(), pt.y() - self._last_hover_pos.y())
                if 1.5 < step < 45.0:
                    self._head_stroke_dist += step
                    if self._head_stroke_dist >= 145.0:
                        self._head_stroke_dist = 0.0
                        self._trigger_head_pat()
            self._last_hover_pos = pt
        else:
            self._head_stroke_dist = max(0.0, self._head_stroke_dist - 8.0)
            self._last_hover_pos = pt

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton and self._dragging:
            self._dragging = False
            if self._moved_while_pressed:
                # Dropped right near a REAL UNOCCLUDED visible desktop icon? Lean/nudge or drag it natively!
                cx = int(self.pos_x + self.width() * 0.5)
                cy = int(self.pos_y + self.height() * 0.6)
                near_icon = self.scanner.find_visible_icon_near(cx, cy, radius=95) if self.config.icon_interaction_enabled else None
                if near_icon is not None:
                    self.target_icon = near_icon
                    if random.random() < 0.55:
                        self.state = "LEAN_ICON"
                        self.state_timer = 11.0
                        self.sprites.facing_right = cx >= near_icon.center_x
                        self.sprites.lean_dir = -1 if cx >= near_icon.center_x else 1
                        self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.5, 5)
                        self.scanner.bounce_real_icon_async(near_icon, dx_px=5 * self.sprites.lean_dir, dy_px=0)
                        self._trigger_icon_llm_remark("lean", [near_icon.name])
                    else:
                        self._arrival_facing_right = cx < near_icon.center_x
                        self._begin_pull_icon_phase()
                else:
                    self.vel_x = max(-380.0, min(380.0, self._drag_vx * 0.45))
                    self.vel_y = 0.0
                    self.state = "FALL"
            else:
                zone = self._hit_zone(event.position())
                if zone == "TAIL":
                    self._trigger_tail_poke()
                else:
                    # Single-click on 鲸鲸 blooms her Deep-Sea Star-Ring Radial Action Wheel!
                    self.open_radial_menu()
            event.accept()

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            self._dragging = False
            self.radial_menu.hide()
            self.toggle_chat_panel()
            event.accept()

    def _show_context_menu(self, global_pos: QtCore.QPoint) -> None:
        self.radial_menu.hide()
        menu = QtWidgets.QMenu(self)
        menu.setStyleSheet(MENU_STYLESHEET)
        menu.addAction("✨ 打开星环快捷菜单（左键点击鲸鲸）", self.open_radial_menu)
        menu.addAction(f"💬 和鲸鲸斗嘴 / 发指令 ({self.config.hotkey_display()})", self.toggle_chat_panel)
        menu.addAction("🍚 喂大肥鱼吃白饭（也支持直接拖文件/图片投喂！）", self.feed_white_rice)
        menu.addAction("🎭 触发大肥鱼名梗（服务器繁忙/绝对电影/讨饭）", self.trigger_meme_skit)
        menu.addAction("😈 立刻挑事斗嘴 / 偷看脑洞", lambda: self._trigger_autonomous_thought(force=True))
        menu.addSeparator()
        self._add_audio_and_comfort_submenus(menu)
        menu.addSeparator()
        menu.addAction("👀 偷看屏幕多模态吐槽", self.peek_screen_now)
        menu.addAction("📋 剪贴板快问（翻译/排错/点评）", self.ask_clipboard_now)
        menu.addAction("🍅 开启 25 分钟海洋番茄钟", lambda: self.start_pomodoro(25))
        menu.addAction("📊 查看今日摸鱼 & 吃米日报", self.open_daily_report)
        menu.addSeparator()

        pos_sub = menu.addMenu("📍 停靠位置与话痨调节")
        pos_sub.setStyleSheet(MENU_STYLESHEET)
        pos_sub.addAction("↙ 乖乖坐到左下角", self.dock_bottom_left)
        pos_sub.addAction("↘ 乖乖坐到右下角", self.dock_bottom_right)
        pos_sub.addAction("🎮 自由活动自己去玩", self.set_free_play)
        pos_sub.addSeparator()
        for lv, txt in [
            (0, "🤫 话痨度 0：绝对安静（不主动弹气泡）"),
            (1, "✨ 话痨度 1：适中舒适（推荐）"),
            (2, "💬 话痨度 2：活泼爱聊"),
            (3, "🔥 话痨度 3：塔菲附体·超话痨"),
        ]:
            a = pos_sub.addAction(txt)
            a.setCheckable(True)
            a.setChecked(int(self.config.chattiness) == lv)
            a.triggered.connect(lambda _=False, v=lv: self.set_chattiness_level(v))

        icon_sub = menu.addMenu("🎮 桌面图标 / 应用界面整活")
        icon_sub.setStyleSheet(MENU_STYLESHEET)
        icon_sub.addAction("🛋 倚靠着桌面图标坐下", self.start_lean_icon)
        icon_sub.addAction("🏃 偷偷拖动桌面图标玩", self.start_drag_icon)
        icon_sub.addAction("🦘 在桌面图标上跳房子蹦迪", self.start_hop_icons)
        icon_sub.addAction("🧗 把图标/窗口当攀岩墙往上爬", self.start_climb_icon_or_window)
        icon_sub.addAction("👉 凑过去戳图标吐槽", self.start_poke_icon)
        icon_sub.addSeparator()
        icon_sub.addAction("🔧 一键归位玩过的桌面图标", self.restore_dragged_icons)

        menu.addAction("🫧 摸摸头", self._trigger_head_pat)
        menu.addSeparator()

        act_follow = menu.addAction("🐾 追逐鼠标玩耍模式")
        act_follow.setCheckable(True)
        act_follow.setChecked(self.config.mouse_follow_enabled)
        act_follow.triggered.connect(self._toggle_mouse_follow)

        act_sleep = menu.addAction("😴 抱尾巴打盹" if self.state != "SLEEP" else "☀ 叫醒鲸鲸")
        act_sleep.triggered.connect(self._toggle_sleep)

        menu.addSeparator()
        menu.addAction("🏠 召回主屏右下角", self.recall_home)
        menu.addAction("⚙ 模型与桌宠设置", self.open_settings_dialog)
        menu.addAction("退出鲸鲸", self.quit_app)
        menu.exec(global_pos)

    def _toggle_mouse_follow(self) -> None:
        self.config.mouse_follow_enabled = not self.config.mouse_follow_enabled
        self.config.save()
        self.say(
            "哇哈哈！鼠标别跑，看本鲸把你的光标抓起来当逗猫棒！😈" if self.config.mouse_follow_enabled else "切~ 跑这么快不追了，本鲸自己找图标玩去！",
            emotion="smug",
            duration_ms=3600,
        )

    def _toggle_sleep(self) -> None:
        if self.state == "SLEEP":
            self.state = "SMUG"
            self.state_timer = 3.2
            self.sprites.trigger_bounce(-2.8)
            self.say("呼啊……电量 100% 满血复活！杂鱼主人你刚刚没趁我睡觉偷删小鱼干吧！", emotion="smug")
        else:
            self._cancel_icon_activities(restore_if_dragging=True)
            self.state = "SLEEP"
            self.state_timer = 30.0
            self.say("闹腾累了，本鲸抱紧大尾巴打个小盹……不许趁机偷拍黑照哦 Zzz", emotion="sleepy", duration_ms=3800)

    # ---------------- 60 FPS Tick: Physics, Icon Parkour & Render ----------------
    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now

        avail = self._screen_geom()
        floor_y = self._floor_y()

        # Passive energy & ambient FX
        if self.state == "SLEEP":
            self.mind.energy = min(100.0, self.mind.energy + dt * 1.6)
            self.zzz_timer -= dt
            if self.zzz_timer <= 0:
                self.zzz_timer = 1.15
                self.particles.emit_zzz(self.width() * 0.62, self.height() * 0.28)
        elif self.state in ("WALK", "CLIMB", "HOP_ICONS", "PULL_ICON"):
            self.mind.energy = max(8.0, self.mind.energy - dt * 0.28)

        self.ambient_bubble_timer -= dt
        if self.ambient_bubble_timer <= 0:
            self.ambient_bubble_timer = random.uniform(3.8, 7.8)
            if self.state in ("IDLE", "SIT", "LEAN_ICON", "SMUG", "TALK") and self.mind.mood >= 50:
                self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.4, 1)

        # ---- State-Specific Physics & Locomotion (frozen in place while radial menu or settings is open!) ----
        if self._is_ui_pinned():
            pass
        elif self.state == "CROSS_SCREEN":
            self._tick_cross_screen(dt)
        elif self.state == "FALL":
            self._tick_fall(dt, avail, floor_y)

        elif self.state == "WALK" and self.walk_target_x is not None and self.walk_target_y is not None:
            dx = self.walk_target_x - self.pos_x
            dy = self.walk_target_y - self.pos_y
            dist = math.hypot(dx, dy)
            speed = 152.0 if self.pending_arrival_mode else 118.0
            if dist <= speed * dt + 3.5:
                self.pos_x, self.pos_y = self.walk_target_x, self.walk_target_y
                self.move(int(self.pos_x), int(self.pos_y))
                self._on_walk_arrived()
            else:
                self.sprites.facing_right = dx >= 0
                self.pos_x += (dx / dist) * speed * dt
                self.pos_y += (dy / dist) * speed * dt
                self.move(int(self.pos_x), int(self.pos_y))
                if abs(dy) > 14 and random.random() < 0.18:
                    self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.78, 1)

        elif self.state == "PULL_ICON":
            self._tick_pull_icon(dt)

        elif self.state == "HOP_ICONS":
            self._tick_hop_icons(dt)

        elif self.state == "CLIMB":
            self._tick_climb(dt)

        elif self.config.mouse_follow_enabled and self.state in ("IDLE", "SIT", "SMUG") and not self._dragging:
            cursor = QtGui.QCursor.pos()
            pet_cx = self.pos_x + self.width() * 0.5
            dx = cursor.x() - pet_cx
            if 95 < abs(dx) < 520 and abs(cursor.y() - (self.pos_y + self.height() * 0.5)) < 340:
                self.sprites.facing_right = dx > 0
                step = (1.0 if dx > 0 else -1.0) * 145.0 * dt
                self.pos_x, _ = self._clamp_pet_pos(self.pos_x + step, self.pos_y)
                self.state = "WALK"
                self.pending_arrival_mode = ""
                tx, _ = self._clamp_pet_pos(cursor.x() - self.width() * 0.5, self.pos_y)
                self.walk_target_x, self.walk_target_y = tx, self.pos_y
                self.state_timer = 1.5
                self.move(int(self.pos_x), int(self.pos_y))

        # ---- Silent Gaze Facing Follow & Edge Auto-Dodge (Heavy-Work Comfort!) ----
        if not self._dragging and not self._is_ui_pinned():
            cursor = QtGui.QCursor.pos()
            if (
                getattr(self.config, "silent_gaze_enabled", True)
                and not self.config.mouse_follow_enabled
                and self.state in ("IDLE", "SIT", "BEG_RICE")
                and (now - self._last_gaze_flip_ts) >= 0.65
            ):
                pet_cx = self.pos_x + self.width() * 0.5
                pet_cy = self.pos_y + self.height() * 0.5
                dx_g = cursor.x() - pet_cx
                if 70 < abs(dx_g) < 420 and abs(cursor.y() - pet_cy) < 260:
                    want_right = dx_g > 0
                    if want_right != self.sprites.facing_right:
                        self.sprites.facing_right = want_right
                        self._last_gaze_flip_ts = now

            if getattr(self.config, "auto_dodge_enabled", False) and not self._click_through:
                hit_rect = self.geometry().adjusted(-22, -22, 22, 22)
                leave_rect = self.geometry().adjusted(-44, -44, 44, 44)
                can_dodge = self.state in ("IDLE", "SIT", "SLEEP", "BEG_RICE", "SMUG")
                if not self._dodge_active:
                    if can_dodge and hit_rect.contains(cursor):
                        self._dodge_hover_sec += dt
                        if self._dodge_hover_sec >= 0.16:
                            self._dodge_active = True
                            self._dodge_dir = 1 if (self.pos_x + self.width() * 0.5) >= avail.center().x() else -1
                            _set_win32_click_through(int(self.winId()), True)
                    else:
                        self._dodge_hover_sec = 0.0
                else:
                    if not leave_rect.contains(cursor) or not can_dodge:
                        self._dodge_active = False
                        self._dodge_hover_sec = 0.0
                        _set_win32_click_through(int(self.winId()), False)

                target_t = 1.0 if self._dodge_active else 0.0
                if abs(self._dodge_visual_t - target_t) > 0.005:
                    self._dodge_visual_t += (target_t - self._dodge_visual_t) * min(1.0, dt * 11.0)
                    self.setWindowOpacity(1.0 - 0.72 * self._dodge_visual_t)
                elif self._dodge_visual_t != target_t:
                    self._dodge_visual_t = target_t
                    self.setWindowOpacity(0.28 if self._dodge_active else 1.0)

        if self._music_playing_scene and self.state in ("IDLE", "SIT"):
            self._music_phase += dt * 3.8

        # ---- Autonomous Play Scheduler (paused whenever radial menu or settings is open!) ----
        if not self._is_ui_pinned() and self.state not in ("DRAG", "FALL", "THINK", "PULL_ICON", "HOP_ICONS", "CLIMB", "CROSS_SCREEN"):
            self.state_timer -= dt
            if self.state_timer <= 0:
                if self.state == "WALK":
                    self._cancel_icon_activities(restore_if_dragging=True)
                    self.state = "IDLE"
                    self.state_timer = random.uniform(3.5, 7.0)
                elif self.state in (
                    "PAT", "POUT", "JUMP", "POKE", "TALK", "SMUG", "LEAN_ICON",
                    "EAT_RICE", "BEG_RICE", "CINEMA", "SERVER_BUSY",
                ):
                    self.sprites.lean_dir = 0
                    if self.pos_y < floor_y - 24 and self.perched_window is None and self.state != "LEAN_ICON":
                        self.walk_target_x, self.walk_target_y = self.pos_x, floor_y
                        self.pending_arrival_mode = ""
                        self.state = "WALK"
                        self.state_timer = 10.0
                    else:
                        self.state = "IDLE"
                        self.state_timer = random.uniform(4.5, 8.5)
                elif self.state in ("IDLE", "SIT", "SLEEP"):
                    if self.config.autonomy_enabled and not self.chat_panel.isVisible():
                        self._pick_next_autonomous_play()
                    else:
                        self.state = "IDLE"
                        self.state_timer = 5.0

        self._drag_vx *= 0.86
        anim_state = self._cross_visual_mode if self.state == "CROSS_SCREEN" else self.state
        self.sprites.update(dt, anim_state, self.is_speaking, self._drag_vx)
        self.particles.update(dt)

        if self.pomodoro.isVisible():
            self.pomodoro.follow_anchor(self.geometry(), avail)
        if self.bubble.isVisible():
            anchor = self.geometry().adjusted(0, -64, 0, 0) if self.pomodoro.isVisible() else self.geometry()
            self.bubble.follow_anchor(anchor, avail)

        # Adaptive low-CPU frame pacing: 60 FPS during motion/particles, ~22 FPS when calmly resting!
        needs_high_fps = (
            self._dragging
            or self.state in ("WALK", "FALL", "DRAG", "HOP_ICONS", "CLIMB", "PULL_ICON", "JUMP", "SERVER_BUSY", "CROSS_SCREEN")
            or bool(self.particles.particles)
            or abs(self.sprites.scale_x.velocity) > 0.05
            or abs(self.sprites.tilt_deg.velocity) > 0.4
            or (0.01 < self._dodge_visual_t < 0.99)
            or self._drop_hovering
        )
        target_ms = 16 if needs_high_fps else 45
        if self._frame_timer.interval() != target_ms:
            self._frame_timer.setInterval(target_ms)

        self.update()

    def _tick_cross_screen(self, dt: float) -> None:
        """Execute smooth multi-monitor WALK / CLIMB / FALL waypoint sequence across monitor seams."""
        if not self._screen_route:
            tgt = self._screen_route_target
            was_manual = self._screen_route_manual
            self._screen_route_target = None
            self._screen_route_manual = False
            self.state = "SMUG" if was_manual else "SIT"
            self.state_timer = 4.6 if was_manual else random.uniform(12.0, 22.0)
            self.sprites.trigger_squash(1.18, 0.82)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.42, 9)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.72, 5)
            self._rebuild_tray_menu()
            if tgt is not None and (was_manual or self.config.chattiness >= 2):
                self.say(
                    f"顺利登顶「{tgt.label()}」！跨屏巡逻大成功，这块屏幕的风景也挺不错嘛~ 😈🖥️",
                    emotion="smug",
                    duration_ms=4200,
                )
            return

        mode, tx, ty = self._screen_route[0]
        self._cross_visual_mode = mode
        dx = tx - self.pos_x
        dy = ty - self.pos_y
        dist = math.hypot(dx, dy)
        speed = 148.0 if mode == "CLIMB" else (315.0 if mode == "FALL" else 195.0)
        if abs(dx) > 6:
            self.sprites.facing_right = dx > 0

        self._cross_trail_timer -= dt
        if self._cross_trail_timer <= 0:
            self._cross_trail_timer = 0.24
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.65, 1)

        if dist <= speed * dt + 4.0:
            self.pos_x, self.pos_y = tx, ty
            self.move(int(self.pos_x), int(self.pos_y))
            self._screen_route.pop(0)
            self.sprites.trigger_squash(1.10, 0.90)
        else:
            self.pos_x += (dx / dist) * speed * dt
            self.pos_y += (dy / dist) * speed * dt
            self.move(int(self.pos_x), int(self.pos_y))

    def _tick_fall(self, dt: float, avail: QtCore.QRect, floor_y: float) -> None:
        self.vel_y += 1650.0 * dt
        self.pos_x += self.vel_x * dt
        self.vel_x *= 0.96
        next_y = self.pos_y + self.vel_y * dt

        multi_on = getattr(self.config, "multi_monitor_enabled", True) and self.monitors.count >= 2
        cur_nd = self._current_screen_node()
        if self.pos_x < avail.left() and not (multi_on and self.monitors._has_seam(cur_nd.index, "left")):
            self.pos_x = float(avail.left())
            self.vel_x = abs(self.vel_x) * 0.5
        elif self.pos_x > avail.right() - self.width() and not (multi_on and self.monitors._has_seam(cur_nd.index, "right")):
            self.pos_x = float(avail.right() - self.width())
            self.vel_x = -abs(self.vel_x) * 0.5

        landed_win: Optional[AppWindow] = None
        if self.config.window_perch_enabled and self.vel_y > 60:
            foot_x = self.pos_x + self.width() * 0.5
            cur_foot = self.pos_y + self.height() - 18
            nxt_foot = next_y + self.height() - 18
            for w in self.scanner.scan_visible_windows(max_windows=6):
                if w.left + 30 <= foot_x <= w.right - 30 and cur_foot <= w.top + 12 <= nxt_foot + 16:
                    landed_win = w
                    break

        if landed_win is not None:
            self.pos_y = float(landed_win.top - self.height() + 18)
            self.perched_window = landed_win
            self.vel_x = self.vel_y = 0.0
            self.state = "SIT"
            self.state_timer = random.uniform(8.0, 15.0)
            self.sprites.trigger_squash(1.22, 0.78)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.85, 6)
        elif next_y >= floor_y:
            self.pos_y = floor_y
            self.perched_window = None
            self.vel_x = self.vel_y = 0.0
            self.state = "IDLE"
            self.state_timer = 2.6
            self.sprites.trigger_squash(1.24, 0.76)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.88, 5)
        else:
            self.pos_y = next_y
        self.move(int(self.pos_x), int(self.pos_y))

    def _tick_pull_icon(self, dt: float) -> None:
        icon = self._drag_icon_obj
        if icon is None:
            self.state = "IDLE"
            return

        if self._drag_icon_phase == "strain_fail":
            # Honest native feedback when Windows Auto-Arrange welds icons down (NO fake icon!)
            self._drag_icon_t += dt
            shake = math.sin(self._drag_icon_t * 36.0) * 2.5
            self.move(int(self.pos_x + shake), int(self.pos_y))
            if self._drag_icon_t >= 1.15:
                self.scanner.set_icon_selected(icon.index, False)
                self._drag_icon_obj = None
                self._drag_icon_phase = ""
                self._drag_icon_live_pos = None
                self.move(int(self.pos_x), int(self.pos_y))
                self.state = "POUT"
                self.state_timer = 5.5
                self.particles.emit_splash(self.width() * 0.5, self.height() * 0.45, 9)
                self.say(
                    f"呜哇拽不动「{icon.name}」！！你桌面开了「自动排列图标」，Windows 把真图标焊死在地板上了！"
                    "右键桌面空白处 → 查看 → 取消勾选「自动排列图标」，看本鲸立刻把真图标拖满屏遛弯！💢",
                    emotion="pout",
                    duration_ms=7800,
                )
            return

        if self._drag_icon_phase == "pull":
            self._drag_icon_t += dt / 2.25
            t = min(1.0, self._drag_icon_t)
            ease = 1.0 - (1.0 - t) ** 2
            self.pos_x = self._drag_icon_start_pet[0] + (self._drag_icon_end_pet[0] - self._drag_icon_start_pet[0]) * ease
            self.pos_y = self._drag_icon_start_pet[1] + (self._drag_icon_end_pet[1] - self._drag_icon_start_pet[1]) * ease
            self.move(int(self.pos_x), int(self.pos_y))

            ix = self._drag_icon_orig_screen[0] + (self._drag_icon_target_screen[0] - self._drag_icon_orig_screen[0]) * ease
            iy = self._drag_icon_orig_screen[1] + (self._drag_icon_target_screen[1] - self._drag_icon_orig_screen[1]) * ease

            actual = self.scanner.move_real_icon_to_screen(icon, ix, iy)
            if actual is not None:
                self._drag_icon_live_pos = (actual[0] + icon.width * 0.5, actual[1] + icon.height * 0.45)

            if random.random() < 0.22:
                self.particles.emit_stars(
                    self.width() * (0.82 if self.sprites.facing_right else 0.18),
                    self.height() * 0.60,
                    1,
                )

            if t >= 1.0:
                self._drag_icon_phase = "smug"
                self._drag_icon_t = 0.0
                self.sprites.trigger_bounce(-2.5)
                self.particles.emit_stars(self.width() * 0.5, self.height() * 0.42, 8)

        elif self._drag_icon_phase == "smug":
            self._drag_icon_t += dt
            if self._drag_icon_t >= 2.2:
                if self.config.auto_restore_dragged_icon:
                    self._drag_icon_phase = "return"
                    self._drag_icon_t = 0.0
                else:
                    self.scanner.set_icon_selected(icon.index, False)
                    self.scanner.restore_snap_to_grid()
                    self._drag_icon_live_pos = None
                    self._drag_icon_obj = None
                    self.state = "SMUG"
                    self.state_timer = 3.2

        elif self._drag_icon_phase == "return":
            self._drag_icon_t += dt / 1.45
            t = min(1.0, self._drag_icon_t)
            ease = t * t * (3.0 - 2.0 * t)
            self.pos_x = self._drag_icon_end_pet[0] + (self._drag_icon_start_pet[0] - self._drag_icon_end_pet[0]) * ease
            self.pos_y = self._drag_icon_end_pet[1] + (self._drag_icon_start_pet[1] - self._drag_icon_end_pet[1]) * ease
            self.move(int(self.pos_x), int(self.pos_y))

            ix = self._drag_icon_target_screen[0] + (self._drag_icon_orig_screen[0] - self._drag_icon_target_screen[0]) * ease
            iy = self._drag_icon_target_screen[1] + (self._drag_icon_orig_screen[1] - self._drag_icon_target_screen[1]) * ease
            actual = self.scanner.move_real_icon_to_screen(icon, ix, iy)
            if actual is not None:
                self._drag_icon_live_pos = (actual[0] + icon.width * 0.5, actual[1] + icon.height * 0.45)

            if t >= 1.0:
                self.scanner.restore_icon(icon.index)
                self._drag_icon_live_pos = None
                self._drag_icon_obj = None
                self._drag_icon_phase = ""
                self.state = "SMUG"
                self.state_timer = 3.6
                self.sprites.trigger_squash(1.12, 0.88)
                self.say("好啦好啦怕杂鱼主人找不到哭鼻子，把真图标偷偷放回原位咯~ 当作无事发生哦略略略！😈", emotion="smug", duration_ms=4200)

    def _tick_hop_icons(self, dt: float) -> None:
        if self._hop_subphase == "air":
            self._hop_t += dt / max(0.25, self._hop_dur)
            t = min(1.0, self._hop_t)
            arc_h = 85.0
            self.pos_x = self._hop_from[0] + (self._hop_to[0] - self._hop_from[0]) * t
            lin_y = self._hop_from[1] + (self._hop_to[1] - self._hop_from[1]) * t
            self.pos_y = lin_y - 4.0 * arc_h * t * (1.0 - t)
            self.move(int(self.pos_x), int(self.pos_y))

            if t >= 1.0:
                self._hop_index += 1
                self._hop_subphase = "pause"
                self._hop_t = 0.0
                self.sfx.play_sfx_only("hop")
                self.sprites.trigger_squash(1.26, 0.74)
                self.particles.emit_ripple(self.width() * 0.5, self.height() * 0.90)
                self.particles.emit_stars(self.width() * 0.5, self.height() * 0.85, 6)
                self.particles.emit_splash(self.width() * 0.5, self.height() * 0.88, 5)
                # Physically bounce the REAL desktop icon downward & spring back on landing!
                if not self._hop_is_ui and self._hop_index < len(self._hop_targets):
                    landed_obj = self._hop_targets[self._hop_index]
                    if isinstance(landed_obj, DesktopIcon):
                        self.scanner.bounce_real_icon_async(landed_obj, dx_px=0, dy_px=7)
        else:
            self._hop_t += dt
            if self._hop_t >= 0.28:
                self._launch_next_hop()

    def _tick_climb(self, dt: float) -> None:
        if self._climb_wp_idx >= len(self._climb_waypoints):
            self.state = "JUMP"
            self.state_timer = 3.0
            self.sprites.trigger_bounce(-4.0)
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.38, 12)
            self.particles.emit_bubbles(self.width() * 0.5, self.height() * 0.55, 6)
            self._trigger_icon_llm_remark("climb_ui" if self._climb_is_ui else "climb", self._climb_names)
            self._climb_waypoints.clear()
            self._climb_icons.clear()
            return

        tx, ty = self._climb_waypoints[self._climb_wp_idx]
        dx = tx - self.pos_x
        dy = ty - self.pos_y
        dist = math.hypot(dx, dy)
        speed = 92.0
        self._climb_spark_timer -= dt
        if self._climb_spark_timer <= 0:
            self._climb_spark_timer = 0.35
            self.particles.emit_bubbles(
                self.width() * (0.76 if self.sprites.facing_right else 0.24),
                self.height() * 0.45,
                1,
            )

        if dist <= speed * dt + 3.0:
            self.pos_x, self.pos_y = tx, ty
            self.move(int(self.pos_x), int(self.pos_y))
            # Gently wiggle each REAL desktop icon rung as she climbs past it!
            if not self._climb_is_ui and self._climb_wp_idx < len(self._climb_icons):
                rung_ic = self._climb_icons[self._climb_wp_idx]
                self.scanner.bounce_real_icon_async(rung_ic, dx_px=4 if self.sprites.facing_right else -4, dy_px=2)
            self._climb_wp_idx += 1
            self.sprites.trigger_squash(1.09, 0.92)
        else:
            self.pos_x += (dx / dist) * speed * dt
            self.pos_y += (dy / dist) * speed * dt
            self.move(int(self.pos_x), int(self.pos_y))

    def _pick_next_autonomous_play(self) -> None:
        """Natural anti-repeat behavior scheduler respecting behavior_mode, hunger, multi-monitor & night mood."""
        # 0) Silent adorable empty-bowl pose when hungry (hunger < 25, ZERO loud voice/popup!)
        if float(getattr(self.mind, "hunger", 85.0)) < 25.0 and self.state in ("IDLE", "SIT") and random.random() < 0.45:
            self.state = "BEG_RICE"
            self.state_timer = random.uniform(12.0, 20.0)
            return

        # 1) Corner-docked or Focus-Quiet modes: stay politely in place!
        if self.config.behavior_mode in ("DOCK_BL", "DOCK_BR", "FOCUS_QUIET"):
            late_night = 0 <= datetime.now().hour < 5
            if (self.mind.energy < 22 or (late_night and random.random() < 0.25)) and self.state != "SLEEP":
                self.state = "SLEEP"
                self.state_timer = random.uniform(18.0, 32.0)
            else:
                self.state = random.choice(["SIT", "SIT", "IDLE"])
                self.state_timer = random.uniform(16.0, 30.0)
            return

        # 2) Sleep when tired or cozy late-night (00:00 - 05:00)
        if (self.mind.energy < 20 or (0 <= datetime.now().hour < 5 and random.random() < 0.22)) and self.state != "SLEEP":
            self.state = "SLEEP"
            self.state_timer = random.uniform(16.0, 26.0)
            return

        # 3) Activity level 0 (佛系挂机): mostly peaceful sitting/blinking, very rare gentle stroll
        act_lv = int(self.config.activity_level)
        if act_lv <= 0:
            if random.random() < 0.22:
                self._start_random_wander()
            else:
                self.state = random.choice(["SIT", "IDLE", "SIT"])
                self.state_timer = random.uniform(22.0, 38.0)
            return

        # 4) Anti-repeat shuffle deck for FREE_PLAY (NEVER repeat the same action back-to-back!)
        rest_prob = 0.56 if act_lv == 1 else 0.28
        if random.random() < rest_prob:
            # Relaxed chill pause between bursts so she feels cozy and natural, not hyperactive!
            self.state = random.choice(["SIT", "IDLE", "SIT"])
            self.state_timer = random.uniform(14.0, 26.0) if act_lv == 1 else random.uniform(7.5, 13.5)
            return

        pool = ["wander", "smug"]
        if getattr(self.config, "multi_monitor_enabled", True) and self.monitors.count >= 2:
            pool.append("cross_screen")
        if self.config.icon_interaction_enabled:
            pool.extend(["lean", "hop", "climb"])
            if self.config.allow_real_icon_drag:
                pool.append("drag")

        # Filter out the last 2~3 actions so she NEVER loops the same animation!
        fresh = [a for a in pool if a not in self._recent_actions[-3:]]
        if not fresh:
            fresh = [a for a in pool if a not in self._recent_actions[-1:]] or pool
        choice = random.choice(fresh)
        self._recent_actions.append(choice)
        if len(self._recent_actions) > 6:
            self._recent_actions = self._recent_actions[-6:]

        if choice == "cross_screen":
            self.start_cross_screen_patrol(manual=False)
        elif choice == "lean":
            self.start_lean_icon()
        elif choice == "drag":
            self.start_drag_icon()
        elif choice == "hop":
            self.start_hop_icons()
        elif choice == "climb":
            self.start_climb_icon_or_window()
        elif choice == "smug":
            self.state = "SMUG"
            self.state_timer = 4.2
            self.particles.emit_stars(self.width() * 0.5, self.height() * 0.36, 5)
        else:
            self._start_random_wander()

    # ---------------- High-DPI 60 FPS Rendering ----------------
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)

        w, h = self.width(), self.height()
        # During CROSS_SCREEN use live WALK/CLIMB/FALL sprite; during smug subphase of PULL_ICON show smug face!
        if self.state == "CROSS_SCREEN":
            render_state = self._cross_visual_mode
        elif self.state == "PULL_ICON" and self._drag_icon_phase == "smug":
            render_state = "SMUG"
        else:
            render_state = self.state
        pm = self.sprites.current_pixmap(render_state, self.is_speaking, self.emotion)
        if pm.isNull():
            return

        # Soft ground shadow when grounded
        if render_state not in ("DRAG", "FALL", "CLIMB", "HOP_ICONS"):
            jump_lift = max(0.0, -self.sprites.offset_y.value)
            sh_scale = max(0.45, 1.0 - jump_lift / 42.0)
            sh_w = w * 0.46 * sh_scale
            sh_h = h * 0.065 * sh_scale
            sh_cx = w * 0.5
            sh_cy = h * 0.945
            grad = QtGui.QRadialGradient(sh_cx, sh_cy, sh_w * 0.55)
            grad.setColorAt(0.0, QtGui.QColor(12, 28, 62, int(92 * sh_scale)))
            grad.setColorAt(1.0, QtGui.QColor(12, 28, 62, 0))
            painter.setBrush(grad)
            painter.setPen(QtCore.Qt.NoPen)
            painter.drawEllipse(QtCore.QPointF(sh_cx, sh_cy), sh_w * 0.5, sh_h * 0.5)

        # Procedural Live2D-style deformation anchored at feet / collar
        bx, by = self.sprites.breathing_factors(render_state)
        sx = self.sprites.scale_x.value * bx
        sy = self.sprites.scale_y.value * by
        pivot_x = w * 0.5
        pivot_y = h * (0.18 if render_state == "DRAG" else (0.5 if render_state == "CLIMB" else 0.94))

        dodge_shift_x = self._dodge_dir * (w * 0.34) * self._dodge_visual_t
        music_tilt = (math.sin(self._music_phase) * 3.4) if (self._music_playing_scene and render_state in ("IDLE", "SIT")) else 0.0

        painter.save()
        painter.translate(pivot_x + dodge_shift_x, pivot_y + self.sprites.offset_y.value)
        painter.rotate(self.sprites.tilt_deg.value + music_tilt)
        painter.scale(sx, sy)
        painter.translate(-pivot_x, -pivot_y)

        pad = w * 0.03
        target_rect = QtCore.QRectF(pad, pad, w - pad * 2, h - pad * 2)
        painter.drawPixmap(target_rect, pm, QtCore.QRectF(pm.rect()))
        painter.restore()

        # Luminous sapphire drop-target halo when user drags a file/image/text over 鲸鲸!
        if self._drop_hovering:
            halo_rect = QtCore.QRectF(8, 8, w - 16, h - 16)
            painter.setBrush(QtGui.QColor(56, 152, 255, 36))
            painter.setPen(QtGui.QPen(QtGui.QColor(140, 224, 255, 235), 2.8, QtCore.Qt.DashLine))
            painter.drawRoundedRect(halo_rect, 28, 28)
            badge = QtCore.QRectF(w * 0.14, 14, w * 0.72, 28)
            painter.setBrush(QtGui.QColor(12, 34, 78, 228))
            painter.setPen(QtGui.QPen(QtGui.QColor(168, 228, 255, 220), 1.4))
            painter.drawRoundedRect(badge, 14, 14)
            painter.setPen(QtGui.QColor(240, 250, 255))
            painter.setFont(QtGui.QFont("Microsoft YaHei UI", 9, QtGui.QFont.Bold))
            painter.drawText(badge, QtCore.Qt.AlignCenter, "🍚 松手投喂大肥鱼！")

        # While pulling a REAL native desktop icon, draw a shimmering ocean tug-rope toward the REAL icon!
        if self.state == "PULL_ICON" and self._drag_icon_phase in ("pull", "return", "strain_fail") and self._drag_icon_live_pos is not None:
            hand_x = w * (0.68 if self.sprites.facing_right else 0.32)
            hand_y = h * 0.58
            rx = max(4.0, min(float(w - 4), self._drag_icon_live_pos[0] - self.pos_x))
            ry = max(4.0, min(float(h - 4), self._drag_icon_live_pos[1] - self.pos_y))
            painter.setPen(QtGui.QPen(QtGui.QColor(150, 226, 255, 225), 2.4, QtCore.Qt.DashLine))
            painter.drawLine(QtCore.QPointF(hand_x, hand_y), QtCore.QPointF(rx, ry))
            painter.setBrush(QtGui.QColor(255, 232, 148, 230))
            painter.setPen(QtCore.Qt.NoPen)
            painter.drawEllipse(QtCore.QPointF(rx, ry), 4.0, 4.0)

        self.particles.paint(painter)

    def quit_app(self) -> None:
        self.voice.stop_speaking()
        self.sfx.stop_all()
        self.fs_guard.stop()
        self._stats_timer.stop()
        self._sync_daily_tokens()
        self.daily_stats.save()
        self.app_watcher.stop()
        self.scanner.restore_all_icons()
        self.hotkey_filter.unregister_all()
        self.mind.save()
        self.config.save()
        self.pomodoro.close()
        self.bubble.close()
        self.radial_menu.close()
        self.chat_panel.close()
        self.tray.hide()
        QtWidgets.QApplication.quit()
