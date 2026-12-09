"""60 FPS Vertical (1080x1920) Real-UI Promotional Video & 3:4 Cover Renderer for 鲸鲸桌宠.

Uses the ACTUAL JingJingPet sprites, SpriteDirector, ParticleSystem, RadialActionWheel,
and ChatPanelWindow rendered cleanly via PySide6 QPainter and piped directly to ffmpeg (H.264 + AAC).
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TMP_DIR = PROJECT_ROOT / "data" / "promo_tmp"
QA_DIR = PROJECT_ROOT / "data" / "promo_qa"
TMP_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("TEMP", str(TMP_DIR))
os.environ.setdefault("TMP", str(TMP_DIR))
os.environ.setdefault("QT_QPA_PLATFORM", "windows")

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6 import QtCore, QtGui, QtWidgets

from promo.build_audio import build_full_audio
from src.config import MindState, PetConfig, SPRITES_DIR
from src.particles import ParticleSystem
from src.sprite_manager import SpriteDirector
from src.ui_bubble import EMOTION_BADGES
from src.ui_chat import ChatPanelWindow
from src.ui_radial_menu import RadialActionWheel

PROMO_DIR = PROJECT_ROOT / "promo"
FFMPEG = Path(os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg") or "ffmpeg")

W, H = 1080, 1920
FPS = 60
DURATION = 36.0
TOTAL_FRAMES = int(FPS * DURATION)

# Center live Windows 11 monitor viewport inside 1080x1920
MON_X, MON_Y, MON_W, MON_H = 42, 318, 996, 1188
FLOOR_Y = MON_H - 64  # Above Windows 11 glass taskbar


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_inout(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_back(t: float) -> float:
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


@dataclass
class MockDesktopIcon:
    name: str
    symbol: str
    bg1: str
    bg2: str
    ox: float
    oy: float
    x: float = 0.0
    y: float = 0.0
    bounce_y: float = 0.0
    selected: bool = False

    def __post_init__(self) -> None:
        self.x, self.y = self.ox, self.oy


def draw_star4(painter: QtGui.QPainter, cx: float, cy: float, size: float, color: QtGui.QColor) -> None:
    painter.save()
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(color)
    inn = size * 0.25
    pts = [
        QtCore.QPointF(cx, cy - size),
        QtCore.QPointF(cx + inn, cy - inn),
        QtCore.QPointF(cx + size, cy),
        QtCore.QPointF(cx + inn, cy + inn),
        QtCore.QPointF(cx, cy + size),
        QtCore.QPointF(cx - inn, cy + inn),
        QtCore.QPointF(cx - size, cy),
        QtCore.QPointF(cx - inn, cy - inn),
    ]
    painter.drawPolygon(QtGui.QPolygonF(pts))
    painter.restore()


def draw_cursor(painter: QtGui.QPainter, x: float, y: float, pressing: bool = False) -> None:
    painter.save()
    painter.translate(x, y)
    if pressing:
        painter.scale(0.88, 0.88)
        painter.setPen(QtGui.QPen(QtGui.QColor(135, 220, 255, 200), 2.5))
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawEllipse(QtCore.QPointF(0, 0), 18, 18)
    poly = QtGui.QPolygonF([
        QtCore.QPointF(0, 0),
        QtCore.QPointF(0, 32),
        QtCore.QPointF(8, 25),
        QtCore.QPointF(14, 36),
        QtCore.QPointF(19, 34),
        QtCore.QPointF(13, 23),
        QtCore.QPointF(23, 22),
    ])
    painter.setPen(QtGui.QPen(QtGui.QColor(15, 25, 48), 2.2, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawPolygon(poly)
    painter.restore()


def draw_speech_bubble(
    painter: QtGui.QPainter,
    cx: float,
    bottom_y: float,
    text: str,
    emotion: str = "smug",
    max_w: int = 440,
    reveal: float = 1.0,
) -> None:
    if not text or reveal <= 0.02:
        return
    shown = text[: max(2, int(round(len(text) * clamp(reveal))))]
    font_title = QtGui.QFont("Microsoft YaHei UI", 13, QtGui.QFont.Bold)
    font_body = QtGui.QFont("Microsoft YaHei UI", 15, QtGui.QFont.DemiBold)
    fm = QtGui.QFontMetrics(font_body)
    rect = fm.boundingRect(QtCore.QRect(0, 0, max_w - 40, 320), QtCore.Qt.TextWordWrap, text)
    bw = max(220, min(max_w, rect.width() + 48))
    bh = max(92, rect.height() + 68)
    bx = clamp(cx - bw * 0.5, 18, MON_W - bw - 18)
    by = clamp(bottom_y - bh - 14, 18, MON_H - bh - 80)

    painter.save()
    box = QtCore.QRectF(bx, by, bw, bh)
    # Shadow
    sh = QtGui.QPainterPath()
    sh.addRoundedRect(box.translated(0, 6), 20, 20)
    painter.fillPath(sh, QtGui.QColor(4, 12, 30, 130))

    bg = QtGui.QPainterPath()
    bg.addRoundedRect(box, 20, 20)
    grad = QtGui.QLinearGradient(box.topLeft(), box.bottomRight())
    grad.setColorAt(0.0, QtGui.QColor(13, 28, 62, 242))
    grad.setColorAt(1.0, QtGui.QColor(24, 54, 108, 238))
    painter.fillPath(bg, grad)
    painter.setBrush(QtCore.Qt.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(168, 224, 255, 235), 2.2))
    painter.drawPath(bg)

    # Pointer triangle toward JingJing
    px = clamp(cx, bx + 28, bx + bw - 28)
    tri = QtGui.QPolygonF([
        QtCore.QPointF(px - 10, box.bottom() - 1),
        QtCore.QPointF(px + 10, box.bottom() - 1),
        QtCore.QPointF(px, box.bottom() + 13),
    ])
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(QtGui.QColor(22, 50, 100, 238))
    painter.drawPolygon(tri)
    painter.setPen(QtGui.QPen(QtGui.QColor(168, 224, 255, 230), 2.0))
    painter.drawLine(QtCore.QPointF(px - 10, box.bottom()), QtCore.QPointF(px, box.bottom() + 13))
    painter.drawLine(QtCore.QPointF(px + 10, box.bottom()), QtCore.QPointF(px, box.bottom() + 13))

    badge_lbl, badge_hex = EMOTION_BADGES.get(emotion, ("🫧 鲸鲸", "#8CE0FF"))
    painter.setFont(font_title)
    painter.setPen(QtGui.QColor(badge_hex))
    painter.drawText(QtCore.QRectF(bx + 18, by + 10, bw - 50, 26), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, badge_lbl)
    draw_star4(painter, bx + bw - 22, by + 22, 7.5, QtGui.QColor(246, 214, 130, 235))

    painter.setFont(font_body)
    painter.setPen(QtGui.QColor(244, 250, 255))
    painter.drawText(
        QtCore.QRectF(bx + 18, by + 40, bw - 36, bh - 48),
        QtCore.Qt.TextWordWrap | QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop,
        shown,
    )
    painter.restore()


class PromoRenderer:
    def __init__(self) -> None:
        self.sprites = SpriteDirector()
        self.particles = ParticleSystem()
        self.avatar = QtGui.QPixmap(str(SPRITES_DIR / "avatar.png"))

        # Grab crisp native PySide6 RadialActionWheel & ChatPanelWindow textures off-screen (no window flash!)
        self.wheel_widget = RadialActionWheel()
        self.wheel_widget.setAttribute(QtCore.Qt.WA_DontShowOnScreen, True)
        self.wheel_widget._apply_ring_layout()
        self.wheel_widget.update_scene_and_stats(
            "DESKTOP", "🖥️ 桌面模式 (100可见真图标)", 0, 12800, 0,
            behavior_mode="FREE_PLAY", chattiness=1,
        )
        self.wheel_widget.show()
        QtWidgets.QApplication.processEvents()
        self.pm_wheel = self.wheel_widget.grab()
        self.wheel_widget.hide()

        # Pre-render live ChatPanelWindow for Shot 5 (user message + DeepSeek reply + tool confirmation)
        cfg = PetConfig.load()
        mind = MindState(mood=92, affinity=68, rice_bowls_fed=3, total_tokens_eaten=18420)
        mind.chat_history = [
            {"role": "user", "content": "大肥鱼！5分钟后提醒我喝水，再去右下角乖乖坐着", "time": "01:48"},
            {
                "role": "assistant",
                "content": "谁是大肥鱼啦！三头身黄金比例懂不懂！5分钟后准时敲你脑壳喝水——才不是心疼你，是怕你猝死了没人给我充白饭Token！\n✦ ⏰ 定时提醒已设好：5 分钟后提醒「喝水」",
                "time": "01:48",
            },
        ]
        chat_w = ChatPanelWindow(cfg, mind)
        chat_w.setAttribute(QtCore.Qt.WA_DontShowOnScreen, True)
        chat_w.refresh_all()
        chat_w.show()
        QtWidgets.QApplication.processEvents()
        self.pm_chat_full = chat_w.grab()

        mind.chat_history = [mind.chat_history[0]]
        chat_w.refresh_all()
        QtWidgets.QApplication.processEvents()
        self.pm_chat_user_only = chat_w.grab()
        chat_w.hide()

        # Pre-render stylized deep-sea desktop wallpaper inside monitor viewport
        self.wallpaper = self._build_wallpaper()

        # Crisp desktop icons inside the 996x1188 Windows 11 monitor (generous top headroom for climbing & bubbles!)
        self.icons: list[MockDesktopIcon] = [
            MockDesktopIcon("Steam", "🎮", "#1D4378", "#2E7AC4", 72, 340),
            MockDesktopIcon("微信", "💬", "#199B4E", "#2ED46E", 72, 495),
            MockDesktopIcon("Chrome", "🌐", "#2B6CE6", "#58B9FF", 72, 650),
            MockDesktopIcon("VS Code", "💻", "#1B63B8", "#3AA6F5", 72, 805),
            MockDesktopIcon("回收站", "🗑️", "#395276", "#6C8FB8", 796, 380),
            MockDesktopIcon("哔哩哔哩", "📺", "#D94D86", "#FF7FB0", 796, 535),
            MockDesktopIcon("论文终稿.pdf", "📄", "#C84242", "#F06E6E", 796, 690),
            MockDesktopIcon("鲸鲸桌宠", "🐳", "#2358C8", "#5EC5FF", 796, 845),
        ]

        # Track one-shot particle triggers by event key
        self._fired: set[str] = set()

    def _once(self, key: str, cond: bool) -> bool:
        if cond and key not in self._fired:
            self._fired.add(key)
            return True
        return False

    def _build_wallpaper(self) -> QtGui.QPixmap:
        pm = QtGui.QPixmap(MON_W, MON_H)
        p = QtGui.QPainter(pm)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        grad = QtGui.QLinearGradient(0, 0, MON_W, MON_H)
        grad.setColorAt(0.0, QtGui.QColor(12, 26, 58))
        grad.setColorAt(0.48, QtGui.QColor(22, 48, 96))
        grad.setColorAt(1.0, QtGui.QColor(14, 34, 72))
        p.fillRect(0, 0, MON_W, MON_H, grad)

        # Soft dreamy ocean moonlit glow orbs
        for cx, cy, r, col in [
            (MON_W * 0.52, MON_H * 0.34, 360, QtGui.QColor(68, 158, 255, 58)),
            (MON_W * 0.22, MON_H * 0.72, 290, QtGui.QColor(46, 118, 232, 48)),
            (MON_W * 0.82, MON_H * 0.65, 260, QtGui.QColor(115, 204, 255, 42)),
        ]:
            rg = QtGui.QRadialGradient(cx, cy, r)
            rg.setColorAt(0.0, col)
            rg.setColorAt(1.0, QtGui.QColor(0, 0, 0, 0))
            p.setBrush(rg)
            p.setPen(QtCore.Qt.NoPen)
            p.drawEllipse(QtCore.QPointF(cx, cy), r, r)

        # Subtle stylized ocean wave ribbons near lower desktop
        for idx, (y_base, amp, alpha) in enumerate([(860, 26, 26), (940, 32, 32), (1030, 22, 38)]):
            path = QtGui.QPainterPath()
            path.moveTo(0, MON_H)
            for x in range(0, MON_W + 20, 20):
                y = y_base + math.sin(x * 0.0085 + idx * 1.4) * amp
                path.lineTo(x, y)
            path.lineTo(MON_W, MON_H)
            path.closeSubpath()
            p.fillPath(path, QtGui.QColor(96, 184, 255, alpha))

        # Subtle starry dots
        for i in range(42):
            sx = (i * 197 + 43) % MON_W
            sy = (i * 131 + 29) % int(MON_H * 0.72)
            rad = 1.4 + (i % 3) * 0.7
            p.setBrush(QtGui.QColor(220, 242, 255, 85 + (i % 4) * 28))
            p.drawEllipse(QtCore.QPointF(sx, sy), rad, rad)
        p.end()
        return pm

    def _draw_desktop_icons(self, p: QtGui.QPainter) -> None:
        font_sym = QtGui.QFont("Segoe UI Emoji", 28)
        font_lbl = QtGui.QFont("Microsoft YaHei UI", 12, QtGui.QFont.DemiBold)
        for ic in self.icons:
            x, y = ic.x, ic.y + ic.bounce_y
            # Windows native translucent selection box when selected/pulled/stomped!
            if ic.selected:
                p.setBrush(QtGui.QColor(95, 180, 255, 76))
                p.setPen(QtGui.QPen(QtGui.QColor(168, 228, 255, 220), 2.0))
                p.drawRoundedRect(QtCore.QRectF(x - 10, y - 8, 122, 122), 10, 10)

            # Crisp glass app tile
            tile = QtCore.QRectF(x + 16, y, 70, 70)
            grad = QtGui.QLinearGradient(tile.topLeft(), tile.bottomRight())
            grad.setColorAt(0.0, QtGui.QColor(ic.bg1))
            grad.setColorAt(1.0, QtGui.QColor(ic.bg2))
            p.setBrush(grad)
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 110), 1.6))
            p.drawRoundedRect(tile, 16, 16)

            if ic.name == "鲸鲸桌宠" and not self.avatar.isNull():
                p.drawPixmap(QtCore.QRect(int(x + 21), int(y + 5), 60, 60), self.avatar)
            else:
                p.setFont(font_sym)
                p.setPen(QtGui.QColor(255, 255, 255))
                p.drawText(tile, QtCore.Qt.AlignCenter, ic.symbol)

            # Label with dark shadow for crisp readability
            lbl_rect = QtCore.QRectF(x - 8, y + 74, 118, 32)
            p.setFont(font_lbl)
            p.setPen(QtGui.QColor(4, 10, 24, 200))
            p.drawText(lbl_rect.translated(1, 1.5), QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop, ic.name)
            p.setPen(QtGui.QColor(242, 248, 255))
            p.drawText(lbl_rect, QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop, ic.name)

    def _draw_taskbar(self, p: QtGui.QPainter) -> None:
        tb = QtCore.QRectF(0, MON_H - 64, MON_W, 64)
        p.fillRect(tb, QtGui.QColor(10, 20, 42, 224))
        p.setPen(QtGui.QPen(QtGui.QColor(150, 208, 255, 65), 1.2))
        p.drawLine(QtCore.QPointF(0, MON_H - 64), QtCore.QPointF(MON_W, MON_H - 64))

        # Centered Win11 taskbar icons
        icons = ["❖", "🔍", "📁", "🌐", "💻", "💬", "🐳"]
        start_x = MON_W / 2 - (len(icons) * 52) / 2
        p.setFont(QtGui.QFont("Segoe UI Emoji", 19))
        for i, sym in enumerate(icons):
            rx = start_x + i * 52
            if sym == "🐳":
                p.setBrush(QtGui.QColor(74, 158, 255, 68))
                p.setPen(QtCore.Qt.NoPen)
                p.drawRoundedRect(QtCore.QRectF(rx, MON_H - 54, 42, 44), 9, 9)
                p.drawPixmap(QtCore.QRect(int(rx + 6), int(MON_H - 48), 30, 30), self.avatar)
                p.setBrush(QtGui.QColor(120, 215, 255))
                p.drawRoundedRect(QtCore.QRectF(rx + 14, MON_H - 12, 14, 3), 1.5, 1.5)
            else:
                p.setPen(QtGui.QColor(225, 240, 255))
                p.drawText(QtCore.QRectF(rx, MON_H - 54, 42, 44), QtCore.Qt.AlignCenter, sym)

        # Tray clock
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 11.5))
        p.setPen(QtGui.QColor(220, 236, 255))
        p.drawText(QtCore.QRectF(MON_W - 115, MON_H - 56, 100, 48), QtCore.Qt.AlignCenter, "01:48\n2026/12/10")

    def _draw_chrome_app_window(self, p: QtGui.QPainter, slide: float, scan_glow: float) -> list[QtCore.QRectF]:
        """Sleek mock Chrome window showing Bilibili / GitHub / DeepSeek tabs with UIA scan highlights."""
        e = ease_out(slide)
        wy = lerp(MON_H + 60, 340, e)
        win_r = QtCore.QRectF(36, wy, MON_W - 72, 742)

        p.save()
        # Shadow + frame
        sh = QtGui.QPainterPath()
        sh.addRoundedRect(win_r.translated(0, 10), 18, 18)
        p.fillPath(sh, QtGui.QColor(2, 8, 22, 165))

        path = QtGui.QPainterPath()
        path.addRoundedRect(win_r, 18, 18)
        p.fillPath(path, QtGui.QColor(20, 27, 45, 248))
        p.setBrush(QtCore.Qt.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(115, 168, 235, 140), 1.8))
        p.drawPath(path)
        p.setClipPath(path)

        # Chrome top tab strip
        p.fillRect(QtCore.QRectF(win_r.left(), win_r.top(), win_r.width(), 56), QtGui.QColor(14, 20, 36))
        tab_names = ["📺 哔哩哔哩 - 大肥鱼", "🐙 GitHub", "🐳 DeepSeek", "🎮 摸鱼攻略"]
        tab_rects: list[QtCore.QRectF] = []
        tx = win_r.left() + 18
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 11.5, QtGui.QFont.Bold))
        for idx, tname in enumerate(tab_names):
            tw = 216 if idx == 0 else 174
            tr = QtCore.QRectF(tx, win_r.top() + 10, tw, 44)
            tab_rects.append(tr)
            p.setBrush(QtGui.QColor(34, 48, 80) if idx == 0 else QtGui.QColor(22, 31, 52))
            p.setPen(QtCore.Qt.NoPen)
            p.drawRoundedRect(tr, 10, 10)
            p.setPen(QtGui.QColor(242, 248, 255) if idx == 0 else QtGui.QColor(168, 194, 228))
            p.drawText(tr.adjusted(10, 0, -8, 0), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, tname)
            tx += tw + 10

        # Address bar
        addr_r = QtCore.QRectF(win_r.left() + 20, win_r.top() + 66, win_r.width() - 40, 40)
        p.setBrush(QtGui.QColor(12, 18, 32))
        p.setPen(QtGui.QPen(QtGui.QColor(86, 130, 195, 110), 1.2))
        p.drawRoundedRect(addr_r, 18, 18)
        p.setFont(QtGui.QFont("Segoe UI", 12))
        p.setPen(QtGui.QColor(168, 210, 255))
        p.drawText(addr_r.adjusted(18, 0, -18, 0), QtCore.Qt.AlignVCenter, "🔒  https://www.bilibili.com/video/deepseek-whale-girl")

        # Bilibili-style content cards inside browser
        body_y = win_r.top() + 124
        # Hero video preview card
        hero_r = QtCore.QRectF(win_r.left() + 24, body_y, win_r.width() - 48, 285)
        hg = QtGui.QLinearGradient(hero_r.topLeft(), hero_r.bottomRight())
        hg.setColorAt(0.0, QtGui.QColor(24, 52, 106))
        hg.setColorAt(1.0, QtGui.QColor(54, 102, 178))
        p.setBrush(hg)
        p.setPen(QtCore.Qt.NoPen)
        p.drawRoundedRect(hero_r, 14, 14)
        p.setPen(QtGui.QColor(255, 255, 255, 230))
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 21, QtGui.QFont.Bold))
        p.drawText(hero_r, QtCore.Qt.AlignCenter, "▶  【全网爆火】蓝色大肥鱼二创合集 · 1080P60")

        # Secondary cards row with rich mini thumbnails & view counters
        card_styles = [
            ("#3258A8", "#5E9CFF", "▶ 31.2万", "大肥鱼吃白饭名场面"),
            ("#6A3C98", "#A76BFF", "▶ 18.6万", "Claude 大小姐 vs 鲸鲸"),
            ("#1E7B8C", "#42C4DC", "▶ 24.9万", "DeepSeek 赛博鱼灾实录"),
        ]
        for c, (c1, c2, views, title) in enumerate(card_styles):
            cw = (win_r.width() - 72) / 3
            cr = QtCore.QRectF(win_r.left() + 24 + c * (cw + 12), body_y + 306, cw, 148)
            p.setBrush(QtGui.QColor(24, 36, 62))
            p.setPen(QtGui.QPen(QtGui.QColor(95, 145, 215, 75), 1.0))
            p.drawRoundedRect(cr, 12, 12)
            # Colorful mini video thumbnail banner inside card
            thumb = QtCore.QRectF(cr.left() + 8, cr.top() + 8, cr.width() - 16, 86)
            tg = QtGui.QLinearGradient(thumb.topLeft(), thumb.bottomRight())
            tg.setColorAt(0.0, QtGui.QColor(c1))
            tg.setColorAt(1.0, QtGui.QColor(c2))
            p.setBrush(tg)
            p.setPen(QtCore.Qt.NoPen)
            p.drawRoundedRect(thumb, 9, 9)
            p.setFont(QtGui.QFont("Microsoft YaHei UI", 11, QtGui.QFont.Bold))
            p.setPen(QtGui.QColor(255, 255, 255, 235))
            p.drawText(thumb.adjusted(10, 0, -10, -6), QtCore.Qt.AlignLeft | QtCore.Qt.AlignBottom, views)
            # Card title
            p.setPen(QtGui.QColor(218, 236, 255))
            p.setFont(QtGui.QFont("Microsoft YaHei UI", 12, QtGui.QFont.Bold))
            p.drawText(cr.adjusted(10, 98, -10, -8), QtCore.Qt.TextWordWrap | QtCore.Qt.AlignVCenter, title)

        # UIA Live Recognition Highlight Glow Boxes on detected tabs!
        if scan_glow > 0.01:
            a = int(235 * scan_glow)
            p.setBrush(QtGui.QColor(72, 220, 255, int(48 * scan_glow)))
            p.setPen(QtGui.QPen(QtGui.QColor(110, 240, 255, a), 2.5, QtCore.Qt.DashLine))
            for tr in tab_rects:
                p.drawRoundedRect(tr.adjusted(-2, -2, 2, 2), 11, 11)
            # Detection HUD badge aligned cleanly on left so 鲸鲸 on right never overlaps text!
            hud = QtCore.QRectF(win_r.left() + 24, win_r.bottom() - 66, 610, 44)
            p.setBrush(QtGui.QColor(10, 26, 54, int(236 * scan_glow)))
            p.setPen(QtGui.QPen(QtGui.QColor(110, 230, 255, a), 1.8))
            p.drawRoundedRect(hud, 14, 14)
            p.setFont(QtGui.QFont("Microsoft YaHei UI", 12.5, QtGui.QFont.Bold))
            p.setPen(QtGui.QColor(135, 238, 255, a))
            p.drawText(
                hud.adjusted(14, 0, -14, 0),
                QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft,
                "⚡ UIA 实时识别：Chrome (4个标签页) · 0% 轮询占用",
            )
        p.restore()
        return tab_rects

    def _draw_pet(
        self,
        p: QtGui.QPainter,
        cx: float,
        foot_y: float,
        size: float,
        state: str,
        emotion: str,
        facing_right: bool,
        dt: float,
        drag_vx: float = 0.0,
        is_speaking: bool = False,
        shadow: bool = True,
    ) -> None:
        self.sprites.facing_right = facing_right
        self.sprites.update(dt, state, is_speaking, drag_vx)
        pm = self.sprites.current_pixmap(state, is_speaking, emotion)
        if pm.isNull():
            return

        if shadow and state not in ("DRAG", "FALL", "CLIMB", "HOP_ICONS"):
            lift = max(0.0, -self.sprites.offset_y.value)
            sc = max(0.45, 1.0 - lift / 42.0)
            sh_w = size * 0.48 * sc
            sh_h = size * 0.07 * sc
            grad = QtGui.QRadialGradient(cx, foot_y, sh_w * 0.55)
            grad.setColorAt(0.0, QtGui.QColor(6, 16, 40, int(115 * sc)))
            grad.setColorAt(1.0, QtGui.QColor(6, 16, 40, 0))
            p.setBrush(grad)
            p.setPen(QtCore.Qt.NoPen)
            p.drawEllipse(QtCore.QPointF(cx, foot_y), sh_w * 0.5, sh_h * 0.5)

        bx, by = self.sprites.breathing_factors(state)
        sx = self.sprites.scale_x.value * bx
        sy = self.sprites.scale_y.value * by
        pivot_y = foot_y - size * (0.76 if state == "DRAG" else (0.45 if state == "CLIMB" else 0.04))

        p.save()
        p.translate(cx, pivot_y + self.sprites.offset_y.value)
        p.rotate(self.sprites.tilt_deg.value)
        p.scale(sx, sy)
        p.translate(-cx, -pivot_y)
        top_x = cx - size * 0.5
        top_y = foot_y - size * 0.94
        p.drawPixmap(QtCore.QRectF(top_x, top_y, size, size), pm, QtCore.QRectF(pm.rect()))
        p.restore()

    def _draw_outer_frame(
        self,
        p: QtGui.QPainter,
        t: float,
        chapter_tag: str,
        headline: str,
        subline: str,
        bottom_caption: str,
        chapter_idx: int,
    ) -> None:
        # Deep ocean backdrop
        bg = QtGui.QLinearGradient(0, 0, W, H)
        bg.setColorAt(0.0, QtGui.QColor(7, 16, 38))
        bg.setColorAt(0.5, QtGui.QColor(13, 30, 66))
        bg.setColorAt(1.0, QtGui.QColor(7, 17, 40))
        p.fillRect(0, 0, W, H, bg)

        # Animated subtle ambient bokeh & gold stars in outer margins
        for i in range(14):
            ang = t * 0.45 + i * 0.9
            bx = (i * 173 + 60) % W
            by = (i * 211 + int(t * 24)) % H
            if MON_X < bx < MON_X + MON_W and MON_Y < by < MON_Y + MON_H:
                continue
            col = QtGui.QColor(246, 214, 132, int(75 + 45 * math.sin(ang)))
            draw_star4(p, bx, by, 5.5 + (i % 3) * 2.2, col)

        # Top chapter badge pill (dynamically sized so text NEVER overflows!)
        if chapter_tag:
            tag_font = QtGui.QFont("Microsoft YaHei UI", 14, QtGui.QFont.Bold)
            fm_tag = QtGui.QFontMetrics(tag_font)
            pill_w = min(W - 96, max(440, fm_tag.horizontalAdvance(chapter_tag) + 64))
            pill = QtCore.QRectF(W * 0.5 - pill_w * 0.5, 74, pill_w, 44)
            p.setBrush(QtGui.QColor(20, 46, 98, 230))
            p.setPen(QtGui.QPen(QtGui.QColor(242, 210, 128, 215), 1.8))
            p.drawRoundedRect(pill, 22, 22)
            p.setFont(tag_font)
            p.setPen(QtGui.QColor(255, 228, 152))
            p.drawText(pill, QtCore.Qt.AlignCenter, chapter_tag)

        # Giant bold viral headline
        if headline:
            p.setFont(QtGui.QFont("Microsoft YaHei UI", 34, QtGui.QFont.Black))
            p.setPen(QtGui.QColor(4, 10, 26, 210))
            p.drawText(QtCore.QRectF(36, 130 + 3, W - 72, 74), QtCore.Qt.AlignCenter, headline)
            p.setPen(QtGui.QColor(255, 255, 255))
            p.drawText(QtCore.QRectF(36, 130, W - 72, 74), QtCore.Qt.AlignCenter, headline)

        if subline:
            p.setFont(QtGui.QFont("Microsoft YaHei UI", 18, QtGui.QFont.DemiBold))
            p.setPen(QtGui.QColor(148, 216, 255))
            p.drawText(QtCore.QRectF(48, 212, W - 96, 44), QtCore.Qt.AlignCenter, subline)

        # Bottom dynamic subtitle card + progress pills (cleanly above Douyin/XHS bottom UI!)
        if bottom_caption:
            cap_r = QtCore.QRectF(56, 1542, W - 112, 86)
            p.setBrush(QtGui.QColor(13, 28, 62, 225))
            p.setPen(QtGui.QPen(QtGui.QColor(130, 206, 255, 165), 1.8))
            p.drawRoundedRect(cap_r, 22, 22)
            p.setFont(QtGui.QFont("Microsoft YaHei UI", 21, QtGui.QFont.Bold))
            p.setPen(QtGui.QColor(255, 246, 212))
            p.drawText(cap_r.adjusted(20, 0, -20, 0), QtCore.Qt.AlignCenter, bottom_caption)

        # Progress pills (5 chapters) + animated ocean beat bars
        bar_y = 1666
        seg_w = 136
        gap = 18
        total_bw = 5 * seg_w + 4 * gap
        sx = (W - total_bw) / 2
        for i in range(5):
            r = QtCore.QRectF(sx + i * (seg_w + gap), bar_y, seg_w, 8)
            p.setPen(QtCore.Qt.NoPen)
            if i < chapter_idx:
                p.setBrush(QtGui.QColor(102, 204, 255))
            elif i == chapter_idx:
                p.setBrush(QtGui.QColor(255, 224, 134))
            else:
                p.setBrush(QtGui.QColor(255, 255, 255, 45))
            p.drawRoundedRect(r, 4, 4)

        # Mini animated audio beat equalizer bars at y=1700
        for b in range(18):
            bx = W * 0.5 - 180 + b * 20
            bh = 8 + abs(math.sin(t * 7.8 + b * 0.55)) * 24
            p.setBrush(QtGui.QColor(115, 208, 255, 145))
            p.drawRoundedRect(QtCore.QRectF(bx, 1718 - bh * 0.5, 8, bh), 4, 4)

    def render_frame(self, frame_idx: int) -> QtGui.QImage:
        t = frame_idx / FPS
        dt = 1.0 / FPS
        img = QtGui.QImage(W, H, QtGui.QImage.Format_RGB32)
        p = QtGui.QPainter(img)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)

        # ---------------- Scene Director & Timeline (0..36s) ----------------
        if t < 3.8:
            tag = "✦ DEEPSEEK 蓝色大肥鱼 · 60FPS 实机演示"
            head = "把「大肥鱼」做成了 AI 桌宠！"
            sub = "会上桌爬图标 · 狂炫白米饭 · 贱萌斗嘴 · 独立 EXE"
            cap = "⚡ 23 套精修透明立绘 · 独立桌面应用零黑框"
            ch_idx = 0
        elif t < 9.5:
            tag = "✦ 实机演示 01 / 05 · 原生桌面图标整活"
            head = "会偷拖图标、跳房子、还攀岩！"
            sub = "直接操作 Windows 真实原生图标 · 玩完自动放回"
            cap = "🏃 偷拖 Steam → 🦘 图标跳房子 → ★ 攀岩登顶回收站！"
            ch_idx = 0
        elif t < 15.5:
            tag = "✦ 实机演示 02 / 05 · 深海星环 × 喂吃白饭"
            head = "点一下展开星环 · 喂她吃白饭！"
            sub = "实时统计 Token 吃米账本 · 连炫三碗还会晕碳犯困"
            cap = "🍚 大肥鱼经典热梗还原：炫完三碗大白饭直接晕碳 Zzz"
            ch_idx = 1
        elif t < 20.8:
            tag = "✦ 实机演示 03 / 05 · 全方位分区鼠标互动"
            head = "摸头脸红 · 戳尾炸毛 · 拎起晃脚"
            sub = "60FPS 弹簧挤压形变 + 物理拖拽惯性 + 海洋粒子特效"
            cap = "💕 摸头冒爱心 · 💢 戳敏感鲸尾溅水花回怼 · 物理抛落"
            ch_idx = 2
        elif t < 26.8:
            tag = "✦ 实机演示 04 / 05 · 0占用识别打开的应用"
            head = "打开软件自动识别 · 不隔空穿帮！"
            sub = "Win32 内核事件钩子 + UIA · 0% 轮询占用自动切应用模式"
            cap = "⚡ 实时识别 B站/Chrome 真实标签页 · 跳上标签栏抓摸鱼！"
            ch_idx = 3
        elif t < 32.6:
            tag = "✦ 实机演示 05 / 05 · DeepSeek 大脑 × 发指令干活"
            head = "按 Alt+J 贱萌斗嘴 · 还能帮你干活！"
            sub = "Doro × 塔菲反差萌人格 · 定时提醒 / 搜网页 / 角落乖巧停靠"
            cap = "😈 举空碗讨充值 → ⚠ 服务器繁忙 → 🎬 Absolute Cinema！"
            ch_idx = 4
        else:
            tag, head, sub, cap, ch_idx = "", "", "", "", 4

        # Special full-canvas luxury Outro End-Card (32.6s ~ 36.0s)
        if t >= 32.6:
            self._render_outro(p, t)
            p.end()
            return img

        self._draw_outer_frame(p, t, tag, head, sub, cap, ch_idx)

        # Monitor outer luminous bezel
        mon_rect = QtCore.QRectF(MON_X, MON_Y, MON_W, MON_H)
        bezel_path = QtGui.QPainterPath()
        bezel_path.addRoundedRect(mon_rect.adjusted(-4, -4, 4, 4), 30, 30)
        p.setPen(QtGui.QPen(QtGui.QColor(124, 206, 255, 195), 3.0))
        p.setBrush(QtGui.QColor(6, 14, 34))
        p.drawPath(bezel_path)

        # Clip inside the live Windows 11 monitor viewport
        clip_path = QtGui.QPainterPath()
        clip_path.addRoundedRect(mon_rect, 26, 26)
        p.save()
        p.setClipPath(clip_path)
        p.translate(MON_X, MON_Y)

        # Reset desktop icon offsets cleanly each frame unless actively moved/bounced
        for ic in self.icons:
            ic.x, ic.y = ic.ox, ic.oy
            ic.bounce_y = 0.0
            ic.selected = False

        # Base desktop wallpaper + icons
        p.drawPixmap(0, 0, self.wallpaper)

        # Default cursor & bubble
        cursor_pos: tuple[float, float, bool] | None = None
        bubble_args: tuple[float, float, str, str, float] | None = None
        pet_cx, pet_fy = MON_W * 0.5, float(FLOOR_Y)
        pet_size = 295.0
        pet_state = "IDLE"
        pet_emo = "smug"
        pet_right = True
        drag_vx = 0.0
        is_speaking = False
        draw_tug_rope_to: tuple[float, float] | None = None

        # ======================== SHOT 0: HOOK (0.0 - 3.8s) ========================
        if t < 3.8:
            self._draw_desktop_icons(p)
            self._draw_taskbar(p)
            if t < 0.55:
                u = clamp(t / 0.55)
                pet_cx = MON_W * 0.5
                pet_fy = lerp(120.0, float(FLOOR_Y), u * u)
                pet_state = "FALL"
            else:
                if self._once("s0_land", True):
                    self.sprites.trigger_squash(1.28, 0.72)
                    self.particles.emit_stars(MON_W * 0.5, FLOOR_Y - 120, 14)
                    self.particles.emit_bubbles(MON_W * 0.5, FLOOR_Y - 60, 8)
                pet_cx = MON_W * 0.5
                pet_fy = float(FLOOR_Y)
                pet_state = "JUMP" if t < 1.35 else "SMUG"
                is_speaking = 1.05 <= t <= 3.5
                bubble_args = (
                    pet_cx, pet_fy - pet_size * 0.92,
                    "Ciallo～尊贵的深海蓝鲸大明星鲸鲸驾到！准备好被我拆桌面了吗略略略！😈",
                    "smug", (t - 0.85) / 0.72,
                )

        # ======================== SHOT 1: REAL ICON PLAY (3.8 - 9.5s) ========================
        elif t < 9.5:
            steam, wechat, chrome, vscode, recycle, bili, pdf, _ = self.icons
            if t < 5.7:
                # 1A: Pull REAL Steam icon across desktop!
                pet_size = 250.0
                u = clamp((t - 3.8) / 1.1)
                if t < 4.95:
                    e = ease_inout(u)
                    dx = lerp(0.0, 270.0, e)
                    steam.x = steam.ox + dx
                    steam.selected = True
                    pet_cx = steam.x + 175
                    pet_fy = steam.y + 128
                    pet_state = "PULL_ICON"
                    pet_right = False
                    draw_tug_rope_to = (steam.x + 52, steam.y + 42)
                    if self._once("s1_pull", t > 4.15):
                        self.particles.emit_stars(steam.x + 50, steam.y + 40, 8)
                else:
                    # Smug triumph beside dragged Steam icon!
                    steam.x = steam.ox + 270.0
                    steam.selected = True
                    pet_cx = steam.x + 175
                    pet_fy = steam.y + 128
                    pet_state = "SMUG"
                    pet_right = False
                    if self._once("s1_smug", True):
                        self.sprites.trigger_bounce(-3.0)
                        self.particles.emit_stars(pet_cx, pet_fy - 130, 10)
                bubble_args = (
                    pet_cx, pet_fy - pet_size * 0.92,
                    "嘿嘿借你 Steam 遛一圈！哈？明明是它自己脚滑跑过来的略略略~ 😈",
                    "smug", (t - 3.95) / 0.72,
                )
            elif t < 7.75:
                # 1B: Parabolic HOPSCOTCH across 微信 -> Chrome -> VS Code -> 论文 with REAL ICON BOUNCE!
                pet_size = 235.0
                hops = [
                    (5.70, 6.25, (wechat.x + 52, wechat.y + 4), (chrome.x + 52, chrome.y + 4), chrome, "h1"),
                    (6.25, 6.85, (chrome.x + 52, chrome.y + 4), (vscode.x + 52, vscode.y + 4), vscode, "h2"),
                    (6.85, 7.45, (vscode.x + 52, vscode.y + 4), (pdf.x + 52, pdf.y + 4), pdf, "h3"),
                ]
                pet_state = "HOP_ICONS"
                pet_cx, pet_fy = pdf.x + 52, pdf.y + 4
                for t0, t1, (sx, sy), (ex, ey), target_ic, hkey in hops:
                    if t0 <= t < t1:
                        u = (t - t0) / (t1 - t0)
                        pet_cx = lerp(sx, ex, u)
                        pet_fy = lerp(sy, ey, u) - 4.0 * 96.0 * u * (1.0 - u)
                        pet_right = ex >= sx
                    elif t >= t1 and t < t1 + 0.25:
                        # Real icon depresses down & springs back!
                        du = (t - t1) / 0.25
                        target_ic.bounce_y = math.sin(du * math.pi) * 14.0
                        target_ic.selected = True
                        if self._once(hkey, True):
                            self.sprites.trigger_squash(1.26, 0.74)
                            self.particles.emit_ripple(target_ic.x + 52, target_ic.y + 8)
                            self.particles.emit_stars(target_ic.x + 52, target_ic.y - 10, 7)
                if t >= 7.45:
                    pet_state = "JUMP"
                    pet_cx, pet_fy = pdf.x + 52, pdf.y + 4
                bubble_args = (
                    pet_cx, pet_fy - pet_size * 0.90,
                    "Duang~ Duang~ 踩着你微信、Chrome、论文跳房子！真图标都在弹跳诶！",
                    "excited", (t - 5.8) / 1.0,
                )
            else:
                # 1C: ROCK-CLIMB up vertical right column (论文 -> 哔哩哔哩 -> 回收站 summit!)
                pet_size = 230.0
                u = clamp((t - 7.75) / 1.25)
                if u < 1.0:
                    pet_state = "CLIMB"
                    pet_right = True
                    pet_cx = recycle.x - 52
                    pet_fy = lerp(pdf.y + 85, recycle.y + 18, ease_inout(u))
                    if 0.3 < u < 0.6:
                        bili.selected = True
                        bili.bounce_y = math.sin(t * 24) * 3.0
                    elif u >= 0.6:
                        recycle.selected = True
                        recycle.bounce_y = math.sin(t * 24) * 3.0
                else:
                    pet_state = "JUMP"
                    pet_cx = recycle.x + 52
                    pet_fy = recycle.y + 4
                    recycle.selected = True
                    if self._once("s1_summit", True):
                        self.sprites.trigger_bounce(-3.8)
                        self.particles.emit_stars(pet_cx, pet_fy - 130, 12)
                bubble_args = (
                    pet_cx - 80, pet_fy - pet_size * 0.92,
                    "吭哧吭哧…登顶「回收站」成功！杂鱼主人快抬头仰望本深海岩壁之王！★",
                    "excited", (t - 7.80) / 0.65,
                )
            self._draw_desktop_icons(p)
            self._draw_taskbar(p)

        # ======================== SHOT 2: RADIAL WHEEL & WHITE RICE (9.5 - 15.5s) ========================
        elif t < 15.5:
            self._draw_desktop_icons(p)
            self._draw_taskbar(p)
            pet_cx = MON_W * 0.5
            pet_fy = 700.0
            if t < 11.2:
                # Cursor glides onto 鲸鲸, clicks, radial star-ring blooms while she freezes politely!
                pet_state = "IDLE"
                pet_size = 268.0
                if t < 9.95:
                    cu = ease_inout((t - 9.5) / 0.45)
                    cursor_pos = (lerp(240, pet_cx + 15, cu), lerp(820, pet_fy - 125, cu), t > 9.85)
                else:
                    # Wheel pops open at exact 486:512 ratio centered on 鲸鲸! Cursor clicks 🍚 喂吃白饭!
                    wu = ease_back((t - 9.95) / 0.30)
                    wsz_w = 616.0 * wu
                    wsz_h = (616.0 * 512.0 / 486.0) * wu
                    wx = pet_cx - wsz_w * 0.5
                    wy = (pet_fy - 122.0) - wsz_h * (234.0 / 512.0)
                    p.save()
                    p.setOpacity(clamp((t - 9.95) / 0.16))
                    p.drawPixmap(QtCore.QRectF(wx, wy, wsz_w, wsz_h), self.pm_wheel, QtCore.QRectF(self.pm_wheel.rect()))
                    p.restore()
                    cu = ease_inout((t - 10.25) / 0.72)
                    cursor_pos = (lerp(pet_cx + 15, pet_cx, cu), lerp(pet_fy - 125, wy + wsz_h * (78.0 / 512.0), cu), t > 11.02)
            elif t < 13.85:
                # Eating heaped bowls of WHITE RICE (eat_rice sprite!)
                pet_state = "EAT_RICE"
                pet_size = 330.0
                bowls = 1 if t < 12.1 else (2 if t < 13.0 else 3)
                if self._once("s2_r1", t >= 11.2):
                    self.sprites.trigger_squash(1.16, 0.85)
                    self.particles.emit_rice_bowl(pet_cx, pet_fy - 150)
                if self._once("s2_r2", t >= 12.6):
                    self.sprites.trigger_squash(1.15, 0.86)
                    self.particles.emit_rice_bowl(pet_cx, pet_fy - 150)
                # Floating rice bowl counter badge
                rc = QtCore.QRectF(pet_cx - 175, pet_fy + 22, 350, 44)
                p.setBrush(QtGui.QColor(14, 30, 64, 232))
                p.setPen(QtGui.QPen(QtGui.QColor(246, 214, 130, 225), 2.0))
                p.drawRoundedRect(rc, 22, 22)
                p.setFont(QtGui.QFont("Microsoft YaHei UI", 14, QtGui.QFont.Bold))
                p.setPen(QtGui.QColor(255, 234, 158))
                p.drawText(rc, QtCore.Qt.AlignCenter, f"🍚 今日已炫 {bowls} 碗大白饭 · Token 进账！")
                is_speaking = t < 13.2
                bubble_args = (
                    pet_cx, pet_fy - pet_size * 0.92,
                    "哇呜！！热腾腾的大白米饭！谁说本鲸只吃白饭不干活的！真香嚼嚼嚼🍚",
                    "eat_rice", (t - 11.20) / 0.65,
                )
            else:
                # 3 bowls -> Carb coma (晕碳犯困 SLEEP hugging whale tail!)
                pet_state = "SLEEP"
                pet_size = 315.0
                if self._once("s2_zzz1", t >= 14.0):
                    self.particles.emit_zzz(pet_cx + 68, pet_fy - 190)
                if self._once("s2_zzz2", t >= 14.7):
                    self.particles.emit_zzz(pet_cx + 76, pet_fy - 200)
                bubble_args = (
                    pet_cx, pet_fy - pet_size * 0.86,
                    "嗝～连炫三碗彻底晕碳啦……我去抱尾巴眯一会儿，代码你自己测完告诉我 Zzz",
                    "sleepy", (t - 13.9) / 0.9,
                )

        # ======================== SHOT 3: MOUSE INTERACTIONS (15.5 - 20.8s) ========================
        elif t < 20.8:
            self._draw_desktop_icons(p)
            self._draw_taskbar(p)
            pet_cx = MON_W * 0.5
            pet_fy = float(FLOOR_Y)
            pet_size = 320.0
            if t < 17.5:
                # 3A: Head Pat!
                pet_state = "PAT"
                stroke_x = pet_cx + math.sin((t - 15.5) * 9.5) * 42.0
                cursor_pos = (stroke_x, pet_fy - 255, False)
                if self._once("s3_pat", t >= 15.95):
                    self.sprites.trigger_squash(1.16, 0.85)
                    self.particles.emit_hearts(pet_cx, pet_fy - 245, 9)
                    self.particles.emit_stars(pet_cx, pet_fy - 230, 7)
                bubble_args = (
                    pet_cx, pet_fy - pet_size * 0.92,
                    "唔哇~ 别乱揉呆毛和蕾丝发箍啦！……好、好吧手感不错准你再摸三秒💕",
                    "shy", (t - 15.70) / 0.65,
                )
            elif t < 19.0:
                # 3B: Tail Poke -> Angry Pout + Splash!
                pet_state = "POUT"
                cursor_pos = (pet_cx + 108, pet_fy - 74, t < 17.9)
                if self._once("s3_tail", t >= 17.65):
                    self.sprites.trigger_squash(0.86, 1.16)
                    self.particles.emit_splash(pet_cx + 95, pet_fy - 75, 13)
                bubble_args = (
                    pet_cx, pet_fy - pet_size * 0.92,
                    "呀！！不准偷袭本鲸黄金尾鳍！！再戳就把你鼠标拍飞💢",
                    "pout", (t - 17.6) / 0.8,
                )
            else:
                # 3C: Grab, Lift & Pendulum Swing, then Bounce Land!
                if t < 19.95:
                    u = (t - 19.0) / 0.95
                    pet_state = "DRAG"
                    pet_cx = MON_W * 0.5 + math.sin(u * math.pi * 2.0) * 155.0
                    pet_fy = float(FLOOR_Y) - 240.0 * math.sin(u * math.pi * 0.85)
                    drag_vx = math.cos(u * math.pi * 2.0) * 420.0
                    cursor_pos = (pet_cx, pet_fy - 255, True)
                    bubble_args = (
                        pet_cx, pet_fy - pet_size * 0.95,
                        "哇啊放我下来！拎小鲸鱼后颈皮是违法的裙摆要飞啦！",
                        "pout", 1.0,
                    )
                else:
                    pet_state = "IDLE"
                    pet_cx = MON_W * 0.5
                    pet_fy = float(FLOOR_Y)
                    if self._once("s3_drop", True):
                        self.sprites.trigger_squash(1.26, 0.74)
                        self.particles.emit_bubbles(pet_cx, pet_fy - 20, 8)

        # ======================== SHOT 4: ACTIVE APP UIA RECOGNITION (20.8 - 26.8s) ========================
        elif t < 26.8:
            self._draw_desktop_icons(p)
            slide = clamp((t - 20.8) / 0.55)
            scan_glow = clamp((t - 21.3) / 0.4) * (1.0 if t < 25.8 else clamp((26.8 - t)))
            tab_rects = self._draw_chrome_app_window(p, slide, scan_glow)
            self._draw_taskbar(p)
            pet_size = 265.0

            if t < 23.1:
                pet_size = 255.0
                pet_cx = MON_W * 0.79
                pet_fy = float(FLOOR_Y)
                pet_state = "SMUG"
                is_speaking = 22.5 <= t <= 24.5
                if self._once("s4_scan", t >= 21.4):
                    self.particles.emit_stars(MON_W * 0.5, 360, 10)
                bubble_args = (
                    pet_cx - 65, pet_fy - pet_size * 0.93,
                    "抓到现行！！打开 B站 摸鱼被本大肥鱼逮到啦！快交白饭当封口费！🍚😈",
                    "smug", (t - 21.65) / 0.62,
                )
            else:
                # Hops right across the REAL detected Chrome tabs (clean headroom inside monitor)!
                pet_size = 212.0
                tr0, tr1, tr2, tr3 = tab_rects
                tab_hops = [
                    (23.1, 23.85, (tr0.center().x(), tr0.top() + 8), (tr1.center().x(), tr1.top() + 8), "th1"),
                    (23.85, 24.6, (tr1.center().x(), tr1.top() + 8), (tr2.center().x(), tr2.top() + 8), "th2"),
                    (24.6, 25.35, (tr2.center().x(), tr2.top() + 8), (tr3.center().x(), tr3.top() + 8), "th3"),
                ]
                pet_state = "HOP_ICONS"
                pet_cx, pet_fy = tr3.center().x(), tr3.top() + 8
                for t0, t1, (sx, sy), (ex, ey), k in tab_hops:
                    if t0 <= t < t1:
                        u = (t - t0) / (t1 - t0)
                        pet_cx = lerp(sx, ex, u)
                        pet_fy = lerp(sy, ey, u) - 4.0 * 64.0 * u * (1.0 - u)
                        pet_right = True
                    elif t >= t1 and self._once(k, True):
                        self.sprites.trigger_squash(1.22, 0.78)
                        self.particles.emit_ripple(ex, ey)
                        self.particles.emit_stars(ex, ey - 10, 6)
                if t >= 25.35:
                    pet_state = "SMUG"
                bubble_args = (
                    pet_cx, 152.0,
                    "Duang~ 在你真实浏览器标签页上跳房子！绝不隔空穿帮戳底下桌面！",
                    "excited", (t - 23.3) / 1.0,
                )

        # ======================== SHOT 5: DEEPSEEK CHAT, COMMANDS & MEME FINALE (26.8 - 32.6s) ========================
        else:
            self._draw_desktop_icons(p)
            self._draw_taskbar(p)
            if t < 30.25:
                # Alt+J keycap flash + Real DeepSeek ChatPanelWindow!
                if t < 27.6:
                    kp = QtCore.QRectF(MON_W * 0.5 - 135, 88, 270, 56)
                    p.setBrush(QtGui.QColor(26, 62, 130, 238))
                    p.setPen(QtGui.QPen(QtGui.QColor(255, 224, 134), 2.2))
                    p.drawRoundedRect(kp, 16, 16)
                    p.setFont(QtGui.QFont("Microsoft YaHei UI", 17, QtGui.QFont.Bold))
                    p.setPen(QtGui.QColor(255, 245, 200))
                    p.drawText(kp, QtCore.Qt.AlignCenter, "⌨ 全局热键 Alt + J")

                # Slide in real Chat Panel on left/center while 鲸鲸 trots cleanly to bottom-right corner!
                cu = ease_out((t - 27.0) / 0.45)
                chat_pm = self.pm_chat_user_only if t < 28.45 else self.pm_chat_full
                cx_panel = lerp(-480, 44, cu)
                p.drawPixmap(QtCore.QRectF(cx_panel, 174, 496, 645), chat_pm, QtCore.QRectF(chat_pm.rect()))
                if t >= 28.5:
                    tag_cmd = QtCore.QRectF(cx_panel + 12, 834, 472, 44)
                    p.setBrush(QtGui.QColor(12, 30, 68, 235))
                    p.setPen(QtGui.QPen(QtGui.QColor(246, 214, 130, 210), 1.8))
                    p.drawRoundedRect(tag_cmd, 14, 14)
                    p.setFont(QtGui.QFont("Microsoft YaHei UI", 13.5, QtGui.QFont.Bold))
                    p.setPen(QtGui.QColor(255, 236, 168))
                    p.drawText(tag_cmd, QtCore.Qt.AlignCenter, "⚡ 指令已执行：定时喝水提醒 + 右下角乖巧停靠")

                # 鲸鲸 walks to bottom-right corner and sits politely facing inward!
                if t < 28.5:
                    pet_cx = 760.0
                    pet_fy = float(FLOOR_Y)
                    pet_state = "THINK"
                    pet_right = False
                elif t < 29.5:
                    wu = ease_inout((t - 28.5) / 1.0)
                    pet_cx = lerp(760.0, 835.0, wu)
                    pet_fy = float(FLOOR_Y)
                    pet_state = "WALK"
                    pet_right = True
                else:
                    pet_cx = 835.0
                    pet_fy = float(FLOOR_Y)
                    pet_state = "SIT"
                    pet_right = False
                    if self._once("s5_sit", True):
                        self.sprites.trigger_squash(1.16, 0.85)
                        self.particles.emit_stars(pet_cx, pet_fy - 140, 8)
                bubble_args = (
                    pet_cx - 85, pet_fy - pet_size * 0.9,
                    "收到！5分钟后准时喊你喝水，本鲸先乖乖坐右下角不挡你屏幕~ ✦",
                    "happy", (t - 28.45) / 0.62,
                )
            else:
                # RAPID-FIRE ICONIC DEEPSEEK MEME MONTAGE! (30.25 -> 32.6s)
                pet_cx = MON_W * 0.5
                pet_fy = 775.0
                pet_size = 420.0
                # Dramatic spotlight behind 鲸鲸!
                sp = QtGui.QRadialGradient(pet_cx, pet_fy - 190, 340)
                sp.setColorAt(0.0, QtGui.QColor(95, 185, 255, 115))
                sp.setColorAt(1.0, QtGui.QColor(0, 0, 0, 0))
                p.setBrush(sp)
                p.setPen(QtCore.Qt.NoPen)
                p.drawEllipse(QtCore.QPointF(pet_cx, pet_fy - 190), 340, 340)

                if t < 31.05:
                    pet_state = "BEG_RICE"
                    pet_emo = "beg_rice"
                    meme_txt = "🥺 举空碗：大肥鱼需要充值吃白饭喵～"
                    if self._once("m1", True):
                        self.sprites.trigger_squash(1.12, 0.88)
                        self.particles.emit_bubbles(pet_cx, pet_fy - 220, 7)
                elif t < 31.8:
                    pet_state = "SERVER_BUSY"
                    pet_emo = "busy"
                    meme_txt = "⚠ 服务器繁忙，请稍后重试…（烧CPU）"
                    if self._once("m2", True):
                        self.particles.emit_server_busy(pet_cx, pet_fy - 260)
                else:
                    pet_state = "CINEMA"
                    pet_emo = "cinema"
                    meme_txt = "✋😐🤚  ABSOLUTE CINEMA  绝对电影！"
                    if self._once("m3", True):
                        self.sprites.trigger_bounce(-3.2)
                        self.particles.emit_stars(pet_cx, pet_fy - 240, 16)

                # Giant meme caption card right below her
                mc = QtCore.QRectF(90, 845, MON_W - 180, 86)
                p.setBrush(QtGui.QColor(12, 26, 58, 240))
                p.setPen(QtGui.QPen(QtGui.QColor(255, 224, 134, 240), 2.6))
                p.drawRoundedRect(mc, 22, 22)
                p.setFont(QtGui.QFont("Microsoft YaHei UI", 24, QtGui.QFont.Black))
                p.setPen(QtGui.QColor(255, 242, 186))
                p.drawText(mc, QtCore.Qt.AlignCenter, meme_txt)

        # Draw shimmering tug-rope during Shot 1A real icon drag
        if draw_tug_rope_to is not None:
            hx = pet_cx - pet_size * 0.22
            hy = pet_fy - pet_size * 0.38
            p.setPen(QtGui.QPen(QtGui.QColor(150, 228, 255, 235), 3.4, QtCore.Qt.DashLine))
            p.drawLine(QtCore.QPointF(hx, hy), QtCore.QPointF(draw_tug_rope_to[0], draw_tug_rope_to[1]))
            draw_star4(p, draw_tug_rope_to[0], draw_tug_rope_to[1], 8.5, QtGui.QColor(255, 230, 145))

        # Render 鲸鲸 + particles + bubble + cursor inside monitor!
        self._draw_pet(p, pet_cx, pet_fy, pet_size, pet_state, pet_emo, pet_right, dt, drag_vx, is_speaking)
        self.particles.update(dt)
        self.particles.paint(p)

        if bubble_args is not None:
            draw_speech_bubble(p, bubble_args[0], bubble_args[1], bubble_args[2], bubble_args[3], reveal=bubble_args[4])

        if cursor_pos is not None:
            draw_cursor(p, cursor_pos[0], cursor_pos[1], cursor_pos[2])

        p.restore()
        p.end()
        return img

    def _render_outro(self, p: QtGui.QPainter, t: float) -> None:
        u = ease_out((t - 32.6) / 0.55)
        bg = QtGui.QLinearGradient(0, 0, W, H)
        bg.setColorAt(0.0, QtGui.QColor(8, 18, 44))
        bg.setColorAt(0.5, QtGui.QColor(18, 44, 92))
        bg.setColorAt(1.0, QtGui.QColor(9, 20, 48))
        p.fillRect(0, 0, W, H, bg)

        # Luminous sapphire halo behind hero 鲸鲸
        rg = QtGui.QRadialGradient(W * 0.5, 770, 440)
        rg.setColorAt(0.0, QtGui.QColor(95, 192, 255, 130))
        rg.setColorAt(0.6, QtGui.QColor(45, 118, 228, 52))
        rg.setColorAt(1.0, QtGui.QColor(0, 0, 0, 0))
        p.setBrush(rg)
        p.setPen(QtCore.Qt.NoPen)
        p.drawEllipse(QtCore.QPointF(W * 0.5, 770), 440, 440)

        for i in range(16):
            ang = t * 1.1 + i * 0.8
            sx = W * 0.5 + math.cos(i * 0.78) * (320 + (i % 3) * 85)
            sy = 770 + math.sin(i * 0.78) * (300 + (i % 2) * 90)
            draw_star4(p, sx, sy, 8 + 4 * math.sin(ang), QtGui.QColor(255, 226, 138, 210))

        # Big joyful 鲸鲸 in center + peeking smug & rice mini-avatars on sides
        pm_hero = self.sprites.pixmaps["jump_cheer"]
        sz = 560 * (0.85 + 0.15 * u)
        bob = math.sin(t * 5.0) * 10.0
        p.drawPixmap(QtCore.QRectF(W * 0.5 - sz * 0.5, 510 + bob, sz, sz), pm_hero, QtCore.QRectF(pm_hero.rect()))

        # Side mini showcase badges
        pm_smug = self.sprites.pixmaps["smug_gremlin"]
        pm_rice = self.sprites.pixmaps["eat_rice"]
        p.drawPixmap(QtCore.QRectF(42, 712 - bob * 0.7, 268, 268), pm_smug, QtCore.QRectF(pm_smug.rect()))
        p.drawPixmap(QtCore.QRectF(W - 310, 712 + bob * 0.7, 268, 268), pm_rice, QtCore.QRectF(pm_rice.rect()))

        # Top badge
        top_p = QtCore.QRectF(W * 0.5 - 210, 175, 420, 48)
        p.setBrush(QtGui.QColor(20, 48, 102, 235))
        p.setPen(QtGui.QPen(QtGui.QColor(255, 224, 134, 220), 2.0))
        p.drawRoundedRect(top_p, 24, 24)
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 16, QtGui.QFont.Bold))
        p.setPen(QtGui.QColor(255, 234, 165))
        p.drawText(top_p, QtCore.Qt.AlignCenter, "🐳 DeepSeek 蓝色大肥鱼开源二创")

        # Main title
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 54, QtGui.QFont.Black))
        p.setPen(QtGui.QColor(255, 255, 255))
        p.drawText(QtCore.QRectF(40, 248, W - 80, 96), QtCore.Qt.AlignCenter, "「鲸鲸」AI 桌面宠物")

        p.setFont(QtGui.QFont("Microsoft YaHei UI", 22, QtGui.QFont.Bold))
        p.setPen(QtGui.QColor(152, 222, 255))
        p.drawText(QtCore.QRectF(40, 348, W - 80, 50), QtCore.Qt.AlignCenter, "会爬桌面图标 · 狂炫白米饭 · 贱萌斗嘴 · 帮你干活")

        # 4 Feature highlight cards
        feats = [
            "🖥️ 独立 EXE 零黑框",
            "⚡ 0占用识别当前应用",
            "🧠 DeepSeek / Ollama",
            "🍚 23套立绘 · 60FPS",
        ]
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 18, QtGui.QFont.Bold))
        for idx, ft in enumerate(feats):
            r, c = divmod(idx, 2)
            fr = QtCore.QRectF(96 + c * 454, 1140 + r * 86, 434, 66)
            p.setBrush(QtGui.QColor(18, 42, 88, 225))
            p.setPen(QtGui.QPen(QtGui.QColor(145, 214, 255, 195), 2.0))
            p.drawRoundedRect(fr, 18, 18)
            p.setPen(QtGui.QColor(242, 249, 255))
            p.drawText(fr, QtCore.Qt.AlignCenter, ft)

        # Viral CTA banner (safe above phone bottom overlay)
        cta = QtCore.QRectF(110, 1365, W - 220, 92)
        cg = QtGui.QLinearGradient(cta.topLeft(), cta.topRight())
        cg.setColorAt(0.0, QtGui.QColor(42, 108, 232))
        cg.setColorAt(1.0, QtGui.QColor(74, 186, 255))
        p.setBrush(cg)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 236, 168), 2.6))
        p.drawRoundedRect(cta, 26, 26)
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 26, QtGui.QFont.Black))
        p.setPen(QtGui.QColor(255, 255, 255))
        p.drawText(cta, QtCore.Qt.AlignCenter, "❤️ 点赞收藏 · 评论区扣「大肥鱼」")

        p.setFont(QtGui.QFont("Microsoft YaHei UI", 17, QtGui.QFont.DemiBold))
        p.setPen(QtGui.QColor(156, 218, 255, 210))
        p.drawText(QtCore.QRectF(80, 1480, W - 160, 40), QtCore.Qt.AlignCenter, "Windows 10/11 原生独立桌面应用 · 支持 DeepSeek / 本地 Ollama")

        # Subtle glowing ocean wave ribbons at the bottom of the outro
        for idx, (y_base, amp, alpha) in enumerate([(1715, 24, 24), (1795, 20, 34)]):
            wpath = QtGui.QPainterPath()
            wpath.moveTo(0, H)
            for x in range(0, W + 24, 24):
                wy_pt = y_base + math.sin(x * 0.008 + t * 2.2 + idx * 1.5) * amp
                wpath.lineTo(x, wy_pt)
            wpath.lineTo(W, H)
            wpath.closeSubpath()
            p.fillPath(wpath, QtGui.QColor(96, 188, 255, alpha))

    def render_cover_3x4(self, out_path: Path) -> None:
        """Render an ultra-clickable 1080x1440 (3:4 Xiaohongshu & Douyin cover) poster!"""
        cw, ch = 1080, 1440
        img = QtGui.QImage(cw, ch, QtGui.QImage.Format_RGB32)
        p = QtGui.QPainter(img)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)

        bg = QtGui.QLinearGradient(0, 0, cw, ch)
        bg.setColorAt(0.0, QtGui.QColor(8, 18, 44))
        bg.setColorAt(0.55, QtGui.QColor(20, 48, 100))
        bg.setColorAt(1.0, QtGui.QColor(10, 24, 56))
        p.fillRect(0, 0, cw, ch, bg)

        # Glowing ocean spotlight
        rg = QtGui.QRadialGradient(cw * 0.5, 760, 450)
        rg.setColorAt(0.0, QtGui.QColor(96, 198, 255, 140))
        rg.setColorAt(1.0, QtGui.QColor(0, 0, 0, 0))
        p.setBrush(rg)
        p.setPen(QtCore.Qt.NoPen)
        p.drawEllipse(QtCore.QPointF(cw * 0.5, 760), 450, 450)

        # Top Viral Hook Banner
        tag_r = QtCore.QRectF(230, 54, 620, 52)
        p.setBrush(QtGui.QColor(22, 52, 110, 238))
        p.setPen(QtGui.QPen(QtGui.QColor(255, 224, 134), 2.2))
        p.drawRoundedRect(tag_r, 26, 26)
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 19, QtGui.QFont.Bold))
        p.setPen(QtGui.QColor(255, 234, 162))
        p.drawText(tag_r, QtCore.Qt.AlignCenter, "🐳 DeepSeek 蓝色大肥鱼 · 桌面真宠实机")

        p.setFont(QtGui.QFont("Microsoft YaHei UI", 60, QtGui.QFont.Black))
        p.setPen(QtGui.QColor(4, 10, 28, 220))
        p.drawText(QtCore.QRectF(30, 126 + 4, cw - 60, 96), QtCore.Qt.AlignCenter, "把「鲸鲸」养在桌面上！")
        p.setPen(QtGui.QColor(255, 255, 255))
        p.drawText(QtCore.QRectF(30, 126, cw - 60, 96), QtCore.Qt.AlignCenter, "把「鲸鲸」养在桌面上！")

        p.setFont(QtGui.QFont("Microsoft YaHei UI", 32, QtGui.QFont.Black))
        p.setPen(QtGui.QColor(255, 224, 124))
        p.drawText(QtCore.QRectF(30, 228, cw - 60, 56), QtCore.Qt.AlignCenter, "会偷拖图标 · 狂炫白米饭 · 贱萌斗嘴")

        # Draw Radial Star Ring at exact 486:512 ratio behind hero 鲸鲸 eating white rice!
        ww = 690.0
        wh = ww * 512.0 / 486.0
        wy = 352.0
        p.drawPixmap(QtCore.QRectF(cw * 0.5 - ww * 0.5, wy, ww, wh), self.pm_wheel, QtCore.QRectF(self.pm_wheel.rect()))
        ring_cy = wy + wh * (234.0 / 512.0)
        pm_rice = self.sprites.pixmaps["eat_rice"]
        hero_sz = 340.0
        p.drawPixmap(QtCore.QRectF(cw * 0.5 - hero_sz * 0.5, ring_cy - hero_sz * 0.49, hero_sz, hero_sz), pm_rice, QtCore.QRectF(pm_rice.rect()))

        # Side peeking meme sprites
        pm_smug = self.sprites.pixmaps["smug_gremlin"]
        pm_cin = self.sprites.pixmaps["absolute_cinema"]
        p.drawPixmap(QtCore.QRectF(26, 980, 260, 260), pm_smug, QtCore.QRectF(pm_smug.rect()))
        p.drawPixmap(QtCore.QRectF(cw - 286, 980, 260, 260), pm_cin, QtCore.QRectF(pm_cin.rect()))

        # Bottom feature pills
        pills = ["✨ 60FPS 23套立绘", "🏃 原生真图标互动", "⚡ 0占用识别应用"]
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 18, QtGui.QFont.Bold))
        for i, pl in enumerate(pills):
            pr = QtCore.QRectF(56 + i * 330, 1280, 308, 62)
            p.setBrush(QtGui.QColor(18, 42, 92, 238))
            p.setPen(QtGui.QPen(QtGui.QColor(148, 218, 255), 2.0))
            p.drawRoundedRect(pr, 20, 20)
            p.setPen(QtGui.QColor(246, 252, 255))
            p.drawText(pr, QtCore.Qt.AlignCenter, pl)

        p.end()
        img.save(str(out_path), "PNG")
        print(f"Saved 3:4 viral cover: {out_path}")


def main() -> None:
    PROMO_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Build synchronized 48kHz stereo soundtrack + SFX + voice highlights
    audio_wav = build_full_audio(TMP_DIR / "promo_audio.wav")

    app = QtWidgets.QApplication(sys.argv)
    renderer = PromoRenderer()

    # 2. Generate 3:4 Xiaohongshu / Douyin cover image
    cover_path = PROMO_DIR / "小红书抖音封面_3x4.png"
    renderer.render_cover_3x4(cover_path)

    # 3. Pipe 2,160 live 60 FPS frames directly into ffmpeg (H.264 High + AAC 192k)
    out_mp4 = PROMO_DIR / "鲸鲸桌宠_实机宣传片_竖屏60fps.mp4"
    cmd = [
        str(FFMPEG), "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "bgra",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(audio_wav),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "16",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    ffmpeg_log = TMP_DIR / "ffmpeg_encode.log"
    with open(ffmpeg_log, "wb") as err_f:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err_f)
        assert proc.stdin is not None

        # Save 10 keyframe stills for visual QA across every scene!
        qa_frames = {
            int(1.6 * FPS): "kf1_hook.png",
            int(4.8 * FPS): "kf2_drag_icon.png",
            int(8.7 * FPS): "kf3_climb_icon.png",
            int(10.6 * FPS): "kf4_radial_wheel.png",
            int(12.2 * FPS): "kf5_eat_rice.png",
            int(16.6 * FPS): "kf6_head_pat.png",
            int(22.4 * FPS): "kf7_chrome_uia.png",
            int(24.3 * FPS): "kf7b_chrome_hop.png",
            int(29.2 * FPS): "kf8_chat_dock.png",
            int(32.1 * FPS): "kf9_cinema.png",
            int(34.2 * FPS): "kf10_outro.png",
        }

        t0 = time.perf_counter()
        expected_bytes = W * H * 4
        for f in range(TOTAL_FRAMES):
            qimg = renderer.render_frame(f)
            if f in qa_frames:
                qimg.save(str(QA_DIR / qa_frames[f]), "PNG")
            # Extract raw BGRA bytes cleanly (Format_RGB32 is 4 bytes/px BGRA in little-endian Windows!)
            raw = qimg.constBits()
            if f == 0 and len(raw) != expected_bytes:
                raise RuntimeError(f"Unexpected QImage buffer size: {len(raw)} != {expected_bytes}")
            proc.stdin.write(raw)
            if (f + 1) % 360 == 0:
                el = time.perf_counter() - t0
                print(f"Rendered {f + 1}/{TOTAL_FRAMES} frames ({(f + 1) / FPS:.0f}s) in {el:.1f}s", flush=True)

        proc.stdin.close()
        proc.wait()
        if proc.returncode != 0:
            err_txt = ffmpeg_log.read_text(encoding="utf-8", errors="ignore")
            raise RuntimeError(f"ffmpeg failed (rc={proc.returncode}):\n{err_txt[-2000:]}")

    mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"DONE! Video saved: {out_mp4} ({mb:.2f} MB, {TOTAL_FRAMES} frames @ {FPS}fps)")


if __name__ == "__main__":
    main()
