r"""Safe Desktop Command & Reminder Executor for 鲸鲸 (JingJing).

Lets users ask 鲸鲸 to perform helpful Windows actions directly from chat:
- Open websites & web searches (Bilibili, GitHub, Bing, Baidu, DeepSeek, etc.)
- Launch installed apps & Windows tools (Calculator, Notepad, VS Code, Chrome, WeChat, Steam, Explorer...)
- Open folders (Desktop, Downloads, Documents, Pictures, Project directory, Drives...)
- Media & volume control (volume up/down, mute, play/pause, next/prev track)
- Set countdown reminders / Pomodoro timers (鲸鲸 pops out and notifies you when time is up!)
- Take clean screenshots saved inside `data/screenshots/`
- Search files on Desktop / Downloads / Documents
- Trigger pet actions (climb, hop, drag icon, lean, feed white rice, meme skit, restore icons, sleep)
- Safe user-confirmed shell execution for explicit terminal commands (NEVER runs arbitrary commands silently!)
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6 import QtCore, QtWidgets

from .config import DATA_DIR, PROJECT_ROOT

SCREENSHOT_DIR = DATA_DIR / "screenshots"

# Virtual key codes for Windows hardware media/volume control
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002

user32 = ctypes.windll.user32

SITE_SHORTCUTS: dict[str, str] = {
    "b站": "https://www.bilibili.com",
    "bilibili": "https://www.bilibili.com",
    "哔哩哔哩": "https://www.bilibili.com",
    "github": "https://github.com",
    "deepseek": "https://chat.deepseek.com",
    "知乎": "https://www.zhihu.com",
    "百度": "https://www.baidu.com",
    "必应": "https://www.bing.com",
    "bing": "https://www.bing.com",
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "小红书": "https://www.xiaohongshu.com",
    "鲸鱼娘": "https://treapgogo.github.io/deepseek-whale-girl/",
}

APP_ALIASES: dict[str, tuple[str, list[str]]] = {
    "计算器": ("calc.exe", []),
    "calculator": ("calc.exe", []),
    "calc": ("calc.exe", []),
    "记事本": ("notepad.exe", []),
    "notepad": ("notepad.exe", []),
    "画图": ("mspaint.exe", []),
    "任务管理器": ("taskmgr.exe", []),
    "taskmgr": ("taskmgr.exe", []),
    "资源管理器": ("explorer.exe", []),
    "文件管理器": ("explorer.exe", []),
    "设置": ("ms-settings:", []),
    "控制面板": ("control.exe", []),
    "cmd": ("cmd.exe", []),
    "终端": ("wt.exe", []),
    "terminal": ("wt.exe", []),
    "powershell": ("powershell.exe", []),
    "vscode": ("code", []),
    "vs code": ("code", []),
    "chrome": ("chrome", []),
    "谷歌浏览器": ("chrome", []),
    "edge": ("msedge", []),
}

FOLDER_ALIASES: dict[str, Path] = {
    "桌面": Path(os.path.expanduser("~")) / "Desktop",
    "desktop": Path(os.path.expanduser("~")) / "Desktop",
    "下载": Path(os.path.expanduser("~")) / "Downloads",
    "downloads": Path(os.path.expanduser("~")) / "Downloads",
    "文档": Path(os.path.expanduser("~")) / "Documents",
    "documents": Path(os.path.expanduser("~")) / "Documents",
    "图片": Path(os.path.expanduser("~")) / "Pictures",
    "pictures": Path(os.path.expanduser("~")) / "Pictures",
    "项目目录": PROJECT_ROOT,
    "截图": SCREENSHOT_DIR,
    "d盘": Path("D:\\"),
    "e盘": Path("E:\\"),
    "c盘": Path("C:\\"),
}


def _press_vk(vk: int, repeats: int = 1) -> None:
    for _ in range(max(1, min(10, repeats))):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def _find_shortcut_for_app(query: str) -> Optional[Path]:
    """Search Desktop and Start Menu shortcuts (.lnk) so installed apps like WeChat/Steam/QQ open reliably."""
    q = query.strip().lower()
    if not q:
        return None
    search_roots = [
        Path(os.path.expanduser("~")) / "Desktop",
        Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop",
        Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
    ]
    for root in search_roots:
        if not root.exists():
            continue
        try:
            for p in root.rglob("*.lnk"):
                if q in p.stem.lower():
                    return p
        except Exception:
            continue
    return None


class DesktopCommandExecutor:
    """Executes safe user-requested desktop commands & manages active reminder timers."""

    def __init__(
        self,
        parent_widget: QtWidgets.QWidget,
        on_reminder_fire: Callable[[str], None],
        on_pet_action: Callable[[str], None],
    ) -> None:
        self.parent_widget = parent_widget
        self.on_reminder_fire = on_reminder_fire
        self.on_pet_action = on_pet_action
        self._timers: list[QtCore.QTimer] = []

    def execute(self, tool_call: dict[str, Any]) -> tuple[bool, str]:
        """Run a structured tool_call from the LLM or local command parser.

        Returns (ok, short_status_note) shown cleanly alongside JingJing's persona reply.
        """
        if not isinstance(tool_call, dict):
            return False, ""
        name = str(tool_call.get("name", "")).strip().lower()
        args = tool_call.get("args") if isinstance(tool_call.get("args"), dict) else {}

        try:
            if name == "open_url":
                return self._open_url(str(args.get("url", "")))
            if name == "web_search":
                return self._web_search(str(args.get("query", "")), str(args.get("engine", "bing")))
            if name == "open_app":
                return self._open_app(str(args.get("app", "")))
            if name == "open_folder":
                return self._open_folder(str(args.get("target", "")))
            if name == "media_control":
                return self._media_control(str(args.get("action", "")), int(args.get("steps", 3)))
            if name == "set_reminder":
                mins = float(args.get("minutes", 5))
                msg = str(args.get("message", "时间到啦！"))
                return self._set_reminder(mins, msg)
            if name == "take_screenshot":
                return self._take_screenshot()
            if name == "find_files":
                return self._find_files(str(args.get("keyword", "")), str(args.get("scope", "desktop")))
            if name == "pet_action":
                act = str(args.get("action", "")).strip()
                if act:
                    self.on_pet_action(act)
                    return True, f"已执行动作：{act}"
            if name == "run_shell_confirm":
                return self._run_shell_with_confirm(str(args.get("command", "")))
        except Exception as exc:
            return False, f"执行指令遇到小插曲：{str(exc)[:80]}"
        return False, ""

    def _open_url(self, url: str) -> tuple[bool, str]:
        u = url.strip()
        if not u:
            return False, "网址为空"
        low = u.lower()
        if low in SITE_SHORTCUTS:
            u = SITE_SHORTCUTS[low]
        elif not low.startswith(("http://", "https://")):
            u = "https://" + u
        webbrowser.open(u)
        return True, f"已为你打开网页：{u}"

    def _web_search(self, query: str, engine: str = "bing") -> tuple[bool, str]:
        q = query.strip()
        if not q:
            return False, "搜索词为空"
        enc = urllib.parse.quote(q)
        eng = engine.strip().lower()
        if eng in ("bilibili", "b站", "哔哩哔哩"):
            url = f"https://search.bilibili.com/all?keyword={enc}"
        elif eng in ("baidu", "百度"):
            url = f"https://www.baidu.com/s?wd={enc}"
        elif eng in ("github",):
            url = f"https://github.com/search?q={enc}"
        else:
            url = f"https://www.bing.com/search?q={enc}"
        webbrowser.open(url)
        return True, f"已在浏览器搜索：{q}"

    def _open_app(self, app_name: str) -> tuple[bool, str]:
        raw = app_name.strip()
        if not raw:
            return False, "未指定应用名"
        low = raw.lower()
        if low in SITE_SHORTCUTS:
            return self._open_url(SITE_SHORTCUTS[low])

        if low in APP_ALIASES:
            exe, extra = APP_ALIASES[low]
            if exe.endswith(":"):
                os.startfile(exe)  # type: ignore[attr-defined]
            else:
                subprocess.Popen([exe, *extra], shell=True)
            return True, f"已为你打开：{raw}"

        # Search Desktop & Start Menu .lnk shortcuts for installed apps (微信 / QQ / Steam / Word / etc.)
        lnk = _find_shortcut_for_app(raw)
        if lnk is not None:
            os.startfile(str(lnk))  # type: ignore[attr-defined]
            return True, f"已为你启动：{lnk.stem}"

        return False, f"桌面和开始菜单里没找到「{raw}」，可以告诉我完整名字或路径哦~"

    def _open_folder(self, target: str) -> tuple[bool, str]:
        t = target.strip()
        low = t.lower()
        path = FOLDER_ALIASES.get(low)
        if path is None and t:
            p = Path(t)
            if p.exists():
                path = p
        if path is None:
            return False, f"找不到目录「{target}」"
        path.mkdir(parents=True, exist_ok=True) if path == SCREENSHOT_DIR else None
        if not path.exists():
            return False, f"目录不存在：{path}"
        os.startfile(str(path))  # type: ignore[attr-defined]
        return True, f"已打开文件夹：{path}"

    def _media_control(self, action: str, steps: int = 3) -> tuple[bool, str]:
        act = action.strip().lower()
        if act in ("volume_up", "up", "调大", "大声"):
            _press_vk(VK_VOLUME_UP, steps)
            return True, "已调大系统音量 🔊"
        if act in ("volume_down", "down", "调小", "小声"):
            _press_vk(VK_VOLUME_DOWN, steps)
            return True, "已调小系统音量 🔉"
        if act in ("mute", "静音", "取消静音"):
            _press_vk(VK_VOLUME_MUTE, 1)
            return True, "已切换静音状态 🔇"
        if act in ("play_pause", "play", "pause", "播放", "暂停"):
            _press_vk(VK_MEDIA_PLAY_PAUSE, 1)
            return True, "已切换媒体播放/暂停 ⏯"
        if act in ("next", "next_track", "下一首"):
            _press_vk(VK_MEDIA_NEXT_TRACK, 1)
            return True, "已切换下一首 ⏭"
        if act in ("prev", "prev_track", "上一首"):
            _press_vk(VK_MEDIA_PREV_TRACK, 1)
            return True, "已切换上一首 ⏮"
        return False, f"未知媒体操作：{action}"

    def _set_reminder(self, minutes: float, message: str) -> tuple[bool, str]:
        mins = max(0.08, min(480.0, float(minutes)))
        ms = int(round(mins * 60 * 1000))
        timer = QtCore.QTimer(self.parent_widget)
        timer.setSingleShot(True)

        def _fire() -> None:
            if timer in self._timers:
                self._timers.remove(timer)
            self.on_reminder_fire(message)

        timer.timeout.connect(_fire)
        timer.start(ms)
        self._timers.append(timer)
        label = f"{int(mins * 60)} 秒" if mins < 1 else f"{mins:g} 分钟"
        return True, f"⏰ 定时提醒已设好：{label}后提醒「{message}」"

    def _take_screenshot(self) -> tuple[bool, str]:
        from PIL import ImageGrab

        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"jingjing_shot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        out = SCREENSHOT_DIR / fname
        img = ImageGrab.grab(all_screens=False)
        img.save(str(out), "PNG")
        return True, f"📸 截图已保存到：{out}"

    def _find_files(self, keyword: str, scope: str = "desktop") -> tuple[bool, str]:
        kw = keyword.strip().lower()
        if not kw:
            return False, "没有告诉我要搜什么文件名关键词哦"
        base = FOLDER_ALIASES.get(scope.lower(), Path(os.path.expanduser("~")) / "Desktop")
        if not base.exists():
            base = Path(os.path.expanduser("~")) / "Desktop"
        matches: list[str] = []
        try:
            for p in base.iterdir():
                if kw in p.name.lower():
                    matches.append(p.name)
                if len(matches) >= 8:
                    break
        except Exception:
            pass
        if not matches:
            return True, f"在 {base.name} 里没找到带「{keyword}」的文件~"
        return True, f"找到 {len(matches)} 个匹配文件：" + "、".join(matches)

    def _run_shell_with_confirm(self, command: str) -> tuple[bool, str]:
        cmd = command.strip()
        if not cmd:
            return False, "命令为空"
        reply = QtWidgets.QMessageBox.question(
            self.parent_widget,
            "鲸鲸安全确认 ✦",
            f"鲸鲸准备帮你执行以下终端命令，确认放行吗？\n\n{cmd}",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if reply != QtWidgets.QMessageBox.Yes:
            return False, "已取消执行该命令"
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=0x08000000,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        short = out[:240] + ("…" if len(out) > 240 else "")
        return proc.returncode == 0, f"命令输出：{short}" if short else "命令执行完成！"


def parse_local_command(text: str) -> Optional[dict[str, Any]]:
    """Fast deterministic fallback command parser (works even in offline mode)."""
    import re

    t = text.strip()
    low = t.lower()

    # Pomodoro focus sessions: "开个25分钟番茄钟" / "番茄钟30分钟" / "专注40分钟"
    m_pomo = re.search(r"(?:(?:番茄钟?|专注)\s*(\d+)\s*(?:分钟|分)|(\d+)\s*(?:分钟|分)的?\s*(?:番茄钟?|专注))", t)
    if m_pomo:
        mins = max(1, min(180, int(m_pomo.group(1) or m_pomo.group(2))))
        return {"name": "pet_action", "args": {"action": f"pomodoro:{mins}"}}
    if any(k in t for k in ("番茄钟", "开个番茄", "开始专注", "专注模式计时")):
        return {"name": "pet_action", "args": {"action": "start_pomodoro"}}

    # On-demand screen vision peek / daily report / clipboard assistant
    if any(k in t for k in ("看看我屏幕", "偷看屏幕", "看看屏幕", "看看这个报错", "帮我看看这是啥", "看一眼屏幕")):
        return {"name": "pet_action", "args": {"action": "peek_screen"}}
    if any(k in t for k in ("今日日报", "摸鱼日报", "吃米日报", "今日战报", "今日总结")):
        return {"name": "pet_action", "args": {"action": "daily_report"}}
    if any(k in t for k in ("看看剪贴板", "翻译剪贴板", "解释剪贴板", "问剪贴板", "帮我看剪贴板")):
        return {"name": "pet_action", "args": {"action": "ask_clipboard"}}

    # Reminders: "10分钟后提醒我喝水" / "30秒后叫我"
    m_rem = re.search(r"(\d+(?:\.\d+)?)\s*(分钟|分|小时|秒)[后以]?(?:提醒我?|叫我|喊我)?(.*)", t)
    if m_rem:
        val = float(m_rem.group(1))
        unit = m_rem.group(2)
        mins = val / 60.0 if unit == "秒" else (val * 60.0 if unit == "小时" else val)
        msg = m_rem.group(3).strip(" ，。！!~") or "时间到啦，别摸鱼啦！"
        return {"name": "set_reminder", "args": {"minutes": mins, "message": msg}}

    if any(k in t for k in ("截屏", "截图", "截个图", "截张图", "截下屏", "截个屏")):
        return {"name": "take_screenshot", "args": {}}

    if any(k in t for k in ("静音",)):
        return {"name": "media_control", "args": {"action": "mute"}}
    if any(k in t for k in ("音量调大", "声音大点", "调大音量")):
        return {"name": "media_control", "args": {"action": "volume_up", "steps": 4}}
    if any(k in t for k in ("音量调小", "声音小点", "调小音量")):
        return {"name": "media_control", "args": {"action": "volume_down", "steps": 4}}
    if any(k in t for k in ("下一首", "切歌")):
        return {"name": "media_control", "args": {"action": "next_track"}}
    if any(k in t for k in ("暂停音乐", "播放音乐", "暂停播放")):
        return {"name": "media_control", "args": {"action": "play_pause"}}

    # Web search
    m_sch = re.search(r"(?:在|用)?(b站|哔哩哔哩|百度|必应|github)?(?:帮我)?(?:搜一下|搜索|查一下|搜)\s*(.+)", low)
    if m_sch and len(m_sch.group(2).strip()) >= 2:
        return {
            "name": "web_search",
            "args": {"engine": m_sch.group(1) or "bing", "query": m_sch.group(2).strip(" ？?！!")},
        }

    # Open site / folder / app
    m_open = re.search(r"(?:帮我)?打开\s*(.+)", t)
    if m_open:
        target = m_open.group(1).strip(" 。！!~吧呀啦")
        if target.lower() in SITE_SHORTCUTS or "." in target:
            return {"name": "open_url", "args": {"url": target}}
        if target.lower() in FOLDER_ALIASES or (":\\" in target):
            return {"name": "open_folder", "args": {"target": target}}
        return {"name": "open_app", "args": {"app": target}}

    # Multi-monitor cross-screen movement (checked BEFORE dock_bl/dock_br!)
    if any(k in t for k in ("去主屏", "回主屏", "去1号屏", "回1号屏", "去一号屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen:0"}}
    if any(k in t for k in ("去2号屏", "去二号屏", "爬去2号屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen:1"}}
    if any(k in t for k in ("去3号屏", "去三号屏", "爬去3号屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen:2"}}
    if any(k in t for k in ("去上屏", "去上面屏", "去上面的屏", "爬去上屏", "爬到上面屏幕", "去上方屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen:dir:up"}}
    if any(k in t for k in ("去下屏", "去下面屏", "去下面的屏", "去下方屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen:dir:down"}}
    if any(k in t for k in ("去右屏", "去右边屏", "去右边的屏", "去右侧屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen:dir:right"}}
    if any(k in t for k in ("去左屏", "去左边屏", "去左边的屏", "去左侧屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen:dir:left"}}
    if any(k in t for k in ("去副屏", "爬去副屏", "换个屏", "去另一个屏", "跨屏", "跨显示器", "去旁边屏")):
        return {"name": "pet_action", "args": {"action": "cross_screen"}}

    # Heavy-work comfort modes & gentle audio quick intents
    if any(k in t for k in ("穿透模式", "鼠标穿透", "防误触", "别挡我")):
        return {"name": "pet_action", "args": {"action": "toggle_click_through"}}
    if any(k in t for k in ("躲猫猫", "贴边避让", "自动避让")):
        return {"name": "pet_action", "args": {"action": "toggle_auto_dodge"}}
    if any(k in t for k in ("太吵了", "小声点", "轻声模式", "声音太大", "轻柔音量")):
        return {"name": "pet_action", "args": {"action": "volume_soft"}}
    if any(k in t for k in ("语音静音", "闭麦模式")):
        return {"name": "pet_action", "args": {"action": "volume_mute"}}

    # Pet positioning, autonomy & quiet mode commands (covers colloquial phrasing like 跑去左边玩去 / 滚去右下方趴着玩)
    if any(k in t for k in ("左下", "左下方", "左下角", "左边角落", "去左边", "跑去左边", "左边玩", "左边坐", "左面")):
        return {"name": "pet_action", "args": {"action": "dock_bl"}}
    if any(k in t for k in ("右下", "右下方", "右下角", "右边角落", "去右边", "跑去右边", "右边玩", "右边坐", "右面")):
        return {"name": "pet_action", "args": {"action": "dock_br"}}
    if any(k in t for k in ("自己玩", "自己去玩", "自由活动", "随便玩", "去玩吧", "撒欢")):
        return {"name": "pet_action", "args": {"action": "free_play"}}
    if any(k in t for k in ("闭嘴", "安静", "别说话", "话太多", "吵死了", "专注模式", "别打扰", "少说话")):
        return {"name": "pet_action", "args": {"action": "quiet_mode"}}
    if any(k in t for k in ("可以说话", "解除安静", "恢复说话", "多说点")):
        return {"name": "pet_action", "args": {"action": "talk_more"}}
    if any(k in t for k in ("趴着睡", "去睡觉", "打盹", "睡觉去", "抱尾巴睡")):
        return {"name": "pet_action", "args": {"action": "sleep"}}
    if any(k in t for k in ("归位图标", "放回图标", "把图标放回去")):
        return {"name": "pet_action", "args": {"action": "restore_icons"}}
    if any(k in t for k in ("去爬图标", "爬一下图标", "去攀岩", "爬上去")):
        return {"name": "pet_action", "args": {"action": "climb_icon"}}
    if any(k in t for k in ("去跳房子", "踩图标", "跳图标")):
        return {"name": "pet_action", "args": {"action": "hop_icons"}}
    if any(k in t for k in ("去拖图标", "拖个图标", "偷拖图标")):
        return {"name": "pet_action", "args": {"action": "drag_icon"}}
    if any(k in t for k in ("喂白饭", "喂你吃白饭", "给你白饭", "给你吃白饭", "赏你白饭", "来碗白饭")):
        return {"name": "pet_action", "args": {"action": "feed_rice"}}

    return None
