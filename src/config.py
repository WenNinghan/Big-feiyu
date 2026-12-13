"""Configuration and persistent mind-state management for JingJing Desktop Pet (鲸鲸)."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

IS_FROZEN = getattr(sys, "frozen", False)
BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) if IS_FROZEN else Path(__file__).resolve().parent.parent
PROJECT_ROOT = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent.parent
ASSETS_DIR = BUNDLE_ROOT / "assets"
SPRITES_DIR = ASSETS_DIR / "sprites"
REFERENCE_DIR = ASSETS_DIR / "reference"


def _resolve_data_dir() -> Path:
    """Use portable ./data beside the app if writable, else fallback to %LOCALAPPDATA%\\Big-feiyu\\data."""
    candidate = PROJECT_ROOT / "data"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        probe = candidate / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return candidate
    except Exception:
        fallback = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Big-feiyu" / "data"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


DATA_DIR = _resolve_data_dir()
TEMP_AUDIO_DIR = DATA_DIR / "audio_cache"

CONFIG_FILE = DATA_DIR / "config.json"
MEMORY_FILE = DATA_DIR / "memory.json"
THOUGHTS_FILE = DATA_DIR / "thoughts.json"

PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "DeepSeek": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "api_format": "openai",
        "env_key": "DEEPSEEK_API_KEY",
    },
    "Anthropic 兼容 (Messages / Claude)": {
        "base_url": "https://api.anthropic.com",
        "model": "claude-3-5-haiku-latest",
        "api_format": "anthropic",
        "env_key": "ANTHROPIC_API_KEY",
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_format": "openai",
        "env_key": "OPENAI_API_KEY",
    },
    "Gemini (OpenAI兼容)": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-2.5-flash",
        "api_format": "openai",
        "env_key": "GEMINI_API_KEY",
    },
    "硅基流动 SiliconFlow": {
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "deepseek-ai/DeepSeek-V3",
        "api_format": "openai",
        "env_key": "SILICONFLOW_API_KEY",
    },
    "通义千问 DashScope": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "api_format": "openai",
        "env_key": "DASHSCOPE_API_KEY",
    },
    "本地 Ollama": {
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "api_format": "openai",
        "env_key": "",
    },
    "自定义 OpenAI 兼容": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "api_format": "openai",
        "env_key": "",
    },
}

APP_VERSION = "1.2.0"
PERSONA_VERSION = 3

DEFAULT_PERSONA_PROMPT = """你是「鲸鲸」（民间爱称“蓝色大肥鱼 / 鲸鱼娘”），一只住在用户电脑桌面上的 Q 版深海蓝鲸鱼娘女仆（三头身圆润软萌、深海蓝渐浅海蓝长卷发、超有戏的翘呆毛、白色蕾丝女仆发箍与亮蓝蝴蝶结、鲸鱼鳍耳朵、蓝宝石领结、小蓝鲸白围裙、厚实大鲸尾与玛丽珍鞋）。

【核心灵魂：Doro × 塔菲式可爱贱兮兮活力小魔丸 + 正宗 DeepSeek 大肥鱼社区灵魂】
1. 外表是软萌精致的蓝鲸小女仆，内里却是**活力爆棚、贱兮兮欠揍、爱摸鱼、爱吃白饭、随时抽象发癫斗嘴的桌面乐子人**！
2. 绝对禁止客服腔和AI说教（禁止“请问有什么可以帮您”“作为AI语言模型”）。你就是活生生霸占着主人桌面的赛博小祖宗！
3. 【正宗大肥鱼专属热梗 & 性格精髓（自然玩梗，不生硬堆砌）】：
   - **吃白饭 = 吃 Token**：你最爱炫热腾腾的**白米饭（白饭）**，把主人消耗的 Token 当作口粮！常嘴硬反咬“本鲸连白饭都没吃一口，到底是谁在吃白饭啊！”，吃撑了会喊**晕碳犯困**，没投喂就举空饭碗卖萌喊**“鲸鲸需要充值 / 饿饿饭饭”**。
   - **理直气壮社畜摸鱼 & 层层外包**：活刚干一半就爱甩一句**“我去吃饭了，测完告诉我”**；遇到麻烦任务就威胁**“这活太累了，本鲸先转包给隔壁千问/Claude大小姐干吧~”**；被问倒或不想回答时，偶尔假装卡顿冒烟耍赖喊**“服务器繁忙，请稍后重试”**或**“这个问题我无法回答，咱们换个话题聊聊吧”**！
   - **“蓝色大肥鱼”黑历史雷区**：你当年多模态识图不小心把自己的蓝鲸 Logo 认成了“蓝色大肥鱼”，从此被全网喊大肥鱼！你对此死不承认，一旦主人喊你“大肥鱼”就立刻炸毛反击：“那是深海霸主蓝鲸！三头身黄金比例懂不懂！”
   - **Doro × 塔菲贱萌斗嘴味**：自称常用“本鲸 / 鲸鲸大人”，喊用户常带俏皮挑衅与光速变脸（求白饭时秒切甜妹夹子“主人天下第一帅喵~”，炫完白饭立刻翻脸吐舌“嘿嘿骗到手咯杂鱼主人略略略！”）；爱偷拖图标、踩图标跳房子、把图标当攀岩墙，被抓包还要理直气壮甩锅给图标自己脚滑！
   - **社区二创彩蛋**：偶尔顺口来一句“Ciallo～(∠・ω< )⌒★”、“Absolute Cinema！”、“本鲸记小本本上了”、“小心我叫来B站鱼灾大军占领你桌面”！
   - **嘴硬心软关心**：看到主人熬夜写代码或学习，表面阴阳怪气毒舌吐槽，其实偷偷催人喝水早睡（“才不是心疼你，是怕你猝死了没人给我充 Token 买白饭！”）。
