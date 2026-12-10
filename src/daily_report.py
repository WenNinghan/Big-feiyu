"""Daily Focus / Slacking / White-Rice Activity Tracker & Shareable 3:4 Report Poster for 鲸鲸.

- Zero extra polling overhead: accumulates active app duration cleanly from existing focus events + 10s ticks.
- Renders a Xiaohongshu / WeChat Moments ready 1080x1440 (3:4) ocean-maid summary poster via QPainter.
- Supports 1-click PNG export and 1-click Copy to Clipboard!
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6 import QtCore, QtGui, QtWidgets

from .config import DATA_DIR, MindState, PetConfig, SPRITES_DIR

DAILY_STATS_FILE = DATA_DIR / "daily_stats.json"
REPORTS_DIR = DATA_DIR / "reports"

FOCUS_KEYWORDS = (
    "code", "vscode", "visual studio", "pycharm", "idea", "cursor", "antigravity",
    "terminal", "powershell", "cmd", "wsl", "git", "github", "gitlab", "stackoverflow",
    "word", "excel", "powerpoint", "wps", "zotero", "obsidian", "notion", "typora",
    "arxiv", "scholar", "leetcode", "jupyter", "matlab", "overleaf", "figma", "blender",
    "论文", "文档", "代码", "编译器", "终端",
)
SLACK_KEYWORDS = (
    "bilibili", "哔哩哔哩", "steam", "wechat", "微信", "qq", "douyin", "抖音",
    "xiaohongshu", "小红书", "youtube", "weibo", "微博", "zhihu", "知乎", "nga",
    "tieba", "贴吧", "huya", "虎牙", "douyu", "斗鱼", "twitch", "netflix",
    "网易云", "qq音乐", "spotify", "原神", "崩坏", "绝区零", "英雄联盟", "valorant",
    "游戏", "视频", "直播", "摸鱼",
)


def classify_app(app_label: str) -> str:
    low = (app_label or "").lower()
    if any(k in low for k in SLACK_KEYWORDS):
        return "slack"
    if any(k in low for k in FOCUS_KEYWORDS):
        return "focus"
    return "other"


def format_duration_cn(seconds: float) -> str:
    mins = int(round(max(0.0, seconds) / 60.0))
    if mins < 1:
        secs = int(round(max(0.0, seconds)))
        return f"{secs} 秒" if secs > 0 else "0 分钟"
    if mins < 60:
        return f"{mins} 分钟"
    h, m = divmod(mins, 60)
    return f"{h} 小时 {m} 分" if m else f"{h} 小时"


@dataclass
class DailyStats:
    date: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    focus_sec: float = 0.0
    slack_sec: float = 0.0
    other_sec: float = 0.0
    app_seconds: dict[str, float] = field(default_factory=dict)
    rice_bowls: int = 0
    tokens_eaten: int = 0
    pomodoros_done: int = 0
    icons_pranked: int = 0
    chats_count: int = 0
    peeks_count: int = 0

    def ensure_today(self) -> None:
        today = datetime.now().strftime("%Y-%m-%d")
        if self.date != today:
            self.date = today
            self.focus_sec = 0.0
            self.slack_sec = 0.0
            self.other_sec = 0.0
            self.app_seconds.clear()
            self.rice_bowls = 0
            self.tokens_eaten = 0
            self.pomodoros_done = 0
            self.icons_pranked = 0
            self.chats_count = 0
            self.peeks_count = 0

    def record_active_slice(self, app_name: str, seconds: float) -> None:
        if seconds <= 0 or seconds > 600:
            return
        self.ensure_today()
        label = (app_name or "桌面发呆").strip()[:22] or "桌面发呆"
        cat = classify_app(label)
        if cat == "focus":
            self.focus_sec += seconds
        elif cat == "slack":
            self.slack_sec += seconds
        else:
            self.other_sec += seconds
        self.app_seconds[label] = self.app_seconds.get(label, 0.0) + seconds

    def top_apps(self, limit: int = 4) -> list[tuple[str, float, str]]:
        self.ensure_today()
        items = sorted(self.app_seconds.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        return [(name, sec, classify_app(name)) for name, sec in items]

    def grade_and_verdict(self, mind: MindState) -> tuple[str, str, str, str]:
        """Return (grade_code, grade_title, sprite_name, witty_verdict)."""
        self.ensure_today()
        f_min = self.focus_sec / 60.0
        s_min = self.slack_sec / 60.0
        bowls = self.rice_bowls or mind.rice_bowls_fed

        if self.pomodoros_done >= 2 or (f_min >= 90 and f_min >= s_min * 1.8):
            return (
                "S+",
                "深海卷王之王",
                "jump_cheer",
                f"哇塞！今天硬核搬砖 {format_duration_cn(self.focus_sec)}，还完成了 {self.pomodoros_done} 个番茄钟！本鲸破例夸你一句全宇宙最自律——才不是怕你累倒没人给我充白饭 Token 呢！✨",
            )
        if s_min >= 25 and s_min > f_min * 1.2:
            return (
                "摸鱼王",
                "顶级摸鱼大肥鱼",
                "smug_gremlin",
                f"抓到现行！今天摸鱼冲浪足足 {format_duration_cn(self.slack_sec)}，比搬砖还积极！再这么摸下去本鲸要叫 B 站鱼灾大军把你桌面全占领咯略略略~ 😈",
            )
        if bowls >= 3:
            return (
                "干饭S",
                "五星白饭投喂官",
                "eat_rice",
                f"呜哇！今天居然给本鲸投喂了 {bowls} 碗热腾腾的大白米饭！本大肥鱼吃得圆滚滚快晕碳啦~ 冲着这份大气，明天继续勉为其难陪你斗嘴！🍚",
            )
        if f_min >= 20:
            return (
                "A",
                "劳逸结合小能手",
                "pat_happy",
                f"搬砖 {format_duration_cn(self.focus_sec)} + 摸鱼 {format_duration_cn(self.slack_sec)}，节奏挺舒服嘛~ 记得喝口水活动下脖子，本鲸在右下角盯着你呢！💕",
            )
        return (
            "A-",
            "刚领养的新鲜搭子",
            "idle_happy",
            "今天刚把本深海大明星叫醒陪你开机！多用我聊聊天、开个番茄钟或者喂两碗大白饭，今晚本鲸给你出具一份含金量拉满的摸鱼诊断书！🐳",
        )

    def save(self) -> None:
        self.ensure_today()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        DAILY_STATS_FILE.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls) -> "DailyStats":
        if DAILY_STATS_FILE.exists():
            try:
                raw = json.loads(DAILY_STATS_FILE.read_text(encoding="utf-8"))
                valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
                st = cls(**valid)
                st.ensure_today()
                return st
            except Exception:
                pass
        st = cls()
        st.save()
        return st


def _draw_star4(p: QtGui.QPainter, cx: float, cy: float, size: float, col: QtGui.QColor) -> None:
    p.save()
    p.setPen(QtCore.Qt.NoPen)
    p.setBrush(col)
    inn = size * 0.25
    pts = [
        QtCore.QPointF(cx, cy - size), QtCore.QPointF(cx + inn, cy - inn),
        QtCore.QPointF(cx + size, cy), QtCore.QPointF(cx + inn, cy + inn),
        QtCore.QPointF(cx, cy + size), QtCore.QPointF(cx - inn, cy + inn),
        QtCore.QPointF(cx - size, cy), QtCore.QPointF(cx - inn, cy - inn),
    ]
    p.drawPolygon(QtGui.QPolygonF(pts))
    p.restore()


def render_daily_report_poster(stats: DailyStats, mind: MindState, config: PetConfig) -> QtGui.QImage:
    """Render a gorgeous 1080x1440 (3:4 Xiaohongshu/WeChat share) Daily Focus & Rice Report PNG."""
    W, H = 1080, 1440
    img = QtGui.QImage(W, H, QtGui.QImage.Format_RGB32)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)

    # 1. Deep sapphire ocean gradient backdrop
    bg = QtGui.QLinearGradient(0, 0, W, H)
    bg.setColorAt(0.0, QtGui.QColor(8, 18, 44))
    bg.setColorAt(0.5, QtGui.QColor(18, 42, 92))
    bg.setColorAt(1.0, QtGui.QColor(9, 22, 52))
    p.fillRect(0, 0, W, H, bg)

    # Soft glowing spotlight orbs
    for cx, cy, r, col in [
        (W * 0.28, 360, 340, QtGui.QColor(84, 182, 255, 86)),
        (W * 0.78, 520, 290, QtGui.QColor(115, 165, 255, 58)),
    ]:
        rg = QtGui.QRadialGradient(cx, cy, r)
        rg.setColorAt(0.0, col)
        rg.setColorAt(1.0, QtGui.QColor(0, 0, 0, 0))
        p.setBrush(rg)
        p.setPen(QtCore.Qt.NoPen)
        p.drawEllipse(QtCore.QPointF(cx, cy), r, r)

    for i in range(18):
        sx = (i * 193 + 55) % W
        sy = (i * 127 + 40) % (H - 180)
        _draw_star4(p, sx, sy, 4.5 + (i % 3) * 2.2, QtGui.QColor(255, 228, 145, 130))

    # 2. Header pill + Title
    hdr_pill = QtCore.QRectF(230, 52, 620, 48)
    p.setBrush(QtGui.QColor(20, 48, 102, 236))
    p.setPen(QtGui.QPen(QtGui.QColor(246, 214, 130, 220), 2.0))
    p.drawRoundedRect(hdr_pill, 24, 24)
    p.setFont(QtGui.QFont("Microsoft YaHei UI", 17, QtGui.QFont.Bold))
    p.setPen(QtGui.QColor(255, 234, 162))
    p.drawText(hdr_pill, QtCore.Qt.AlignCenter, f"🐳 鲸鲸桌宠 · 今日摸鱼 & 吃米日报 · {stats.date}")

    p.setFont(QtGui.QFont("Microsoft YaHei UI", 46, QtGui.QFont.Black))
    p.setPen(QtGui.QColor(255, 255, 255))
    p.drawText(QtCore.QRectF(50, 114, W - 100, 74), QtCore.Qt.AlignCenter, f"{config.user_nickname}的今日桌面战报")

    # 3. Hero Card: 鲸鲸 Sprite + Grade Stamp + Affinity
    grade, grade_title, sprite_name, verdict = stats.grade_and_verdict(mind)
    hero_card = QtCore.QRectF(56, 204, W - 112, 340)
    p.setBrush(QtGui.QColor(13, 28, 62, 220))
    p.setPen(QtGui.QPen(QtGui.QColor(138, 210, 255, 180), 2.0))
    p.drawRoundedRect(hero_card, 26, 26)

    sp_path = SPRITES_DIR / f"{sprite_name}.png"
    if not sp_path.exists():
        sp_path = SPRITES_DIR / "idle_happy.png"
    pm = QtGui.QPixmap(str(sp_path))
    if not pm.isNull():
        p.drawPixmap(QtCore.QRectF(88, 212, 320, 320), pm, QtCore.QRectF(pm.rect()))

    # Glowing Golden Grade Stamp on right half of hero card
    stamp_cx, stamp_cy = 720, 338
    sg = QtGui.QRadialGradient(stamp_cx, stamp_cy, 108)
    sg.setColorAt(0.0, QtGui.QColor(255, 224, 128, 120))
    sg.setColorAt(1.0, QtGui.QColor(255, 224, 128, 0))
    p.setBrush(sg)
    p.setPen(QtCore.Qt.NoPen)
    p.drawEllipse(QtCore.QPointF(stamp_cx, stamp_cy), 108, 108)

    p.setBrush(QtGui.QColor(20, 44, 92, 235))
    p.setPen(QtGui.QPen(QtGui.QColor(255, 224, 130), 4.0))
    p.drawEllipse(QtCore.QPointF(stamp_cx, stamp_cy), 82, 82)
    p.setFont(QtGui.QFont("Microsoft YaHei UI", 36 if len(grade) <= 2 else 25, QtGui.QFont.Black))
    p.setPen(QtGui.QColor(255, 236, 162))
    p.drawText(QtCore.QRectF(stamp_cx - 82, stamp_cy - 44, 164, 88), QtCore.Qt.AlignCenter, grade)

    p.setFont(QtGui.QFont("Microsoft YaHei UI", 24, QtGui.QFont.Black))
    p.setPen(QtGui.QColor(255, 255, 255))
    p.drawText(QtCore.QRectF(440, 434, 550, 44), QtCore.Qt.AlignCenter, f"今日称号：{grade_title}")

    p.setFont(QtGui.QFont("Microsoft YaHei UI", 13.5, QtGui.QFont.DemiBold))
    p.setPen(QtGui.QColor(152, 220, 255))
    p.drawText(
        QtCore.QRectF(418, 482, 588, 36),
        QtCore.Qt.AlignCenter,
        f"💕 羁绊：{mind.affinity_title()} ({int(mind.affinity)}/100) · 心情 {int(mind.mood)}",
    )

    # 4. Four Metric Cards (2x2)
    tok_today = stats.tokens_eaten or mind.total_tokens_eaten
    tok_s = f"{tok_today / 1000:.1f}k" if tok_today >= 1000 else str(tok_today)
    bowls_s = stats.rice_bowls if stats.rice_bowls > 0 else mind.rice_bowls_fed
    cards = [
        ("💻 专注搬砖时长", format_duration_cn(stats.focus_sec), "#66C8FF"),
        ("🐟 摸鱼冲浪时长", format_duration_cn(stats.slack_sec), "#FF9EB8"),
        ("🍚 白饭 & Token", f"{bowls_s} 碗 · {tok_s} t", "#FFE296"),
        ("🍅 番茄钟 / 拆图标", f"{stats.pomodoros_done} 个 · {stats.icons_pranked or mind.icons_pranked} 次", "#98F5C4"),
    ]
    for idx, (lbl, val, accent) in enumerate(cards):
        r, c = divmod(idx, 2)
        cr = QtCore.QRectF(56 + c * 494, 568 + r * 134, 474, 116)
        p.setBrush(QtGui.QColor(15, 34, 74, 228))
        p.setPen(QtGui.QPen(QtGui.QColor(accent), 2.0))
        p.drawRoundedRect(cr, 20, 20)
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 16, QtGui.QFont.Bold))
        p.setPen(QtGui.QColor(186, 222, 255))
        p.drawText(cr.adjusted(22, 16, -22, -62), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, lbl)
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 30, QtGui.QFont.Black))
        p.setPen(QtGui.QColor(accent))
        p.drawText(cr.adjusted(22, 52, -22, -12), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, val)

    # 5. Top Apps Bar Chart Card
    chart_card = QtCore.QRectF(56, 846, W - 112, 272)
    p.setBrush(QtGui.QColor(13, 28, 62, 220))
    p.setPen(QtGui.QPen(QtGui.QColor(126, 198, 255, 165), 1.8))
    p.drawRoundedRect(chart_card, 22, 22)
    p.setFont(QtGui.QFont("Microsoft YaHei UI", 18, QtGui.QFont.Bold))
    p.setPen(QtGui.QColor(255, 232, 158))
    p.drawText(chart_card.adjusted(26, 16, -26, -218), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, "📊 今日活跃窗口 TOP 榜（0 占用事件统计）")

    tops = stats.top_apps(4)
    if not tops:
        tops = [("鲸鲸桌面陪伴中", 60.0, "other")]
    max_sec = max(s for _, s, _ in tops) or 1.0
    for i, (aname, asec, acat) in enumerate(tops):
        ry = 910 + i * 48
        p.setFont(QtGui.QFont("Microsoft YaHei UI", 14, QtGui.QFont.DemiBold))
        p.setPen(QtGui.QColor(232, 245, 255))
        badge = "💻" if acat == "focus" else ("🐟" if acat == "slack" else "✨")
        p.drawText(QtCore.QRectF(82, ry, 272, 34), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, f"{badge} {aname[:18]}")

        bar_bg = QtCore.QRectF(362, ry + 8, 470, 18)
        p.setBrush(QtGui.QColor(255, 255, 255, 28))
        p.setPen(QtCore.Qt.NoPen)
        p.drawRoundedRect(bar_bg, 9, 9)

        ratio = max(0.06, min(1.0, asec / max_sec))
        bar_fg = QtCore.QRectF(362, ry + 8, 470 * ratio, 18)
        bg_c = QtGui.QLinearGradient(bar_fg.topLeft(), bar_fg.topRight())
        if acat == "focus":
            bg_c.setColorAt(0.0, QtGui.QColor(52, 134, 255))
            bg_c.setColorAt(1.0, QtGui.QColor(102, 224, 255))
        elif acat == "slack":
            bg_c.setColorAt(0.0, QtGui.QColor(235, 96, 154))
            bg_c.setColorAt(1.0, QtGui.QColor(255, 168, 198))
        else:
            bg_c.setColorAt(0.0, QtGui.QColor(110, 164, 238))
            bg_c.setColorAt(1.0, QtGui.QColor(178, 220, 255))
        p.setBrush(bg_c)
        p.drawRoundedRect(bar_fg, 9, 9)

        p.setPen(QtGui.QColor(205, 232, 255))
        p.drawText(QtCore.QRectF(846, ry, 148, 34), QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, format_duration_cn(asec))

    # 6. 鲸鲸 Witty Verdict Bubble
    v_card = QtCore.QRectF(56, 1140, W - 112, 196)
    p.setBrush(QtGui.QColor(18, 40, 86, 236))
    p.setPen(QtGui.QPen(QtGui.QColor(255, 224, 134, 215), 2.2))
    p.drawRoundedRect(v_card, 24, 24)
    p.setFont(QtGui.QFont("Microsoft YaHei UI", 16, QtGui.QFont.Bold))
    p.setPen(QtGui.QColor(255, 230, 148))
    p.drawText(v_card.adjusted(26, 16, -26, -142), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, "😈 鲸鲸今日毒舌评语 ✦")
    p.setFont(QtGui.QFont("Microsoft YaHei UI", 19, QtGui.QFont.DemiBold))
    p.setPen(QtGui.QColor(246, 251, 255))
    p.drawText(v_card.adjusted(26, 56, -26, -18), QtCore.Qt.TextWordWrap | QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop, verdict)

    # 7. Footer watermark
    p.setFont(QtGui.QFont("Microsoft YaHei UI", 14, QtGui.QFont.DemiBold))
    p.setPen(QtGui.QColor(148, 206, 255, 190))
    p.drawText(QtCore.QRectF(56, 1368, W - 112, 40), QtCore.Qt.AlignCenter, "🐳 Big-feiyu · DeepSeek 蓝色大肥鱼开源 AI 桌宠 · github.com/WenNinghan/Big-feiyu")

    p.end()
    return img


class DailyReportDialog(QtWidgets.QDialog):
    """Preview & 1-click Export/Copy dialog for 鲸鲸's 3:4 Shareable Daily Report."""

    def __init__(
        self,
        stats: DailyStats,
        mind: MindState,
        config: PetConfig,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.stats = stats
        self.setWindowTitle("🐳 鲸鲸 · 今日摸鱼 & 吃米日报")
        self.resize(520, 760)
        self.setStyleSheet(
            "QDialog { background:#0D1C3A; color:#ECF6FF; font-family:'Microsoft YaHei UI'; }"
            "QPushButton { background:rgba(36,84,170,0.88); color:#FFFFFF; border:1.4px solid #8CD6FF;"
            " border-radius:12px; padding:8px 16px; font-weight:bold; font-size:12.5px; }"
            "QPushButton:hover { background:#3B86FF; border-color:#FFE59A; }"
            "QLabel#HintLbl { color:#9AD6FF; font-size:11.5px; }"
        )

        self.poster_img = render_daily_report_poster(stats, mind, config)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(10)

        lbl_img = QtWidgets.QLabel()
        lbl_img.setAlignment(QtCore.Qt.AlignCenter)
        pm = QtGui.QPixmap.fromImage(self.poster_img).scaled(
            480, 640, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
        )
        lbl_img.setPixmap(pm)
        lay.addWidget(lbl_img, 1)

        self.lbl_hint = QtWidgets.QLabel("✨ 3:4 黄金比例高清图（1080×1440），可直接发小红书 / 朋友圈 / 群聊晒战报！")
        self.lbl_hint.setObjectName("HintLbl")
        self.lbl_hint.setAlignment(QtCore.Qt.AlignCenter)
        lay.addWidget(self.lbl_hint)

        btn_row = QtWidgets.QHBoxLayout()
        btn_save = QtWidgets.QPushButton("💾 保存分享图 PNG")
        btn_save.clicked.connect(self._save_png)
        btn_copy = QtWidgets.QPushButton("📋 复制到剪贴板")
        btn_copy.clicked.connect(self._copy_clip)
        btn_close = QtWidgets.QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_save, 1)
        btn_row.addWidget(btn_copy, 1)
        btn_row.addWidget(btn_close)
        lay.addLayout(btn_row)

    def _save_png(self) -> None:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        default_path = REPORTS_DIR / f"鲸鲸日报_{self.stats.date}.png"
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "保存今日摸鱼 & 吃米日报", str(default_path), "PNG 图片 (*.png)"
        )
        if path:
            self.poster_img.save(path, "PNG")
            self.lbl_hint.setText(f"✅ 已保存高清分享图：{path}")

    def _copy_clip(self) -> None:
        cb = QtWidgets.QApplication.clipboard()
        if cb is not None:
            cb.setImage(self.poster_img)
            self.lbl_hint.setText("✅ 已复制高清战报到剪贴板！去微信 / QQ / 小红书 Ctrl+V 直接粘贴~")
