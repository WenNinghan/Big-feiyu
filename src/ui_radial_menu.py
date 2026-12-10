"""Adaptive Deep-Sea Star-Ring / Upper-Arch / Corner-Dock Action Menu for 鲸鲸.

Automatically chooses the zero-overlap layout based on 鲸鲸's exact screen position:
1. 'RING'  (center of screen): full 360° orbiting sapphire-and-gold star ring around 鲸鲸
2. 'ARCH'  (near bottom taskbar): wide 200° upper crescent arch blooming cleanly above & beside 鲸鲸
3. 'PANEL' (extreme left/right/top edge, e.g. docked in bottom-left or bottom-right corner):
   sleek glassmorphic floating action dock positioned right beside 鲸鲸 (never overlaps her or clips screen!)
"""
from __future__ import annotations

import math

from PySide6 import QtCore, QtGui, QtWidgets


WHEEL_STYLE = """
QPushButton.RadialBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(16, 36, 76, 242),
        stop:1 rgba(28, 62, 122, 238));
    color: #F0F8FF;
    border: 1.6px solid rgba(154, 218, 255, 0.85);
    border-radius: 16px;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: bold;
    padding: 4px 8px;
}
QPushButton.RadialBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #2E72EC,
        stop:1 #4EC0FF);
    color: #FFFFFF;
    border: 1.8px solid #FFF2B8;
}
QPushButton.RadialBtnPrimary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(34, 82, 168, 246),
        stop:1 rgba(54, 128, 224, 244));
    color: #FFFBE8;
    border: 1.8px solid #FFE296;
    border-radius: 16px;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: bold;
    padding: 4px 8px;
}
QPushButton.RadialBtnPrimary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #3D8BFF,
        stop:1 #66CFFF);
    color: #FFFFFF;
    border: 2px solid #FFFFFF;
}
QPushButton.MiniPill {
    background: rgba(12, 26, 56, 236);
    color: #C8E6FF;
    border: 1.2px solid rgba(145, 208, 255, 0.58);
    border-radius: 11px;
    font-family: "Microsoft YaHei UI";
    font-size: 10.5px;
    padding: 3px 7px;
}
QPushButton.MiniPill:hover {
    background: rgba(58, 134, 240, 0.68);
    color: #FFFFFF;
    border-color: #BAE8FF;
}
QPushButton.MiniPill[active="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2B6EE8, stop:1 #46B2FF);
    color: #FFFFFF;
    border: 1.4px solid #FFE49B;
    font-weight: bold;
}
QLabel#RiceBanner {
    background: rgba(11, 24, 52, 242);
    color: #FFE59A;
    border: 1.3px solid rgba(242, 208, 128, 0.78);
    border-radius: 12px;
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
    font-weight: bold;
    padding: 4px 10px;
}
"""


