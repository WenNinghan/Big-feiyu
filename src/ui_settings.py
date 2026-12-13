"""Deep-sea themed Settings Dialog for JingJing Desktop Pet."""
from __future__ import annotations

import os
import threading

from PySide6 import QtCore, QtGui, QtWidgets

from .config import DEFAULT_PERSONA_PROMPT, MindState, PROVIDER_PRESETS, PetConfig
from .llm_brain import JingJingBrain


DIALOG_STYLE = """
QDialog {
    background: #0E1D3C;
    color: #ECF6FF;
    font-family: "Microsoft YaHei UI";
    font-size: 12.5px;
}
QLabel {
    color: #E2F2FF;
    background: transparent;
}
QWidget {
    color: #ECF6FF;
}
QTabWidget::pane {
    border: 1px solid rgba(145, 205, 255, 0.35);
    border-radius: 10px;
    background: rgba(16, 35, 72, 0.9);
    padding: 8px;
}
QTabBar::tab {
    background: rgba(255, 255, 255, 0.06);
    color: #AED6F8;
    padding: 7px 14px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    margin-right: 4px;
}
QTabBar::tab:selected {
    background: #2C6BE6;
    color: #FFFFFF;
    font-weight: bold;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    background: #09152E;
    color: #FFFFFF;
    border: 1px solid rgba(135, 198, 255, 0.42);
    border-radius: 8px;
    padding: 6px 9px;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border-color: #77CEFF;
}
QCheckBox { color: #E2F2FF; spacing: 8px; }
QPushButton {
    background: rgba(88, 165, 255, 0.22);
    color: #EEF7FF;
    border: 1px solid rgba(150, 212, 255, 0.48);
    border-radius: 9px;
    padding: 7px 14px;
}
QPushButton:hover { background: rgba(96, 178, 255, 0.4); }
QPushButton#PrimaryBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2B6AE6, stop:1 #45B1FF);
    border: 1px solid #BCE8FF;
    font-weight: bold;
}
"""

VOICE_CHOICES = [
    ("晓伊（元气可爱女生 · 推荐）", "zh-CN-XiaoyiNeural"),
    ("晓晓（温柔清脆女生）", "zh-CN-XiaoxiaoNeural"),
    ("晓北（活泼俏皮东北腔）", "zh-CN-liaoning-XiaobeiNeural"),
    ("晓涵（沉静知性女生）", "zh-CN-XiaohanNeural"),
]

HOTKEY_CHOICES = [
    ("Alt + J（默认）", ["Alt"], "J"),
    ("Alt + Space", ["Alt"], "SPACE"),
    ("Ctrl + Shift + J", ["Ctrl", "Shift"], "J"),
    ("Ctrl + Alt + J", ["Ctrl", "Alt"], "J"),
    ("F8", [], "F8"),
]

BEHAVIOR_MODE_CHOICES = [
    ("🎮 自由活动（按舒适节奏自己逛、防重复）", "FREE_PLAY"),
    ("↙ 乖乖坐左下角（不乱跑、不挡屏幕）", "DOCK_BL"),
    ("↘ 乖乖坐右下角（黄金挂机位）", "DOCK_BR"),
    ("🤫 专注安静陪伴（乖乖待着、不主动打扰）", "FOCUS_QUIET"),
]

CHATTINESS_CHOICES = [
    ("0 · 绝对安静（仅你找她时回复，绝不主动冒泡）", 0),
    ("1 · 适中舒适（推荐：干活不打扰，偶尔吐槽）", 1),
    ("2 · 活泼爱聊（定时冒泡斗嘴、切应用吐槽）", 2),
    ("3 · 塔菲附体·超级话痨（高频主动挑事斗嘴）", 3),
]

ACTIVITY_CHOICES = [
    ("0 · 佛系挂机（安静坐着眨眼发呆为主）", 0),
    ("1 · 轻松悠闲（推荐：间隔舒服，绝不鬼畜重复）", 1),
    ("2 · 精力满格（爱满桌面跑跳攀岩整活）", 2),
]


