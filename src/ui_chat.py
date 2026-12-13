"""Ocean-maid themed Floating Chat & Mind Stream Panel (triggered by Alt+J or clicking JingJing)."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from .config import MindState, PetConfig, SPRITES_DIR


CHAT_STYLESHEET = """
QFrame#RootCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(12, 25, 54, 244),
        stop:0.55 rgba(18, 39, 79, 242),
        stop:1 rgba(13, 30, 64, 245));
    border: 1.6px solid rgba(154, 214, 255, 0.72);
    border-radius: 18px;
}
QLabel#TitleLabel {
    color: #F2F8FF;
    font-family: "Microsoft YaHei UI";
    font-size: 14px;
    font-weight: bold;
}
QLabel#SubLabel {
    color: #9DD6FF;
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
}
QLabel#StatusBadge {
    color: #FFE49B;
    background: rgba(240, 200, 108, 0.14);
    border: 1px solid rgba(240, 200, 108, 0.45);
    border-radius: 9px;
    padding: 2px 8px;
    font-family: "Microsoft YaHei UI";
    font-size: 10px;
}
QPushButton.IconBtn {
    background: rgba(255, 255, 255, 0.08);
    color: #E6F4FF;
    border: 1px solid rgba(160, 216, 255, 0.25);
    border-radius: 10px;
    font-size: 13px;
    min-width: 28px;
    min-height: 28px;
    max-width: 28px;
    max-height: 28px;
}
QPushButton.IconBtn:hover {
    background: rgba(110, 185, 255, 0.28);
    border-color: rgba(180, 230, 255, 0.75);
}
QPushButton.TabBtn {
    background: rgba(255, 255, 255, 0.06);
    color: #B4D8F8;
    border: 1px solid rgba(150, 208, 255, 0.2);
    border-radius: 10px;
    padding: 5px 12px;
    font-family: "Microsoft YaHei UI";
    font-size: 11.5px;
    font-weight: bold;
}
QPushButton.TabBtn[active="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2B6CE6, stop:1 #44A8F8);
    color: #FFFFFF;
    border: 1px solid #B5E4FF;
}
QPushButton.ChipBtn {
    background: rgba(100, 175, 255, 0.14);
    color: #D9F0FF;
    border: 1px solid rgba(145, 208, 255, 0.35);
    border-radius: 11px;
    padding: 4px 9px;
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
}
QPushButton.ChipBtn:hover {
    background: rgba(100, 185, 255, 0.32);
    color: #FFFFFF;
    border-color: #BAE8FF;
}
QTextBrowser {
    background: rgba(7, 16, 36, 0.56);
    border: 1px solid rgba(140, 200, 255, 0.22);
    border-radius: 12px;
    padding: 8px;
    color: #EDF6FF;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}
QLineEdit#ChatInput {
    background: rgba(8, 19, 44, 0.85);
    color: #FFFFFF;
    border: 1.4px solid rgba(138, 205, 255, 0.45);
    border-radius: 12px;
    padding: 8px 12px;
    font-family: "Microsoft YaHei UI";
    font-size: 12.5px;
}
QLineEdit#ChatInput:focus {
    border: 1.6px solid #7BD1FF;
}
QPushButton#SendBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2C6AE6, stop:1 #49B4FF);
    color: #FFFFFF;
    border: 1px solid #BEE9FF;
    border-radius: 12px;
    padding: 7px 14px;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: bold;
}
QPushButton#SendBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #3B7BFF, stop:1 #65C4FF);
}
QPushButton#MicBtn {
    background: rgba(255, 255, 255, 0.09);
    color: #E2F4FF;
    border: 1.3px solid rgba(155, 215, 255, 0.4);
    border-radius: 12px;
    padding: 7px 10px;
    font-size: 13px;
}
QPushButton#MicBtn[recording="true"] {
    background: rgba(255, 86, 120, 0.85);
    border-color: #FFD0DC;
    color: #FFFFFF;
}
QProgressBar {
    background: rgba(255, 255, 255, 0.1);
    border: none;
    border-radius: 4px;
    height: 6px;
    text-align: center;
}
QProgressBar::chunk#MoodChunk { background: #64C8FF; border-radius: 4px; }
"""


class ChatPanelWindow(QtWidgets.QWidget):
    """Floating Deep-Sea Lace Chat & Mind Panel summoned with Alt+J or double-click."""

    send_message = QtCore.Signal(str)
    quick_action = QtCore.Signal(str)  # 'feed' | 'pat' | 'poke_icon' | 'tease_fat' | 'think_now'
    open_settings = QtCore.Signal()
    toggle_voice = QtCore.Signal()
    ptt_pressed = QtCore.Signal()
    ptt_released = QtCore.Signal()

    def __init__(self, config: PetConfig, mind: MindState) -> None:
        super().__init__(
            None,
            QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.Tool,
        )
        self.config = config
        self.mind = mind
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.resize(400, 520)
        self._drag_pos: QtCore.QPoint | None = None
        self._active_tab = "chat"
        self._streaming_text: str = ""
        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        self.setStyleSheet(CHAT_STYLESHEET)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        card = QtWidgets.QFrame()
        card.setObjectName("RootCard")
        outer.addWidget(card)

        # Drop shadow
        shadow = QtWidgets.QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 6)
        shadow.setColor(QtGui.QColor(4, 12, 32, 175))
        card.setGraphicsEffect(shadow)

        lay = QtWidgets.QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(9)

        # ---- Header ----
        hdr = QtWidgets.QHBoxLayout()
        hdr.setSpacing(10)

        av_lbl = QtWidgets.QLabel()
        av_path = SPRITES_DIR / "avatar.png"
        if av_path.exists():
            pm = QtGui.QPixmap(str(av_path)).scaled(
                46, 46, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
            )
            av_lbl.setPixmap(pm)
        av_lbl.setFixedSize(46, 46)
        hdr.addWidget(av_lbl)

        title_col = QtWidgets.QVBoxLayout()
        title_col.setSpacing(2)
        self.lbl_title = QtWidgets.QLabel("鲸鲸 · 深海蓝鲸女仆 ✦")
        self.lbl_title.setObjectName("TitleLabel")
        self.lbl_sub = QtWidgets.QLabel("元气满满 · 按 Alt+J 随时召唤")
        self.lbl_sub.setObjectName("SubLabel")
        title_col.addWidget(self.lbl_title)
        title_col.addWidget(self.lbl_sub)
        hdr.addLayout(title_col, 1)

        self.btn_voice = QtWidgets.QPushButton("🔊")
        self.btn_voice.setProperty("class", "IconBtn")
        self.btn_voice.setToolTip("开关语音播报")
        self.btn_voice.clicked.connect(self.toggle_voice.emit)

        btn_cfg = QtWidgets.QPushButton("⚙")
        btn_cfg.setProperty("class", "IconBtn")
        btn_cfg.setToolTip("模型、快捷键与外观设置")
        btn_cfg.clicked.connect(self.open_settings.emit)

        btn_close = QtWidgets.QPushButton("✕")
        btn_close.setProperty("class", "IconBtn")
        btn_close.setToolTip("收起面板 (Esc)")
        btn_close.clicked.connect(self.hide)

        hdr.addWidget(self.btn_voice)
        hdr.addWidget(btn_cfg)
        hdr.addWidget(btn_close)
        lay.addLayout(hdr)

        # ---- Status Bars (Mood / Affinity / Rice & Tokens + Model Badge) ----
        stats_row = QtWidgets.QHBoxLayout()
        stats_row.setSpacing(7)
        self.lbl_mood = QtWidgets.QLabel("心情 82")
        self.lbl_aff = QtWidgets.QLabel("好感 38")
        self.lbl_eng = QtWidgets.QLabel("🍚 0碗")
        for lb in (self.lbl_mood, self.lbl_aff, self.lbl_eng):
            lb.setStyleSheet("color:#C4E4FF; font-family:'Microsoft YaHei UI'; font-size:11px;")
        self.lbl_model = QtWidgets.QLabel("DeepSeek")
        self.lbl_model.setObjectName("StatusBadge")
        stats_row.addWidget(self.lbl_mood)
        stats_row.addWidget(self.lbl_aff)
        stats_row.addWidget(self.lbl_eng)
        stats_row.addStretch(1)
        stats_row.addWidget(self.lbl_model)
        lay.addLayout(stats_row)

        # ---- Tab Buttons ----
        tab_row = QtWidgets.QHBoxLayout()
        tab_row.setSpacing(8)
        self.btn_tab_chat = QtWidgets.QPushButton("💬 和鲸鲸斗嘴")
        self.btn_tab_chat.setProperty("class", "TabBtn")
        self.btn_tab_chat.clicked.connect(lambda: self._switch_tab("chat"))

        self.btn_tab_mind = QtWidgets.QPushButton("🧠 偷看她的内心想法")
        self.btn_tab_mind.setProperty("class", "TabBtn")
        self.btn_tab_mind.clicked.connect(lambda: self._switch_tab("mind"))

        tab_row.addWidget(self.btn_tab_chat, 1)
        tab_row.addWidget(self.btn_tab_mind, 1)
        lay.addLayout(tab_row)

        # ---- Content Browser ----
        self.browser = QtWidgets.QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        lay.addWidget(self.browser, 1)

        # ---- Quick Action Chips (3 tidy rows: core play, icon parkour, & AI efficiency superpower tools!) ----
        chips_grid = QtWidgets.QGridLayout()
        chips_grid.setSpacing(5)
        chip_defs = [
            ("🍚 喂白饭", "feed_rice"),
            ("🫧 摸摸头", "pat"),
            ("🎭 整活名梗", "meme_skit"),
            ("😈 喊大肥鱼", "tease_fat"),
            ("🛋 靠图标坐", "lean_icon"),
            ("🏃 偷拖图标", "drag_icon"),
            ("🦘 跳房子", "hop_icons"),
            ("🧗 图标攀岩", "climb_icon"),
            ("👀 偷看屏幕", "peek_screen"),
            ("📋 问剪贴板", "ask_clipboard"),
            ("🍅 番茄钟", "start_pomodoro"),
            ("📊 今日日报", "daily_report"),
        ]
        for idx, (label, act) in enumerate(chip_defs):
            b = QtWidgets.QPushButton(label)
            b.setProperty("class", "ChipBtn")
            b.clicked.connect(lambda _=False, a=act: self.quick_action.emit(a))
            chips_grid.addWidget(b, idx // 4, idx % 4)
        lay.addLayout(chips_grid)

        # ---- Input Row ----
        inp_row = QtWidgets.QHBoxLayout()
        inp_row.setSpacing(7)

        self.btn_mic = QtWidgets.QPushButton("🎙")
        self.btn_mic.setObjectName("MicBtn")
        self.btn_mic.setToolTip("按住说话，松开发送语音")
        self.btn_mic.pressed.connect(self._on_mic_down)
        self.btn_mic.released.connect(self._on_mic_up)

        self.edit = QtWidgets.QLineEdit()
        self.edit.setObjectName("ChatInput")
        self.edit.setPlaceholderText("跟鲸鲸说点什么，或者挑衅她斗嘴… (Enter 发送)")
        self.edit.returnPressed.connect(self._on_send)

        self.btn_send = QtWidgets.QPushButton("发送")
        self.btn_send.setObjectName("SendBtn")
        self.btn_send.clicked.connect(self._on_send)

        inp_row.addWidget(self.btn_mic)
        inp_row.addWidget(self.edit, 1)
        inp_row.addWidget(self.btn_send)
        lay.addLayout(inp_row)

        self._switch_tab("chat")

    def _switch_tab(self, tab: str) -> None:
        self._active_tab = tab
        self.btn_tab_chat.setProperty("active", tab == "chat")
        self.btn_tab_mind.setProperty("active", tab == "mind")
        self.btn_tab_chat.style().unpolish(self.btn_tab_chat)
        self.btn_tab_chat.style().polish(self.btn_tab_chat)
        self.btn_tab_mind.style().unpolish(self.btn_tab_mind)
        self.btn_tab_mind.style().polish(self.btn_tab_mind)
        self.refresh_content()

    def _on_send(self) -> None:
        text = self.edit.text().strip()
        if not text:
            return
        self.edit.clear()
        if self._active_tab != "chat":
            self._switch_tab("chat")
        self.send_message.emit(text)

    def _on_mic_down(self) -> None:
        self.btn_mic.setProperty("recording", True)
        self.btn_mic.style().unpolish(self.btn_mic)
        self.btn_mic.style().polish(self.btn_mic)
        self.edit.setPlaceholderText("正在聆听你的声音… 松开即可识别发送")
        self.ptt_pressed.emit()

    def _on_mic_up(self) -> None:
        self.btn_mic.setProperty("recording", False)
        self.btn_mic.style().unpolish(self.btn_mic)
        self.btn_mic.style().polish(self.btn_mic)
        self.edit.setPlaceholderText("跟鲸鲸说点什么，或者挑衅她斗嘴… (Enter 发送)")
        self.ptt_released.emit()

    def set_thinking(self, thinking: bool) -> None:
        self.btn_send.setEnabled(not thinking)
        self.btn_send.setText("思考…" if thinking else "发送")
        if not thinking:
            self._streaming_text = ""

    def set_streaming_preview(self, partial_text: str) -> None:
        """Render live SSE typewriter bubble inside the chat log as tokens arrive!"""
        self._streaming_text = partial_text.strip()
        if self._active_tab == "chat" and self.isVisible():
            self.refresh_content()

    def refresh_all(self) -> None:
        self.lbl_sub.setText(f"{self.mind.affinity_title()} · 快捷键 {self.config.hotkey_display()}")
        self.lbl_mood.setText(f"🫧 心情 {int(self.mind.mood)}")
        self.lbl_aff.setText(f"💕 好感 {int(self.mind.affinity)}")
        tok = self.mind.total_tokens_eaten
        tok_s = f"{tok / 1000:.1f}k" if tok >= 1000 else str(tok)
        self.lbl_eng.setText(f"🍚 {self.mind.rice_bowls_fed}碗·{tok_s}t")
        has_key = bool(self.config.effective_api_key())
        self.lbl_model.setText(f"✦ {self.config.model}" if has_key else "离线人设模式")
        vp = getattr(self.config, "voice_pack_enabled", True)
        vv = float(getattr(self.config, "voice_volume", 0.35))
        if (not vp) or vv <= 0.01:
            self.btn_voice.setText("🔇")
            self.btn_voice.setToolTip("语音已静音（点击开启轻柔语音包）")
        elif vv <= 0.50:
            self.btn_voice.setText("🔉")
            self.btn_voice.setToolTip(f"轻柔语音包已开启（{int(round(vv * 100))}% 音量，点击静音）")
        else:
            self.btn_voice.setText("🔊")
            self.btn_voice.setToolTip(f"语音包已开启（{int(round(vv * 100))}% 音量，点击静音）")
        self.refresh_content()

    def refresh_content(self) -> None:
        if self._active_tab == "chat":
            html_parts = [
                "<div style=\"font-family:'Microsoft YaHei UI';font-size:12.5px;color:#EEF7FF;\">"
            ]
            if not self.mind.chat_history:
                html_parts.append(
                    "<table width='100%' cellspacing='0' cellpadding='8' style='margin-bottom:8px;'>"
                    "<tr><td bgcolor='#193569' style='border:1px solid #6BB8F2;'>"
                    "<span style='font-size:10.5px;color:#FFE299;font-weight:bold;'>🫧 鲸鲸 ✦</span><br>"
                    f"<span style='color:#F0F8FF;line-height:145%;'>哼哼，终于肯来找本鲸鱼女仆说话啦？按 <b>{self.config.hotkey_display()}</b> "
                    "随时都能叫出我哦~ 敢乱喊我“大肥鱼”的话，小心我用尾巴拍你！</span>"
                    "</td></tr></table>"
                )
            else:
                for item in self.mind.chat_history[-24:]:
                    role = item.get("role", "user")
                    t = item.get("time", "")
                    body = (
                        item.get("content", "")
                        .replace("&", "&amp;")
                        .replace("<", "&lt;")
                        .replace(">", "&gt;")
                        .replace("\n", "<br>")
                    )
                    if role == "user":
                        html_parts.append(
                            "<table width='100%' cellspacing='0' cellpadding='0' style='margin-bottom:8px;'><tr>"
                            "<td width='14%'></td>"
                            "<td width='86%' bgcolor='#2555A8' style='padding:8px 10px;border:1px solid #67B4FF;'>"
                            f"<span style='font-size:10.5px;color:#BCE3FF;font-weight:bold;'>{self.config.user_nickname} · {t}</span><br>"
                            f"<span style='color:#FFFFFF;'>{body}</span>"
                            "</td></tr></table>"
                        )
                    else:
                        html_parts.append(
                            "<table width='100%' cellspacing='0' cellpadding='0' style='margin-bottom:8px;'><tr>"
                            "<td width='88%' bgcolor='#173264' style='padding:8px 10px;border:1px solid #64ADEC;'>"
                            f"<span style='font-size:10.5px;color:#FFE299;font-weight:bold;'>🫧 鲸鲸 ✦ · {t}</span><br>"
                            f"<span style='color:#F2F8FF;'>{body}</span>"
                            "</td><td width='12%'></td></tr></table>"
                        )
            if self._streaming_text:
                sbody = (
                    self._streaming_text
                    .replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                    .replace("\n", "<br>")
                )
                html_parts.append(
                    "<table width='100%' cellspacing='0' cellpadding='0' style='margin-bottom:8px;'><tr>"
                    "<td width='88%' bgcolor='#1A3A72' style='padding:8px 10px;border:1px solid #8CD6FF;'>"
                    "<span style='font-size:10.5px;color:#FFE299;font-weight:bold;'>🫧 鲸鲸 ✦ · 正在嘴炮…</span><br>"
                    f"<span style='color:#FFFFFF;'>{sbody} <span style='color:#8CE0FF;'>▌</span></span>"
                    "</td><td width='12%'></td></tr></table>"
                )
            html_parts.append("</div>")
            self.browser.setHtml("".join(html_parts))
        else:
            facts = self.mind.user_facts
            facts_html = (
                "".join(f"<li style='margin-bottom:3px;'>{f}</li>" for f in facts)
                if facts
                else "<li style='color:#8EB8DC'>多跟我聊聊天，我会悄悄记住你的喜好和习惯哦~</li>"
            )
            thoughts_html = []
            for th in reversed(self.mind.thought_log[-18:]):
                t = th.get("time", "")
                thought = th.get("thought", "")
                act = th.get("action", "")
                speak = th.get("speak", "")
                ctx = th.get("context", "")
                extra = f"<br><span style='color:#92DDFF;'>💬 开口说：{speak}</span>" if speak else ""
                ctx_s = f" · 观察：{ctx[:22]}" if ctx else ""
                thoughts_html.append(
                    "<table width='100%' cellspacing='0' cellpadding='8' style='margin-bottom:8px;'>"
                    "<tr><td bgcolor='#193566' style='border:1px solid #5AA3DF;'>"
                    f"<span style='font-size:10.5px;color:#FFE299;font-weight:bold;'>💭 {t} · 动作:{act}{ctx_s}</span><br>"
                    f"<span style='color:#EEF7FF;'>{thought}</span>{extra}"
                    "</td></tr></table>"
                )
            if not thoughts_html:
                thoughts_html.append(
                    "<div style='color:#95BFE2;padding:8px;'>鲸鲸正在熟悉你的桌面，点击下方「💭 自主思考」可立刻偷看她现在的脑内小剧场！</div>"
                )
            html = (
                "<div style=\"font-family:'Microsoft YaHei UI';font-size:12.5px;color:#EAF5FF;\">"
                "<div style='color:#FFE39A;font-weight:bold;margin-bottom:5px;'>✦ 鲸鲸悄悄记住关于你的事</div>"
                f"<ul style='margin:0 0 12px 18px;padding:0;'>{facts_html}</ul>"
                "<div style='color:#8CD6FF;font-weight:bold;margin-bottom:6px;'>🧠 最近的自主内心独白</div>"
                f"{''.join(thoughts_html)}</div>"
            )
            self.browser.setHtml(html)

        sb = self.browser.verticalScrollBar()
        sb.setValue(sb.maximum() if self._active_tab == "chat" else 0)

    def summon_near(self, pet_rect: QtCore.QRect, screen_geom: QtCore.QRect) -> None:
        w, h = self.width(), self.height()
        # Open to the left of JingJing if she's on the right half, else to her right
        if pet_rect.center().x() > screen_geom.center().x():
            x = pet_rect.left() - w - 12
        else:
            x = pet_rect.right() + 12
        y = pet_rect.bottom() - h + 10
        x = max(screen_geom.left() + 12, min(screen_geom.right() - w - 12, x))
        y = max(screen_geom.top() + 12, min(screen_geom.bottom() - h - 12, y))
        self.move(int(x), int(y))
        self.refresh_all()
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        if event.key() == QtCore.Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton and event.position().y() < 64:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._drag_pos is not None and event.buttons() & QtCore.Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        self._drag_pos = None