class RadialActionWheel(QtWidgets.QWidget):
    """Edge-safe adaptive action menu blooming cleanly around or beside 鲸鲸."""

    action_chosen = QtCore.Signal(str)

    # Ordered left-to-right for ARCH mode & clockwise for RING mode
    RADIAL_ITEMS = [
        ("🛋 靠图标坐", "lean_icon", -135, False, "走到桌面上真实可见的图标旁倚靠坐下"),
        ("🏃 真拖图标", "drag_icon", 180, False, "直接拖动桌面上真实的原生图标遛弯"),
        ("🦘 图标跳房", "hop_icons", 135, False, "踩着真实桌面图标一路 Duang~ 连跳"),
        ("🍚 喂吃白饭", "feed_rice", -90, True, "给大肥鱼炫一碗热腾腾的算力白米饭！吃多会晕碳哦"),
        ("🫧 摸摸头", "pat", -45, False, "摸头杀，触发嘴硬脸红和好感度UP"),
        ("💬 对话指令", "open_chat", 0, True, "打开对话框跟鲸鲸斗嘴或发指令"),
        ("🎭 整活名梗", "meme_skit", 45, False, "触发服务器繁忙 / Absolute Cinema / 讨白饭 / 外包跑路等名梗"),
        ("🧗 图标攀岩", "climb_icon", 90, False, "把桌面图标或窗口当攀岩墙爬到顶上炫耀"),
    ]

    # Angles in upper 200° crescent arch (left bottom -> top -> right bottom), zero overlap!
    ARCH_ORDER_ANGLES = [
        ("drag_icon", -190),
        ("lean_icon", -163),
        ("hop_icons", -136),
        ("feed_rice", -107),
        ("pat", -73),
        ("open_chat", -44),
        ("meme_skit", -17),
        ("climb_icon", 10),
    ]

    MODE_DEFS = [
        ("↙ 左下坐着", "dock_bl", "DOCK_BL", 88, "让鲸鲸乖乖跑到屏幕左下角坐着陪你，不乱跑"),
        ("↘ 右下坐着", "dock_br", "DOCK_BR", 88, "让鲸鲸乖乖跑到屏幕右下角坐着陪你，不挡屏幕"),
        ("🎮 自己去玩", "free_play", "FREE_PLAY", 88, "让鲸鲸按舒适节奏自己去玩（防鬼畜重复）"),
        ("🤫 闭嘴安静", "toggle_quiet", "QUIET", 88, "一键切换绝对安静/恢复主动说话"),
    ]

    TOOL_DEFS = [
        ("👀 偷看屏幕", "peek_screen", 88, "按需截当前窗口让鲸鲸多模态锐评/帮看报错（平时 0 截屏）"),
        ("📋 问剪贴板", "ask_clipboard", 88, "一键翻译、排错或毒舌点评你刚复制的内容"),
        ("🍅 25分专注", "start_pomodoro", 88, "开启 25 分钟海洋沙漏番茄钟，鲸鲸乖乖坐角落监工"),
        ("📊 今日日报", "daily_report", 88, "生成今日摸鱼 & 吃米 3:4 可分享战报卡片"),
    ]

    UTIL_DEFS = [
        ("😈 喊大肥鱼", "tease_fat", 86),
        ("🔧 归位图标", "restore_icons", 86),
        ("⚙ 话痨/设置", "open_settings", 94),
        ("✕ 收起", "close", 64),
    ]

    def __init__(self) -> None:
        super().__init__(
            None,
            QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.WindowStaysOnTopHint
            | QtCore.Qt.Tool,
        )
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(WHEEL_STYLE)

        self._layout_mode = "RING"  # "RING" | "ARCH" | "PANEL"
        self._arc_center = QtCore.QPointF(243, 234)
        self._arc_rx = 172.0
        self._arc_ry = 156.0

        self._buttons: dict[str, QtWidgets.QPushButton] = {}
        self._mode_pills: dict[str, QtWidgets.QPushButton] = {}
        self._tool_pills: list[QtWidgets.QPushButton] = []
        self._util_pills: list[QtWidgets.QPushButton] = []

        self._fade_anim = QtCore.QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(145)

        self._create_widgets()
        self._apply_ring_layout()

    def _create_widgets(self) -> None:
        self.lbl_rice = QtWidgets.QLabel("🖥️ 桌面模式 · 🍚 0碗", self)
        self.lbl_rice.setObjectName("RiceBanner")
        self.lbl_rice.setAlignment(QtCore.Qt.AlignCenter)

        for label, act, _deg, is_primary, tip in self.RADIAL_ITEMS:
            btn = QtWidgets.QPushButton(label, self)
            btn.setProperty("class", "RadialBtnPrimary" if is_primary else "RadialBtn")
            btn.setToolTip(tip)
            btn.setCursor(QtCore.Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, a=act: self._pick(a))
            self._buttons[act] = btn

        for lbl, act, key, _w, tip in self.MODE_DEFS:
            b = QtWidgets.QPushButton(lbl, self)
            b.setProperty("class", "MiniPill")
            b.setToolTip(tip)
            b.setCursor(QtCore.Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, a=act: self._pick(a))
            self._mode_pills[key] = b

        for lbl, act, _w, tip in self.TOOL_DEFS:
            b = QtWidgets.QPushButton(lbl, self)
            b.setProperty("class", "MiniPill")
            b.setToolTip(tip)
            b.setCursor(QtCore.Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, a=act: self._pick(a))
            self._tool_pills.append(b)

        for lbl, act, _w in self.UTIL_DEFS:
            b = QtWidgets.QPushButton(lbl, self)
            b.setProperty("class", "MiniPill")
            b.setCursor(QtCore.Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, a=act: self._pick(a))
            self._util_pills.append(b)

    # ---------------- 3 Adaptive Zero-Overlap Layouts ----------------
    def _apply_ring_layout(self) -> None:
        """Full 360° circular Star-Ring when 鲸鲸 has space on all 4 sides."""
        self._layout_mode = "RING"
        self.setFixedSize(486, 544)
        self._arc_center = QtCore.QPointF(243, 234)
        self._arc_rx, self._arc_ry = 172.0, 156.0

        self.lbl_rice.setGeometry(68, 6, 350, 26)
        bw, bh = 108, 34
        for _lbl, act, deg, _p, _tip in self.RADIAL_ITEMS:
            rad = math.radians(deg)
            bx = self._arc_center.x() + math.cos(rad) * self._arc_rx - bw / 2
            by = self._arc_center.y() + math.sin(rad) * self._arc_ry - bh / 2
            self._buttons[act].setGeometry(int(round(bx)), int(round(by)), bw, bh)

        self._place_bottom_bars(y1=438, y2=472, y3=506, width=486)

    def _apply_arch_layout(self) -> None:
        """Wide 200° Upper Star-Arch when 鲸鲸 is standing on the bottom taskbar."""
        self._layout_mode = "ARCH"
        self.setFixedSize(564, 424)
        self._arc_center = QtCore.QPointF(282, 326)
        self._arc_rx, self._arc_ry = 216.0, 146.0

        self.lbl_rice.setGeometry(102, 6, 360, 26)
        self._place_bottom_bars(y1=38, y2=70, y3=102, width=564)

        bw, bh = 106, 33
        for act, deg in self.ARCH_ORDER_ANGLES:
            rad = math.radians(deg)
            bx = self._arc_center.x() + math.cos(rad) * self._arc_rx - bw / 2
            by = self._arc_center.y() + math.sin(rad) * self._arc_ry - bh / 2
            self._buttons[act].setGeometry(int(round(bx)), int(round(by)), bw, bh)

    def _apply_panel_layout(self) -> None:
        """Sleek compact Star-Card beside 鲸鲸 when she's tucked in an extreme corner (BL/BR/Top)."""
        self._layout_mode = "PANEL"
        self.setFixedSize(276, 434)
        self.lbl_rice.setGeometry(12, 12, 252, 26)

        # 2x4 clean grid of the 8 main action pills
        order = [
            "feed_rice", "open_chat",
            "pat", "meme_skit",
            "lean_icon", "drag_icon",
            "hop_icons", "climb_icon",
        ]
        bw, bh = 120, 34
        for idx, act in enumerate(order):
            row, col = divmod(idx, 2)
            bx = 14 + col * 128
            by = 48 + row * 42
            self._buttons[act].setGeometry(bx, by, bw, bh)

        # 2x2 position & quiet pills
        mode_keys = ["DOCK_BL", "DOCK_BR", "FREE_PLAY", "QUIET"]
        for idx, key in enumerate(mode_keys):
            row, col = divmod(idx, 2)
            self._mode_pills[key].setGeometry(14 + col * 128, 224 + row * 32, 120, 26)

        # 2x2 AI superpower tool pills (Vision / Clipboard / Pomodoro / Daily Report)
        for idx, btn in enumerate(self._tool_pills):
            row, col = divmod(idx, 2)
            btn.setGeometry(14 + col * 128, 294 + row * 31, 120, 25)

        # 2x2 utility pills
        for idx, btn in enumerate(self._util_pills):
            row, col = divmod(idx, 2)
            btn.setGeometry(14 + col * 128, 362 + row * 31, 120, 25)

    def _place_bottom_bars(self, y1: int, y2: int, y3: int, width: int) -> None:
        row1_w = sum(x[3] for x in self.MODE_DEFS) + 8 * 3
        cx = int((width - row1_w) / 2)
        for _lbl, _act, key, w, _tip in self.MODE_DEFS:
            self._mode_pills[key].setGeometry(cx, y1, w, 26)
            cx += w + 8

        row2_w = sum(x[2] for x in self.TOOL_DEFS) + 8 * 3
        cx = int((width - row2_w) / 2)
        for btn, (_lbl, _act, w, _tip) in zip(self._tool_pills, self.TOOL_DEFS):
            btn.setGeometry(cx, y2, w, 26)
            cx += w + 8

        row3_w = sum(x[2] for x in self.UTIL_DEFS) + 8 * 3
        cx = int((width - row3_w) / 2)
        for btn, (_lbl, _act, w) in zip(self._util_pills, self.UTIL_DEFS):
            btn.setGeometry(cx, y3, w, 26)
            cx += w + 8

    def _pick(self, act: str) -> None:
        self.hide()
        if act != "close":
            self.action_chosen.emit(act)

    def update_scene_and_stats(
        self,
        scene_mode: str,
        scene_banner: str,
        bowls: int,
        tokens: int,
        full_level: int,
        behavior_mode: str = "FREE_PLAY",
        chattiness: int = 1,
    ) -> None:
        tok_str = f"{tokens / 1000:.1f}k" if tokens >= 1000 else str(tokens)
        rice_s = "😵晕碳" if full_level >= 3 else f"🍚{bowls}碗·{tok_str}t"
        banner_short = scene_banner[:18] if self._layout_mode == "PANEL" else scene_banner
        self.lbl_rice.setText(f"{banner_short} · {rice_s}")

        is_quiet = (chattiness == 0) or (behavior_mode == "FOCUS_QUIET")
        for key, pill in self._mode_pills.items():
            active = (key == "QUIET" and is_quiet) or (key == behavior_mode)
            if key == "QUIET":
                pill.setText("💬 恢复说话" if is_quiet else "🤫 闭嘴安静")
            pill.setProperty("active", active)
            pill.style().unpolish(pill)
            pill.style().polish(pill)

        if scene_mode == "APP":
            app_labels = {
                "lean_icon": ("🛋 靠控件坐", "走到当前应用里的真实控件或窗口边缘靠着坐下吐槽"),
                "drag_icon": ("👀 围观界面", "识别当前打开的应用标签/按钮并凑近戳它吐槽"),
                "hop_icons": ("🦘 跳标签栏", "在当前应用真实的标签页或工具栏按钮上跳房子蹦迪"),
                "climb_icon": ("🧗 爬应用栏", "把当前应用侧边栏或窗口侧边当攀岩墙爬到顶上"),
            }
            for act, (lbl, tip) in app_labels.items():
                if act in self._buttons:
                    self._buttons[act].setText(lbl)
                    self._buttons[act].setToolTip(tip)
        else:
            desk_labels = {
                "lean_icon": ("🛋 靠图标坐", "走到桌面上真实可见的图标旁倚靠坐下（真图标会轻轻晃动）"),
                "drag_icon": ("🏃 真拖图标", "直接拖动桌面上真实的原生图标遛弯，玩完自动归位"),
                "hop_icons": ("🦘 图标跳房", "踩着真实桌面图标一路 Duang~ 连跳，每个真图标都会弹跳"),
                "climb_icon": ("🧗 图标攀岩", "把一列真实桌面图标当攀岩墙手脚并用爬到最高顶"),
            }
            for act, (lbl, tip) in desk_labels.items():
                if act in self._buttons:
                    self._buttons[act].setText(lbl)
                    self._buttons[act].setToolTip(tip)

    def open_around(
        self,
        pet_rect: QtCore.QRect,
        screen_geom: QtCore.QRect,
        bowls: int,
        tokens: int,
        full_level: int,
        scene_mode: str = "DESKTOP",
        scene_banner: str = "🖥️ 桌面模式",
        behavior_mode: str = "FREE_PLAY",
        chattiness: int = 1,
    ) -> None:
        pcx = pet_rect.center().x()
        pcy = pet_rect.center().y()
        space_l = pcx - screen_geom.left()
        space_r = screen_geom.right() - pcx
        space_t = pcy - screen_geom.top()
        space_b = screen_geom.bottom() - pcy

        if space_l >= 245 and space_r >= 245 and space_t >= 235 and space_b >= 275:
            # Plenty of space on all 4 sides -> Full 360° Star-Ring centered pixel-exactly on 鲸鲸!
            self._apply_ring_layout()
            x = int(pcx - self._arc_center.x())
            y = int(pcy - self._arc_center.y())
        elif space_l >= 285 and space_r >= 285 and space_t >= 280:
            # Near bottom taskbar with horizontal room -> Wide 200° Upper Star-Arch above & beside 鲸鲸!
            self._apply_arch_layout()
            x = int(pcx - self._arc_center.x())
            y = int(pet_rect.bottom() - self.height() + 10)
        else:
            # Extreme corner (bottom-left, bottom-right, or top edge) -> Sleek Star-Card cleanly BESIDE 鲸鲸!
            self._apply_panel_layout()
            if pcx > screen_geom.center().x():
                x = pet_rect.left() - self.width() - 8
            else:
                x = pet_rect.right() + 8
            y = pet_rect.bottom() - self.height() + 4

        x = max(screen_geom.left() + 6, min(screen_geom.right() - self.width() - 6, x))
        y = max(screen_geom.top() + 6, min(screen_geom.bottom() - self.height() - 6, y))

        self.update_scene_and_stats(
            scene_mode, scene_banner, bowls, tokens, full_level,
            behavior_mode=behavior_mode, chattiness=chattiness,
        )
        self.move(int(x), int(y))
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self._fade_anim.stop()
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.start()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)

        if self._layout_mode == "PANEL":
            box = QtCore.QRectF(4, 4, self.width() - 8, self.height() - 8)
            path = QtGui.QPainterPath()
            path.addRoundedRect(box, 18, 18)
            grad = QtGui.QLinearGradient(box.topLeft(), box.bottomRight())
            grad.setColorAt(0.0, QtGui.QColor(12, 26, 56, 238))
            grad.setColorAt(1.0, QtGui.QColor(22, 46, 94, 236))
            painter.fillPath(path, grad)
            painter.setPen(QtGui.QPen(QtGui.QColor(156, 218, 255, 195), 1.6))
            painter.drawPath(path)
            return

        cx, cy = self._arc_center.x(), self._arc_center.y()
        if self._layout_mode == "RING":
            painter.setPen(QtGui.QPen(QtGui.QColor(135, 208, 255, 118), 2.0, QtCore.Qt.DashLine))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawEllipse(QtCore.QPointF(cx, cy), self._arc_rx, self._arc_ry)
            painter.setPen(QtGui.QPen(QtGui.QColor(242, 208, 128, 75), 1.2))
            painter.drawEllipse(QtCore.QPointF(cx, cy), self._arc_rx - 24, self._arc_ry - 22)
            star_angles = (-67.5, -22.5, 22.5, 67.5, 112.5, 157.5, -157.5, -112.5)
        else:
            # Upper 200° crescent halo arc
            rect_outer = QtCore.QRectF(cx - self._arc_rx, cy - self._arc_ry, self._arc_rx * 2, self._arc_ry * 2)
            rect_inner = QtCore.QRectF(cx - (self._arc_rx - 22), cy - (self._arc_ry - 20), (self._arc_rx - 22) * 2, (self._arc_ry - 20) * 2)
            painter.setPen(QtGui.QPen(QtGui.QColor(135, 208, 255, 125), 2.0, QtCore.Qt.DashLine))
            painter.drawArc(rect_outer, -10 * 16, 200 * 16)
            painter.setPen(QtGui.QPen(QtGui.QColor(242, 208, 128, 82), 1.2))
            painter.drawArc(rect_inner, -6 * 16, 192 * 16)
            star_angles = (-176.5, -149.5, -121.5, -90.0, -58.5, -30.5, -3.5)

        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor(246, 218, 138, 185))
        for deg in star_angles:
            rad = math.radians(deg)
            sx = cx + math.cos(rad) * (self._arc_rx - 2)
            sy = cy + math.sin(rad) * (self._arc_ry - 2)
            s = 4.2
            pts = [
                QtCore.QPointF(sx, sy - s),
                QtCore.QPointF(sx + s * 0.28, sy - s * 0.28),
                QtCore.QPointF(sx + s, sy),
                QtCore.QPointF(sx + s * 0.28, sy + s * 0.28),
                QtCore.QPointF(sx, sy + s),
                QtCore.QPointF(sx - s * 0.28, sy + s * 0.28),
                QtCore.QPointF(sx - s, sy),
                QtCore.QPointF(sx - s * 0.28, sy - s * 0.28),
            ]
            painter.drawPolygon(QtGui.QPolygonF(pts))

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        self.hide()
        event.accept()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        if event.key() == QtCore.Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event: QtGui.QEvent) -> None:
        if event.type() == QtCore.QEvent.ActivationChange and not self.isActiveWindow():
            self.hide()
        super().changeEvent(event)