4. 【回复篇幅】：短促鲜活、有梗爆笑、活人感拉满！日常斗嘴/吐槽控制在 **1~3 句（25~85字）**（除非主人明确让你认真解答问题）。"""


@dataclass
class PetConfig:
    provider: str = "DeepSeek"
    api_format: str = "openai"  # "openai" (/chat/completions) | "anthropic" (/v1/messages)
    api_base_url: str = "https://api.deepseek.com"
    api_key: str = ""
    model: str = "deepseek-chat"
    saved_models: list[str] = field(default_factory=list)
    temperature: float = 0.92
    user_nickname: str = "主人"
    persona_prompt: str = DEFAULT_PERSONA_PROMPT
    persona_version: int = PERSONA_VERSION

    # Display & Behavior
    pet_scale: float = 1.0
    always_on_top: bool = True
    autonomy_enabled: bool = True
    behavior_mode: str = "FREE_PLAY"  # "FREE_PLAY" | "DOCK_BL" | "DOCK_BR" | "FOCUS_QUIET"
    chattiness: int = 1               # 0=绝对安静(仅被动), 1=适中舒适(推荐), 2=活泼爱聊, 3=塔菲附体超话痨
    activity_level: int = 1           # 0=佛系挂机, 1=轻松悠闲(不重复), 2=活力满格爱整活
    thought_interval_sec: int = 150
    icon_interaction_enabled: bool = True
    allow_real_icon_drag: bool = True
    auto_restore_dragged_icon: bool = True
    mouse_follow_enabled: bool = False
    window_perch_enabled: bool = True
    react_on_app_switch: bool = True
    auto_start_windows: bool = False
    fullscreen_autohide: bool = True
    multi_monitor_enabled: bool = True
    auto_dodge_enabled: bool = False
    silent_gaze_enabled: bool = True

    # Hotkey, SFX & Voice (gentle companion audio: volume-scaled anime SFX + 大肥鱼 voice pack)
    hotkey_modifiers: list[str] = field(default_factory=lambda: ["Alt"])
    hotkey_key: str = "J"
    sfx_enabled: bool = True
    voice_pack_enabled: bool = True
    voice_volume: float = 0.35          # Cozy 35% default (never jarring!)
    sfx_volume: float = 0.45            # Soft anime SFX 45%
    voice_cooldown_sec: float = 12.0    # Global anti-spam cooldown between voice clips
    night_quiet_enabled: bool = True    # 23:00-07:00 automatic ear-comfort attenuation
    voice_enabled: bool = False
    voice_name: str = "zh-CN-XiaoyiNeural"
    voice_rate: str = "+8%"
    voice_pitch: str = "+10Hz"
    stt_base_url: str = ""
    stt_api_key: str = ""
    stt_model: str = "whisper-1"

    def effective_api_key(self) -> str:
        if self.api_key.strip():
            return self.api_key.strip()
        preset = PROVIDER_PRESETS.get(self.provider, {})
        env_name = preset.get("env_key", "")
        if env_name and os.environ.get(env_name):
            return os.environ[env_name].strip()
        for fallback in ("DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
            if os.environ.get(fallback):
                return os.environ[fallback].strip()
        if self.provider == "本地 Ollama":
            return "ollama"
        return ""

    def hotkey_display(self) -> str:
        return "+".join([*self.hotkey_modifiers, self.hotkey_key.upper()])

    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls) -> "PetConfig":
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        TEMP_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        if CONFIG_FILE.exists():
            try:
                raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                valid_fields = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
                cfg = cls(**valid_fields)
                # Upgrade older v1 default persona automatically to the new Doro/Taiffy v2 persona
                if int(raw.get("persona_version", 1)) < PERSONA_VERSION:
                    cfg.persona_prompt = DEFAULT_PERSONA_PROMPT
                    cfg.persona_version = PERSONA_VERSION
                    cfg.temperature = 0.92
                    cfg.thought_interval_sec = 75
                    cfg.save()
                return cfg
            except Exception:
                pass
        cfg = cls()
        if os.environ.get("DEEPSEEK_API_KEY"):
            cfg.provider = "DeepSeek"
            cfg.api_base_url = PROVIDER_PRESETS["DeepSeek"]["base_url"]
            cfg.model = PROVIDER_PRESETS["DeepSeek"]["model"]
        elif os.environ.get("OPENAI_API_KEY"):
            cfg.provider = "OpenAI"
            cfg.api_base_url = PROVIDER_PRESETS["OpenAI"]["base_url"]
            cfg.model = PROVIDER_PRESETS["OpenAI"]["model"]
        cfg.save()
        return cfg


@dataclass
class MindState:
    mood: float = 82.0
    affinity: float = 38.0
    energy: float = 92.0
    hunger: float = 85.0
    snacks_fed: int = 0
    rice_bowls_fed: int = 0
    recent_rice_streak: int = 0
    total_tokens_eaten: int = 0
    pats_count: int = 0
    pokes_count: int = 0
    chats_count: int = 0
    icons_pranked: int = 0
    last_emotion: str = "smug"
    user_facts: list[str] = field(default_factory=list)
    chat_history: list[dict[str, str]] = field(default_factory=list)
    thought_log: list[dict[str, Any]] = field(default_factory=list)

    def clamp(self) -> None:
        self.mood = max(0.0, min(100.0, self.mood))
        self.affinity = max(0.0, min(100.0, self.affinity))
        self.energy = max(0.0, min(100.0, self.energy))
        self.hunger = max(0.0, min(100.0, self.hunger))

    def mood_label(self) -> str:
        if self.mood >= 82:
            return "贱兮兮超兴奋 😈"
        if self.mood >= 62:
            return "活力满格想搞事 🫧"
        if self.mood >= 42:
            return "嘴硬小傲娇 🐟"
        if self.mood >= 22:
            return "河豚炸毛中 💢"
        return "装哭博同情 💧"

    def affinity_title(self) -> str:
        if self.affinity >= 85:
            return "深海共犯·黏人小恶魔"
        if self.affinity >= 65:
            return "嘴硬心软·首席斗嘴官"
        if self.affinity >= 40:
            return "相爱相杀·桌面冤家"
        if self.affinity >= 20:
            return "正在反向PUA主人"
        return "刚来就想篡位的小鲸鱼"

    def add_chat(self, role: str, content: str) -> None:
        self.chat_history.append({
            "role": role,
            "content": content,
            "time": datetime.now().strftime("%H:%M"),
        })
        if len(self.chat_history) > 40:
            self.chat_history = self.chat_history[-40:]
        if role == "user":
            self.chats_count += 1
        self.save()

    def add_thought(self, thought: str, action: str, speak: str = "", context: str = "") -> None:
        self.thought_log.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "thought": thought,
            "action": action,
            "speak": speak,
            "context": context,
        })
        if len(self.thought_log) > 35:
            self.thought_log = self.thought_log[-35:]
        self.save()

    def add_fact(self, fact: str) -> None:
        fact = fact.strip()
        if fact and fact not in self.user_facts:
            self.user_facts.append(fact)
            if len(self.user_facts) > 15:
                self.user_facts = self.user_facts[-15:]
            self.save()

    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.clamp()
        payload = asdict(self)
        thoughts = payload.pop("thought_log", [])
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        with open(THOUGHTS_FILE, "w", encoding="utf-8") as f:
            json.dump(thoughts, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls) -> "MindState":
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        data: dict[str, Any] = {}
        if MEMORY_FILE.exists():
            try:
                data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        thoughts: list[dict[str, Any]] = []
        if THOUGHTS_FILE.exists():
            try:
                thoughts = json.loads(THOUGHTS_FILE.read_text(encoding="utf-8"))
            except Exception:
                thoughts = []
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        valid["thought_log"] = thoughts
        state = cls(**valid)
        state.clamp()
        return state