API_FORMAT_CHOICES = [
    ("OpenAI 兼容 (/chat/completions)", "openai"),
    ("Anthropic Messages (/v1/messages)", "anthropic"),
]


class SettingsDialog(QtWidgets.QDialog):
    """Configure LLM provider, API format, model list, persona, voice, global hotkey, and autonomy."""

    settings_saved = QtCore.Signal()
    _test_result_sig = QtCore.Signal(bool, str)
    _models_result_sig = QtCore.Signal(bool, list, str)

    def __init__(
        self,
        config: PetConfig,
        mind: MindState,
        brain: JingJingBrain,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.mind = mind
        self.brain = brain
        self.setWindowTitle("鲸鲸桌宠 · 设置中心 ✦")
        self.resize(560, 600)
        self.setStyleSheet(DIALOG_STYLE)
        self._test_result_sig.connect(self._on_test_result)
        self._models_result_sig.connect(self._on_models_result)
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(10)

        tabs = QtWidgets.QTabWidget()
        lay.addWidget(tabs, 1)

        # ---- Tab 1: LLM Model ----
        t_llm = QtWidgets.QWidget()
        f1 = QtWidgets.QFormLayout(t_llm)
        f1.setSpacing(10)

        self.cb_provider = QtWidgets.QComboBox()
        self.cb_provider.addItems(list(PROVIDER_PRESETS.keys()))
        idx = self.cb_provider.findText(self.config.provider)
        if idx >= 0:
            self.cb_provider.setCurrentIndex(idx)
        self.cb_provider.currentTextChanged.connect(self._on_provider_changed)

        self.cb_api_format = QtWidgets.QComboBox()
        fmt_sel = 0
        for i, (lbl, val) in enumerate(API_FORMAT_CHOICES):
            self.cb_api_format.addItem(lbl, val)
            if val == getattr(self.config, "api_format", "openai"):
                fmt_sel = i
        self.cb_api_format.setCurrentIndex(fmt_sel)

        self.ed_base_url = QtWidgets.QLineEdit(self.config.api_base_url)
        self.ed_api_key = QtWidgets.QLineEdit(self.config.api_key)
        self.ed_api_key.setEchoMode(QtWidgets.QLineEdit.Password)
        env_hint = ""
        if os.environ.get("DEEPSEEK_API_KEY"):
            env_hint = "（留空将自动使用系统环境变量 DEEPSEEK_API_KEY）"
        elif os.environ.get("ANTHROPIC_API_KEY"):
            env_hint = "（留空将自动使用系统环境变量 ANTHROPIC_API_KEY）"
        elif os.environ.get("OPENAI_API_KEY"):
            env_hint = "（留空将自动使用系统环境变量 OPENAI_API_KEY）"
        self.ed_api_key.setPlaceholderText(f"输入 API Key {env_hint}")

        # Editable model dropdown + 1-click live model fetcher!
        self.cb_model = QtWidgets.QComboBox()
        self.cb_model.setEditable(True)
        model_pool: list[str] = []
        for m in [self.config.model, *(getattr(self.config, "saved_models", []) or [])]:
            ms = str(m).strip()
            if ms and ms not in model_pool:
                model_pool.append(ms)
        self.cb_model.addItems(model_pool)
        self.cb_model.setCurrentText(self.config.model)

        self.btn_fetch_models = QtWidgets.QPushButton("🔄 拉取模型")
        self.btn_fetch_models.setToolTip("从当前 API Base URL 自动获取所有可用模型列表供下拉切换")
        self.btn_fetch_models.clicked.connect(self._run_fetch_models)
        model_row = QtWidgets.QHBoxLayout()
        model_row.addWidget(self.cb_model, 1)
        model_row.addWidget(self.btn_fetch_models)

        self.sp_temp = QtWidgets.QDoubleSpinBox()
        self.sp_temp.setRange(0.1, 1.5)
        self.sp_temp.setSingleStep(0.05)
        self.sp_temp.setValue(self.config.temperature)

        self.btn_test = QtWidgets.QPushButton("✨ 测试模型连接")
        self.btn_test.clicked.connect(self._run_test)
        self.lbl_test_status = QtWidgets.QLabel(
            "✦ 已配置密钥，可直接测试连接或随时下拉切换模型！" if self.config.effective_api_key() else "未填写 Key 时将自动使用本地离线人设"
        )
        self.lbl_test_status.setWordWrap(True)
        self.lbl_test_status.setStyleSheet("color:#9CD6FF; font-size:11.5px;")

        f1.addRow("模型平台预设：", self.cb_provider)
        f1.addRow("接口协议格式：", self.cb_api_format)
        f1.addRow("API Base URL：", self.ed_base_url)
        f1.addRow("API Key：", self.ed_api_key)
        f1.addRow("模型名称：", model_row)
        f1.addRow("温度 (活泼度)：", self.sp_temp)
        f1.addRow("", self.btn_test)
        f1.addRow("", self.lbl_test_status)
        tabs.addTab(t_llm, "🧠 大模型大脑")

        # ---- Tab 2: Interaction & Appearance ----
        t_ui = QtWidgets.QWidget()
        f2 = QtWidgets.QFormLayout(t_ui)
        f2.setSpacing(10)

        self.sl_scale = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.sl_scale.setRange(70, 150)
        self.sl_scale.setValue(int(round(self.config.pet_scale * 100)))
        self.lbl_scale_val = QtWidgets.QLabel(f"{self.sl_scale.value()}%")
        self.sl_scale.valueChanged.connect(lambda v: self.lbl_scale_val.setText(f"{v}%"))
        sc_box = QtWidgets.QHBoxLayout()
        sc_box.addWidget(self.sl_scale, 1)
        sc_box.addWidget(self.lbl_scale_val)

        self.cb_hotkey = QtWidgets.QComboBox()
        cur_hk = (tuple(self.config.hotkey_modifiers), self.config.hotkey_key.upper())
        hk_sel = 0
        for i, (label, mods, key) in enumerate(HOTKEY_CHOICES):
            self.cb_hotkey.addItem(label, (mods, key))
            if (tuple(mods), key) == cur_hk:
                hk_sel = i
        self.cb_hotkey.setCurrentIndex(hk_sel)

        self.chk_top = QtWidgets.QCheckBox("始终置顶显示在所有窗口上方")
        self.chk_top.setChecked(self.config.always_on_top)

        self.cb_mode = QtWidgets.QComboBox()
        m_sel = 0
        for i, (label, val) in enumerate(BEHAVIOR_MODE_CHOICES):
            self.cb_mode.addItem(label, val)
            if val == self.config.behavior_mode:
                m_sel = i
        self.cb_mode.setCurrentIndex(m_sel)

        self.cb_chat = QtWidgets.QComboBox()
        c_sel = 1
        for i, (label, val) in enumerate(CHATTINESS_CHOICES):
            self.cb_chat.addItem(label, val)
            if val == int(self.config.chattiness):
                c_sel = i
        self.cb_chat.setCurrentIndex(c_sel)

        self.cb_act = QtWidgets.QComboBox()
        a_sel = 1
        for i, (label, val) in enumerate(ACTIVITY_CHOICES):
            self.cb_act.addItem(label, val)
            if val == int(self.config.activity_level):
                a_sel = i
        self.cb_act.setCurrentIndex(a_sel)

        self.chk_auto = QtWidgets.QCheckBox("开启自主思维循环（按上方话痨程度决定是否主动冒泡）")
        self.chk_auto.setChecked(self.config.autonomy_enabled)

        self.sp_interval = QtWidgets.QSpinBox()
        self.sp_interval.setRange(30, 900)
        self.sp_interval.setSuffix(" 秒")
        self.sp_interval.setValue(self.config.thought_interval_sec)

        self.chk_icon = QtWidgets.QCheckBox("开启实时场景感知（桌面互动真实可见图标，打开应用自动识别界面控件互动）")
        self.chk_icon.setChecked(self.config.icon_interaction_enabled)

        self.chk_drag_icon = QtWidgets.QCheckBox("允许鲸鲸原生拖动真实桌面图标移动/弹跳（需关闭桌面「自动排列图标」）")
        self.chk_drag_icon.setChecked(self.config.allow_real_icon_drag)

        self.chk_restore_icon = QtWidgets.QCheckBox("拖完图标玩耍后，自动鬼鬼祟祟放回原位（推荐开启）")
        self.chk_restore_icon.setChecked(self.config.auto_restore_dragged_icon)

        self.chk_perch = QtWidgets.QCheckBox("允许把打开的应用窗口当攀岩墙爬上去坐着监工")
        self.chk_perch.setChecked(self.config.window_perch_enabled)

        self.chk_app_react = QtWidgets.QCheckBox("切换/打开新应用时自动识别界面并主动互动（0占用事件驱动）")
        self.chk_app_react.setChecked(self.config.react_on_app_switch)

        self.chk_autostart = QtWidgets.QCheckBox("开机自动启动鲸鲸桌宠（注册当前用户启动项）")
        self.chk_autostart.setChecked(self._read_autostart_reg())

        self.chk_follow = QtWidgets.QCheckBox("开启追逐鼠标玩耍模式")
        self.chk_follow.setChecked(self.config.mouse_follow_enabled)

        self.chk_fs_hide = QtWidgets.QCheckBox("全屏游戏 / 观影 / PPT 演示时自动隐身防打扰（退出后自动回来）")
        self.chk_fs_hide.setChecked(getattr(self.config, "fullscreen_autohide", True))

        self.chk_multi_mon = QtWidgets.QCheckBox("多显示器跨屏巡逻与攀爬（支持拖去任意副屏、沿边框跨屏爬走）")
        self.chk_multi_mon.setChecked(getattr(self.config, "multi_monitor_enabled", True))

        self.chk_auto_dodge = QtWidgets.QCheckBox("工作防遮挡·自动躲猫猫（鼠标靠近休息中的鲸鲸时半透明贴边避让）")
        self.chk_auto_dodge.setChecked(getattr(self.config, "auto_dodge_enabled", False))

        self.chk_silent_gaze = QtWidgets.QCheckBox("静默眼神朝向跟随（安静坐着时偷偷转头看你的鼠标，零打扰）")
        self.chk_silent_gaze.setChecked(getattr(self.config, "silent_gaze_enabled", True))

        self.chk_sfx = QtWidgets.QCheckBox("开启轻量化二次元交互音效（摸头叮铃 / 喂白饭 / 跳房子 Duang~）")
        self.chk_sfx.setChecked(getattr(self.config, "sfx_enabled", True))

        self.chk_vpack = QtWidgets.QCheckBox("开启大肥鱼原声语音包（0 显存占用，带防刷屏冷却与独立音量控制）")
        self.chk_vpack.setChecked(getattr(self.config, "voice_pack_enabled", True))

        self.sl_voice_vol = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.sl_voice_vol.setRange(0, 100)
        self.sl_voice_vol.setValue(int(round(float(getattr(self.config, "voice_volume", 0.35)) * 100)))
        self.lbl_voice_vol = QtWidgets.QLabel(f"{self.sl_voice_vol.value()}%")
        self.sl_voice_vol.valueChanged.connect(lambda v: self.lbl_voice_vol.setText(f"{v}%"))
        vvol_box = QtWidgets.QHBoxLayout()
        vvol_box.addWidget(self.sl_voice_vol, 1)
        vvol_box.addWidget(self.lbl_voice_vol)

        self.sl_sfx_vol = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.sl_sfx_vol.setRange(0, 100)
        self.sl_sfx_vol.setValue(int(round(float(getattr(self.config, "sfx_volume", 0.45)) * 100)))
        self.lbl_sfx_vol = QtWidgets.QLabel(f"{self.sl_sfx_vol.value()}%")
        self.sl_sfx_vol.valueChanged.connect(lambda v: self.lbl_sfx_vol.setText(f"{v}%"))
        svol_box = QtWidgets.QHBoxLayout()
        svol_box.addWidget(self.sl_sfx_vol, 1)
        svol_box.addWidget(self.lbl_sfx_vol)

        self.sp_voice_cd = QtWidgets.QSpinBox()
        self.sp_voice_cd.setRange(0, 60)
        self.sp_voice_cd.setSuffix(" 秒")
        self.sp_voice_cd.setValue(int(round(float(getattr(self.config, "voice_cooldown_sec", 12.0)))))

        self.chk_night_quiet = QtWidgets.QCheckBox("深夜护耳轻声（23:00–07:00 自动再柔化音量，熬夜绝不炸耳）")
        self.chk_night_quiet.setChecked(getattr(self.config, "night_quiet_enabled", True))

        self.chk_voice = QtWidgets.QCheckBox("开启在线 Edge-TTS 语音朗读（默认关闭，推荐改用大肥鱼原声包）")
        self.chk_voice.setChecked(self.config.voice_enabled)

        self.cb_voice = QtWidgets.QComboBox()
        v_sel = 0
        for i, (label, vid) in enumerate(VOICE_CHOICES):
            self.cb_voice.addItem(label, vid)
            if vid == self.config.voice_name:
                v_sel = i
        self.cb_voice.setCurrentIndex(v_sel)

        f2.addRow("桌宠体型大小：", sc_box)
        f2.addRow("全局唤醒热键：", self.cb_hotkey)
        f2.addRow("停靠/活动模式：", self.cb_mode)
        f2.addRow("话痨程度调节：", self.cb_chat)
        f2.addRow("活泼度/动作频率：", self.cb_act)
        f2.addRow("", self.chk_top)
        f2.addRow("", self.chk_auto)
        f2.addRow("自主思考间隔：", self.sp_interval)
        f2.addRow("", self.chk_icon)
        f2.addRow("", self.chk_drag_icon)
        f2.addRow("", self.chk_restore_icon)
        f2.addRow("", self.chk_perch)
        f2.addRow("", self.chk_app_react)
        f2.addRow("", self.chk_autostart)
        f2.addRow("", self.chk_follow)
        f2.addRow("", self.chk_fs_hide)
        f2.addRow("", self.chk_multi_mon)
        f2.addRow("", self.chk_auto_dodge)
        f2.addRow("", self.chk_silent_gaze)
        f2.addRow("", self.chk_sfx)
        f2.addRow("", self.chk_vpack)
        f2.addRow("语音包音量：", vvol_box)
        f2.addRow("交互音效音量：", svol_box)
        f2.addRow("语音防刷屏冷却：", self.sp_voice_cd)
        f2.addRow("", self.chk_night_quiet)
        f2.addRow("", self.chk_voice)
        f2.addRow("在线声线：", self.cb_voice)

        sc_ui = QtWidgets.QScrollArea()
        sc_ui.setWidgetResizable(True)
        sc_ui.setFrameShape(QtWidgets.QFrame.NoFrame)
        sc_ui.setStyleSheet("QScrollArea { background: transparent; }")
        sc_ui.setWidget(t_ui)
        tabs.addTab(sc_ui, "✨ 互动与音效")

        # ---- Tab 3: Persona & Memory ----
        t_per = QtWidgets.QWidget()
        v3 = QtWidgets.QVBoxLayout(t_per)
        v3.setSpacing(8)

        nick_row = QtWidgets.QHBoxLayout()
        nick_row.addWidget(QtWidgets.QLabel("鲸鲸对你的称呼："))
        self.ed_nick = QtWidgets.QLineEdit(self.config.user_nickname)
        nick_row.addWidget(self.ed_nick, 1)
        v3.addLayout(nick_row)

        v3.addWidget(QtWidgets.QLabel("鲸鲸人格设定（System Prompt）："))
        self.ed_persona = QtWidgets.QPlainTextEdit(self.config.persona_prompt)
        v3.addWidget(self.ed_persona, 1)

        btn_row3 = QtWidgets.QHBoxLayout()
        btn_reset_p = QtWidgets.QPushButton("恢复默认鲸鲸人设")
        btn_reset_p.clicked.connect(lambda: self.ed_persona.setPlainText(DEFAULT_PERSONA_PROMPT))
        btn_clear_mem = QtWidgets.QPushButton("清空对话记录")
        btn_clear_mem.clicked.connect(self._clear_history)
        btn_row3.addWidget(btn_reset_p)
        btn_row3.addWidget(btn_clear_mem)
        btn_row3.addStretch(1)
        v3.addLayout(btn_row3)
        tabs.addTab(t_per, "🎀 人设与记忆")

        # ---- Footer ----
        foot = QtWidgets.QHBoxLayout()
        foot.addStretch(1)
        btn_cancel = QtWidgets.QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QtWidgets.QPushButton("保存并应用 ✦")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save)
        foot.addWidget(btn_cancel)
        foot.addWidget(btn_save)
        lay.addLayout(foot)

    def _on_provider_changed(self, provider: str) -> None:
        preset = PROVIDER_PRESETS.get(provider)
        if preset:
            self.ed_base_url.setText(preset["base_url"])
            self.cb_model.setCurrentText(preset["model"])
            fmt = preset.get("api_format", "openai")
            for i in range(self.cb_api_format.count()):
                if self.cb_api_format.itemData(i) == fmt:
                    self.cb_api_format.setCurrentIndex(i)
                    break

    def _apply_form_to_config(self) -> None:
        self.config.provider = self.cb_provider.currentText()
        self.config.api_format = str(self.cb_api_format.currentData() or "openai")
        self.config.api_base_url = self.ed_base_url.text().strip()
        self.config.api_key = self.ed_api_key.text().strip()
        self.config.model = self.cb_model.currentText().strip()
        items = [self.cb_model.itemText(i).strip() for i in range(self.cb_model.count()) if self.cb_model.itemText(i).strip()]
        if self.config.model and self.config.model not in items:
            items.insert(0, self.config.model)
        self.config.saved_models = items[:40]
        self.config.temperature = float(self.sp_temp.value())
        self.config.pet_scale = self.sl_scale.value() / 100.0
        mods, key = self.cb_hotkey.currentData()
        self.config.hotkey_modifiers = list(mods)
        self.config.hotkey_key = str(key)
        self.config.always_on_top = self.chk_top.isChecked()
        self.config.behavior_mode = str(self.cb_mode.currentData())
        self.config.chattiness = int(self.cb_chat.currentData())
        self.config.activity_level = int(self.cb_act.currentData())
        self.config.autonomy_enabled = self.chk_auto.isChecked()
        self.config.thought_interval_sec = int(self.sp_interval.value())
        self.config.icon_interaction_enabled = self.chk_icon.isChecked()
        self.config.allow_real_icon_drag = self.chk_drag_icon.isChecked()
        self.config.auto_restore_dragged_icon = self.chk_restore_icon.isChecked()
        self.config.window_perch_enabled = self.chk_perch.isChecked()
        self.config.react_on_app_switch = self.chk_app_react.isChecked()
        self.config.auto_start_windows = self.chk_autostart.isChecked()
        self._apply_autostart_reg(self.config.auto_start_windows)
        self.config.mouse_follow_enabled = self.chk_follow.isChecked()
        self.config.fullscreen_autohide = self.chk_fs_hide.isChecked()
        self.config.multi_monitor_enabled = self.chk_multi_mon.isChecked()
        self.config.auto_dodge_enabled = self.chk_auto_dodge.isChecked()
        self.config.silent_gaze_enabled = self.chk_silent_gaze.isChecked()
        self.config.sfx_enabled = self.chk_sfx.isChecked()
        self.config.voice_pack_enabled = self.chk_vpack.isChecked()
        self.config.voice_volume = round(self.sl_voice_vol.value() / 100.0, 2)
        self.config.sfx_volume = round(self.sl_sfx_vol.value() / 100.0, 2)
        self.config.voice_cooldown_sec = float(self.sp_voice_cd.value())
        self.config.night_quiet_enabled = self.chk_night_quiet.isChecked()
        self.config.voice_enabled = self.chk_voice.isChecked()
        self.config.voice_name = str(self.cb_voice.currentData())
        self.config.user_nickname = self.ed_nick.text().strip() or "主人"
        self.config.persona_prompt = self.ed_persona.toPlainText().strip() or DEFAULT_PERSONA_PROMPT

    def _run_fetch_models(self) -> None:
        self._apply_form_to_config()
        self.btn_fetch_models.setEnabled(False)
        self.lbl_test_status.setStyleSheet("color:#9CD6FF; font-size:11.5px;")
        self.lbl_test_status.setText("正在拉取当前中转站可用模型列表…")

        def _worker() -> None:
            ok, models, msg = self.brain.fetch_available_models()
            self._models_result_sig.emit(ok, models, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_models_result(self, ok: bool, models: list, msg: str) -> None:
        self.btn_fetch_models.setEnabled(True)
        color = "#86F5B8" if ok else "#FF9AA2"
        self.lbl_test_status.setStyleSheet(f"color:{color}; font-size:11.5px;")
        self.lbl_test_status.setText(msg)
        if ok and models:
            cur = self.cb_model.currentText().strip()
            self.cb_model.clear()
            self.cb_model.addItems(models)
            if cur in models:
                self.cb_model.setCurrentText(cur)
            elif cur:
                self.cb_model.insertItem(0, cur)
                self.cb_model.setCurrentIndex(0)

    def _run_test(self) -> None:
        self._apply_form_to_config()
        self.btn_test.setEnabled(False)
        self.lbl_test_status.setText("正在呼叫鲸鲸的大脑…")

        def _worker() -> None:
            ok, msg = self.brain.test_connection()
            self._test_result_sig.emit(ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_test_result(self, ok: bool, msg: str) -> None:
        self.btn_test.setEnabled(True)
        color = "#86F5B8" if ok else "#FF9AA2"
        self.lbl_test_status.setStyleSheet(f"color:{color}; font-size:11.5px;")
        self.lbl_test_status.setText(msg)

    def _clear_history(self) -> None:
        self.mind.chat_history.clear()
        self.mind.save()
        QtWidgets.QMessageBox.information(self, "已清空", "鲸鲸已经把旧聊天记录悄悄收进贝壳里啦~")

    def _read_autostart_reg(self) -> bool:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ) as k:
                winreg.QueryValueEx(k, "JingJingPet")
                return True
        except Exception:
            return False

    def _apply_autostart_reg(self, enable: bool) -> None:
        try:
            import sys
            import winreg
            from pathlib import Path
            from .config import IS_FROZEN, PROJECT_ROOT
            exe = Path(sys.executable).resolve() if IS_FROZEN else (PROJECT_ROOT / "鲸鲸桌宠.exe")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
                if enable and exe.exists():
                    winreg.SetValueEx(k, "JingJingPet", 0, winreg.REG_SZ, f'"{exe}"')
                else:
                    try:
                        winreg.DeleteValue(k, "JingJingPet")
                    except FileNotFoundError:
                        pass
        except Exception:
            pass

    def _save(self) -> None:
        self._apply_form_to_config()
        self.config.save()
        self.settings_saved.emit()
        self.accept()
