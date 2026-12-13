"""LLM Brain + Autonomous Mind Loop + Doro/Taiffy-inspired Cheeky Gremlin Persona for 鲸鲸."""
from __future__ import annotations

import json
import random
import re
import threading
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any, Callable, Optional

from .config import MindState, PetConfig


EMOTION_STATES = {
    "happy", "smug", "pout", "shy", "think", "excited",
    "sleepy", "playful", "talk", "eat_rice", "beg_rice", "cinema", "busy",
}
AUTONOMOUS_ACTIONS = {
    "idle",
    "walk_random",
    "lean_icon",      # 倚靠图标坐下
    "drag_icon",      # 偷拖图标玩耍
    "hop_icons",      # 在图标上跳房子蹦迪
    "climb_icon",     # 把图标当攀岩墙爬上去
    "poke_icon",      # 凑近戳图标吐槽
    "sit",
    "sleep",
    "chase_mouse",
    "jump_cheer",
    "pout",
    "smug_tease",     # 贱兮兮吐舌主动挑衅斗嘴
}


def extract_streaming_reply(raw: str) -> str:
    """Incrementally extract the clean human-facing `"reply"` string from a partial JSON stream.

    - Never leaks raw JSON braces/keys to the user while tokens stream in!
    - Properly decodes JSON escapes (\\n, \\", \\\\, \\uXXXX) as they arrive.
    - If the model responds in plain text instead of JSON, streams it directly.
    """
    s = raw.lstrip()
    if s.startswith("```"):
        nl = s.find("\n")
        if nl == -1:
            return ""
        s = s[nl + 1 :].lstrip()
    if not s:
        return ""
    if not s.startswith("{"):
        return s.rstrip("`")

    m = re.search(r'"reply"\s*:\s*"', s)
    if not m:
        return ""

    i = m.end()
    n = len(s)
    out: list[str] = []
    while i < n:
        ch = s[i]
        if ch == '"':
            break
        if ch == "\\":
            if i + 1 >= n:
                break  # Incomplete escape at stream tail; wait for next chunk
            nxt = s[i + 1]
            if nxt == "n":
                out.append("\n")
                i += 2
            elif nxt == "t":
                out.append("\t")
                i += 2
            elif nxt == "r":
                i += 2
            elif nxt in ('"', "\\", "/"):
                out.append(nxt)
                i += 2
            elif nxt == "u":
                if i + 6 <= n:
                    try:
                        out.append(chr(int(s[i + 2 : i + 6], 16)))
                    except Exception:
                        pass
                    i += 6
                else:
                    break  # Wait for remaining hex digits
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _extract_json_block(text: str) -> Optional[dict[str, Any]]:
    text = text.strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


class JingJingBrain:
    """Connects 鲸鲸 to OpenAI-compatible LLMs + autonomous mischief & bickering engine."""

    def __init__(self, config: PetConfig, mind: MindState) -> None:
        self.config = config
        self.mind = mind
        self._busy_thought = False
        self._lock = threading.Lock()

    def _has_credentials(self) -> bool:
        return bool(self.config.effective_api_key()) or self.config.provider == "本地 Ollama"

    def _is_anthropic(self) -> bool:
        return str(getattr(self.config, "api_format", "openai")).strip().lower() == "anthropic"

    def _make_client(self):
        from openai import OpenAI

        api_key = self.config.effective_api_key()
        if not api_key:
            return None
        base_url = self.config.api_base_url.strip() or "https://api.deepseek.com"
        return OpenAI(api_key=api_key, base_url=base_url, timeout=30.0)

    def _anthropic_endpoint(self, suffix: str) -> str:
        base = (self.config.api_base_url.strip() or "https://api.anthropic.com").rstrip("/")
        if base.endswith("/v1/messages"):
            return base if suffix == "/v1/messages" else base[: -len("/v1/messages")] + suffix
        if base.endswith("/v1"):
            return base + (suffix[3:] if suffix.startswith("/v1") else suffix)
        return base + suffix

    def _anthropic_complete(
        self,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: Optional[float],
    ) -> tuple[str, int]:
        """Native Anthropic Messages API (/v1/messages) call with zero extra dependencies."""
        api_key = self.config.effective_api_key()
        if not api_key:
            raise RuntimeError("未配置 API Key")

        sys_parts: list[str] = []
        anth_msgs: list[dict[str, str]] = []
        for m in messages:
            role = m.get("role", "user")
            content = (m.get("content", "") or "").strip()
            if not content:
                continue
            if role == "system":
                sys_parts.append(content)
                continue
            arole = "assistant" if role == "assistant" else "user"
            # Anthropic Messages strictly requires alternating user/assistant turns
            if anth_msgs and anth_msgs[-1]["role"] == arole:
                anth_msgs[-1]["content"] += "\n" + content
            else:
                anth_msgs.append({"role": arole, "content": content})
        if not anth_msgs or anth_msgs[0]["role"] != "user":
            anth_msgs.insert(0, {"role": "user", "content": "你好"})

        payload: dict[str, Any] = {
            "model": self.config.model.strip(),
            "max_tokens": max(128, int(max_tokens)),
            "messages": anth_msgs,
        }
        if sys_parts:
            payload["system"] = "\n\n".join(sys_parts)
        if temperature is not None:
            payload["temperature"] = max(0.0, min(1.0, float(temperature)))

        url = self._anthropic_endpoint("/v1/messages")
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "User-Agent": "Big-feiyu-Desktop-Pet/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:260]
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

        blocks = data.get("content", [])
        texts: list[str] = []
        if isinstance(blocks, list):
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
                    texts.append(b["text"])
        elif isinstance(blocks, str):
            texts.append(blocks)

        usage = data.get("usage") or {}
        toks = int(usage.get("input_tokens", 0) or 0) + int(usage.get("output_tokens", 0) or 0)
        return "".join(texts).strip(), toks

    def _anthropic_stream_complete(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: Optional[float],
        on_delta: Optional[Callable[[str], None]] = None,
    ) -> tuple[str, int]:
        """True SSE streaming call for Anthropic Messages API (/v1/messages), supporting text & Vision blocks."""
        api_key = self.config.effective_api_key()
        if not api_key:
            raise RuntimeError("未配置 API Key")

        sys_parts: list[str] = []
        anth_msgs: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if role == "system":
                if isinstance(content, str) and content.strip():
                    sys_parts.append(content.strip())
                continue
            if isinstance(content, str) and not content.strip():
                continue
            arole = "assistant" if role == "assistant" else "user"
            if (
                anth_msgs
                and anth_msgs[-1]["role"] == arole
                and isinstance(anth_msgs[-1]["content"], str)
                and isinstance(content, str)
            ):
                anth_msgs[-1]["content"] += "\n" + content
            else:
                anth_msgs.append({"role": arole, "content": content})
        if not anth_msgs or anth_msgs[0]["role"] != "user":
            anth_msgs.insert(0, {"role": "user", "content": "你好"})

        payload: dict[str, Any] = {
            "model": self.config.model.strip(),
            "max_tokens": max(128, int(max_tokens)),
            "messages": anth_msgs,
            "stream": True,
        }
        if sys_parts:
            payload["system"] = "\n\n".join(sys_parts)
        if temperature is not None:
            payload["temperature"] = max(0.0, min(1.0, float(temperature)))

        url = self._anthropic_endpoint("/v1/messages")
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "User-Agent": "Big-feiyu-Desktop-Pet/1.1",
            },
            method="POST",
        )
        texts: list[str] = []
        in_toks = 0
        out_toks = 0
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        continue
                    try:
                        evt = json.loads(data_str)
                    except Exception:
                        continue
                    etype = evt.get("type", "")
                    if etype == "message_start":
                        u = (evt.get("message") or {}).get("usage") or {}
                        in_toks = int(u.get("input_tokens", 0) or 0)
                    elif etype == "content_block_delta":
                        delta = evt.get("delta") or {}
                        if delta.get("type") == "text_delta" and isinstance(delta.get("text"), str):
                            chunk = delta["text"]
                            texts.append(chunk)
                            if on_delta is not None:
                                on_delta(chunk)
                    elif etype == "message_delta":
                        u = evt.get("usage") or {}
                        if u.get("output_tokens"):
                            out_toks = int(u.get("output_tokens", 0) or 0)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:260]
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

        return "".join(texts).strip(), (in_toks + out_toks)

    def _chat_stream_complete(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int = 512,
        temperature: Optional[float] = None,
        on_delta: Optional[Callable[[str], None]] = None,
    ) -> tuple[str, int]:
        """Unified SSE streaming completion for both OpenAI and Anthropic protocols."""
        if self._is_anthropic():
            return self._anthropic_stream_complete(messages, max_tokens=max_tokens, temperature=temperature, on_delta=on_delta)

        client = self._make_client()
        if client is None:
            raise RuntimeError("未配置 API Key")
        is_reasoner = "reasoner" in self.config.model.lower() or "r1" in self.config.model.lower()
        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": max(1800, max_tokens) if is_reasoner else max_tokens,
            "stream": True,
        }
        if not is_reasoner and temperature is not None:
            kwargs["temperature"] = float(temperature)

        try:
            stream = client.chat.completions.create(**kwargs, stream_options={"include_usage": True})
        except Exception:
            stream = client.chat.completions.create(**kwargs)

        texts: list[str] = []
        toks = 0
        for chunk in stream:
            usage = getattr(chunk, "usage", None)
            if usage is not None and getattr(usage, "total_tokens", None):
                toks = int(usage.total_tokens)
            choices = getattr(chunk, "choices", None) or []
            if choices:
                delta = getattr(choices[0], "delta", None)
                piece = getattr(delta, "content", None) if delta is not None else None
                if isinstance(piece, str) and piece:
                    texts.append(piece)
                    if on_delta is not None:
                        on_delta(piece)
        return "".join(texts).strip(), toks

    def _chat_complete(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 512,
        temperature: Optional[float] = None,
    ) -> tuple[str, int]:
        """Unified LLM completion supporting both OpenAI Chat Completions and Anthropic Messages."""
        if self._is_anthropic():
            return self._anthropic_complete(messages, max_tokens=max_tokens, temperature=temperature)

        client = self._make_client()
        if client is None:
            raise RuntimeError("未配置 API Key")
        is_reasoner = "reasoner" in self.config.model.lower() or "r1" in self.config.model.lower()
        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": max(1800, max_tokens) if is_reasoner else max_tokens,
        }
        if not is_reasoner and temperature is not None:
            kwargs["temperature"] = float(temperature)
        resp = client.chat.completions.create(**kwargs)
        usage = getattr(resp, "usage", None)
        toks = int(getattr(usage, "total_tokens", 0) or 0) if usage is not None else 0
        raw = (resp.choices[0].message.content or "").strip()
        return raw, toks

    def fetch_available_models(self) -> tuple[bool, list[str], str]:
        """Fetch live model IDs from {base_url}/v1/models for 1-click dropdown switching."""
        api_key = self.config.effective_api_key()
        if not api_key and self.config.provider != "本地 Ollama":
            return False, [], "请先填写 API Key 再拉取模型列表。"
        base = (self.config.api_base_url.strip() or "https://api.deepseek.com").rstrip("/")
        if base.endswith("/v1/messages"):
            url = base[: -len("/messages")] + "/models"
        elif base.endswith("/v1"):
            url = base + "/models"
        else:
            url = base + "/v1/models"
        headers = {
            "User-Agent": "Big-feiyu-Desktop-Pet/1.0",
            "anthropic-version": "2023-06-01",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
            headers["x-api-key"] = api_key
        try:
            req = urllib.request.Request(url, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = sorted({
                str(item.get("id", "")).strip()
                for item in data.get("data", [])
                if isinstance(item, dict) and item.get("id")
            })
            if not models:
                return False, [], "接口返回成功，但模型列表为空（请手动输入模型名）。"
            return True, models, f"成功拉取 {len(models)} 个可用模型！可直接下拉切换~"
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:180]
            return False, [], f"拉取失败 (HTTP {exc.code})：{detail}"
        except Exception as exc:
            return False, [], f"拉取失败：{exc}"

    def _time_context(self) -> str:
        now = datetime.now()
        h = now.hour
        if 0 <= h < 5:
            period = "深夜凌晨（主人还在熬夜修仙！）"
        elif 5 <= h < 9:
            period = "大清早"
        elif 9 <= h < 12:
            period = "上午（适合监督主人有没有摸鱼）"
        elif 12 <= h < 14:
            period = "中午干饭摸鱼时间"
        elif 14 <= h < 18:
            period = "下午犯困摸鱼高发期"
        elif 18 <= h < 22:
            period = "晚间黄金娱乐/加班时段"
        else:
            period = "快半夜了"
        return f"{now.strftime('%Y-%m-%d %H:%M')}（{period}）"

    def _build_system_prompt(self, desktop_context: str = "") -> str:
        facts_str = "；".join(self.mind.user_facts) if self.mind.user_facts else "还在暗中收集主人的把柄"
        return (
            f"{self.config.persona_prompt}\n\n"
            f"【你当前的实时状态】\n"
            f"- 称呼对方：{self.config.user_nickname}\n"
            f"- 当前时间：{self._time_context()}\n"
            f"- 心情值：{int(self.mind.mood)}/100（{self.mind.mood_label()}）\n"
            f"- 好感度：{int(self.mind.affinity)}/100（{self.mind.affinity_title()}）\n"
            f"- 精力值：{int(self.mind.energy)}/100\n"
            f"- 饱腹值：{int(getattr(self.mind, 'hunger', 85))}/100\n"
            f"- 已炫白米饭：{self.mind.rice_bowls_fed} 碗（累计吞掉 {self.mind.total_tokens_eaten} Tokens 算力口粮）\n"
            f"- 已搞怪折腾过的桌面图标次数：{self.mind.icons_pranked}\n"
            f"- 记住的关于主人的事：{facts_str}\n"
            f"{f'- 桌面的实时现场：{desktop_context}' if desktop_context else ''}\n\n"
            "【你能帮主人执行的电脑指令（tool_call）】\n"
            "只有当主人明确要求你做某件事时才填写 tool_call，普通聊天斗嘴填 null：\n"
            '- open_url: {"url": "https://... 或 b站/github/deepseek/知乎"}\n'
            '- web_search: {"query": "搜索词", "engine": "bing|baidu|bilibili|github"}\n'
            '- open_app: {"app": "计算器|记事本|微信|QQ|Steam|VS Code|Chrome|资源管理器|任务管理器|设置等"}\n'
            '- open_folder: {"target": "桌面|下载|ai项目|工作目录|截图|D盘|G盘或绝对路径"}\n'
            '- media_control: {"action": "volume_up|volume_down|mute|play_pause|next_track|prev_track", "steps": 3}\n'
            '- set_reminder: {"minutes": 5, "message": "提醒内容"}\n'
            '- take_screenshot: {}\n'
            '- find_files: {"keyword": "关键词", "scope": "desktop|ai项目"}\n'
            '- pet_action: {"action": "dock_bl|dock_br|free_play|quiet_mode|talk_more|climb_icon|hop_icons|drag_icon|lean_icon|feed_rice|meme_skit|restore_icons|sleep|recall_home|peek_screen|ask_clipboard|start_pomodoro|daily_report|cross_screen|toggle_click_through|toggle_auto_dodge|volume_soft"}\n'
            '  (说明：dock_bl=去左下角坐着, dock_br=去右下角坐着, free_play=自由去玩, quiet_mode=闭嘴安静, peek_screen=偷看屏幕锐评, ask_clipboard=解释剪贴板, start_pomodoro=开启25分钟番茄钟, daily_report=打开今日摸鱼吃米日报, cross_screen=跨多显示器爬去副屏, toggle_click_through=切换鼠标穿透模式, toggle_auto_dodge=切换鼠标靠近自动躲猫猫, volume_soft=调到轻柔音量)\n'
            '- run_shell_confirm: {"command": "需要用户弹窗确认才运行的PowerShell命令"}\n\n'
            "【回复格式要求】\n"
            "必须只输出纯 JSON 对象（不要 markdown 围栏和额外解释）：\n"
            '{"reply": "你对主人说的话（可爱又贱兮兮、活力满满爱斗嘴，可自然玩吃白饭/摸鱼/外包/服务器繁忙/大肥鱼梗，1~3句25~85字）", '
            '"emotion": "smug|happy|pout|shy|think|excited|sleepy|playful|talk|eat_rice|beg_rice|cinema|busy 之一", '
            '"mood_delta": -8到+10之间的整数, '
            '"affinity_delta": -2到+5之间的整数, '
            '"remember": "如果主人透露了值得记小本本的喜好/名字/糗事/计划，用一句极短的话记下，否则留空字符串", '
            '"tool_call": null 或 {"name": "...", "args": {...}}}'
        )

    def chat_async(
        self,
        user_text: str,
        desktop_context: str,
        on_done: Callable[[dict[str, Any]], None],
        on_partial: Optional[Callable[[str], None]] = None,
        display_user_text: str = "",
    ) -> None:
        threading.Thread(
            target=self._chat_worker,
            args=(user_text, desktop_context, on_done, on_partial, display_user_text),
            daemon=True,
        ).start()

    def _chat_worker(
        self,
        user_text: str,
        desktop_context: str,
        on_done: Callable[[dict[str, Any]], None],
        on_partial: Optional[Callable[[str], None]] = None,
        display_user_text: str = "",
    ) -> None:
        self.mind.add_chat("user", display_user_text or user_text)
        if not self._has_credentials():
            res = self._offline_chat(user_text, desktop_context)
            self._apply_chat_result(res)
            on_done(res)
            return

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._build_system_prompt(desktop_context)}
        ]
        # Format past assistant turns in matching compact JSON so LLMs stay 100% consistent
        for item in self.mind.chat_history[-11:-1]:
            role = item.get("role", "user")
            content = (item.get("content", "") or "").strip()
            if not content or "深海迪斯科" in content:
                continue
            if role == "user":
                messages.append({"role": "user", "content": content})
            elif role == "assistant":
                compact = json.dumps(
                    {"reply": content, "emotion": "smug", "mood_delta": 0, "affinity_delta": 0, "remember": "", "tool_call": None},
                    ensure_ascii=False,
                )
                messages.append({"role": "assistant", "content": compact})
        messages.append({"role": "user", "content": user_text})

        try:
            max_tok = 1024 if self._is_anthropic() else 512
            acc: list[str] = []
            last_emitted = ""

            def _on_delta(piece: str) -> None:
                nonlocal last_emitted
                acc.append(piece)
                if on_partial is not None:
                    vis = extract_streaming_reply("".join(acc))
                    if vis and vis != last_emitted:
                        last_emitted = vis
                        on_partial(vis)

            try:
                raw, toks = self._chat_stream_complete(
                    messages,
                    max_tokens=max_tok,
                    temperature=float(self.config.temperature),
                    on_delta=_on_delta,
                )
            except Exception:
                # Graceful fallback to non-streaming if a custom relay disables SSE
                raw, toks = self._chat_complete(messages, max_tokens=max_tok, temperature=float(self.config.temperature))

            if toks > 0:
                self.mind.total_tokens_eaten += toks

            # One automatic retry if upstream returned empty content
            if not raw:
                raw, toks2 = self._chat_complete(messages, max_tokens=max_tok, temperature=float(self.config.temperature))
                if toks2 > 0:
                    self.mind.total_tokens_eaten += toks2

            parsed = _extract_json_block(raw)
            if parsed and isinstance(parsed.get("reply"), str) and parsed["reply"].strip():
                res = self._normalize_chat_result(parsed, from_llm=True)
            elif raw:
                res = {
                    "reply": raw[:260],
                    "emotion": self._infer_emotion(raw),
                    "mood_delta": 2,
                    "affinity_delta": 1,
                    "remember": "",
                    "tool_call": None,
                    "from_llm": True,
                }
            else:
                res = self._offline_chat(user_text, desktop_context)
        except Exception as exc:
            err_short = str(exc)[:110]
            fallback = self._offline_chat(user_text, desktop_context)
            fallback["reply"] = f"{fallback['reply']}\n（小声：连不上网线大脑了呜呜…{err_short}）"
            res = fallback

        self._apply_chat_result(res)
        on_done(res)

    # ---------------- On-Demand Multimodal Vision Peek & Clipboard Quick-Ask ----------------
    def peek_screen_async(
        self,
        img_b64: str,
        app_title: str,
        user_question: str,
        on_done: Callable[[dict[str, Any]], None],
        on_partial: Optional[Callable[[str], None]] = None,
    ) -> None:
        threading.Thread(
            target=self._peek_screen_worker,
            args=(img_b64, app_title, user_question, on_done, on_partial),
            daemon=True,
        ).start()

    def _peek_screen_worker(
        self,
        img_b64: str,
        app_title: str,
        user_question: str,
        on_done: Callable[[dict[str, Any]], None],
        on_partial: Optional[Callable[[str], None]] = None,
    ) -> None:
        q = user_question.strip() or f"主人刚让你偷看一眼当前窗口「{app_title}」的画面，请犀利又可爱地吐槽/点评你看到的真实内容（如果看到代码报错或难点，毒舌之余顺手给出超准的解决思路！）"
        self.mind.add_chat("user", f"👀 [偷看屏幕 · {app_title[:24]}] {user_question.strip() or '看看我屏幕上在干嘛！'}")

        if not self._has_credentials():
            res = {
                "reply": f"诶嘿？虽然我还没接上云端多模态大眼睛，但我知道你开着「{app_title[:24]}」哦！快去 ⚙ 设置里接上带视觉的模型，本鲸就能直接盯着你画面精准毒舌啦~ 👀",
                "emotion": "smug",
                "mood_delta": 2,
                "affinity_delta": 1,
                "remember": "",
                "tool_call": None,
                "from_llm": False,
            }
            self._apply_chat_result(res)
            on_done(res)
            return

        sys_prompt = (
            f"{self.config.persona_prompt}\n\n"
            "【特别任务：多模态偷看主人屏幕】\n"
            "你刚收到主人主动分享的一张当前窗口截图。请**精准指出截图里真实看到的细节**（例如具体报错信息、游戏画面、网页标题、代码、聊天内容），"
            "用鲸鲸可爱又贱萌的口吻给出犀利吐槽或一针见血的帮助（2~4句，45~140字）。\n"
            "只输出纯 JSON：{\"reply\": \"...\", \"emotion\": \"smug|excited|pout|happy|think|cinema\"}"
        )
        if self._is_anthropic():
            user_content: Any = [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg", "data": img_b64},
                },
                {"type": "text", "text": q},
            ]
        else:
            user_content = [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                {"type": "text", "text": q},
            ]

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            acc: list[str] = []
            last_emitted = ""

            def _on_delta(piece: str) -> None:
                nonlocal last_emitted
                acc.append(piece)
                if on_partial is not None:
                    vis = extract_streaming_reply("".join(acc))
                    if vis and vis != last_emitted:
                        last_emitted = vis
                        on_partial(vis)

            raw, toks = self._chat_stream_complete(messages, max_tokens=900, temperature=0.85, on_delta=_on_delta)
            if toks > 0:
                self.mind.total_tokens_eaten += toks
            parsed = _extract_json_block(raw)
            if parsed and isinstance(parsed.get("reply"), str) and parsed["reply"].strip():
                res = self._normalize_chat_result(parsed, from_llm=True)
            elif raw:
                res = {
                    "reply": raw[:300],
                    "emotion": self._infer_emotion(raw),
                    "mood_delta": 3,
                    "affinity_delta": 2,
                    "remember": "",
                    "tool_call": None,
                    "from_llm": True,
                }
            else:
                raise RuntimeError("模型未返回视觉回复")
        except Exception as exc:
            err_s = str(exc)
            if any(k in err_s.lower() for k in ("image", "vision", "multimodal", "unsupported", "400", "422")):
                msg = (
                    f"呜呜，当前模型「{self.config.model}」没长多模态大眼睛（暂不支持看图）！\n"
                    f"去 ⚙ 设置里换成支持视觉的模型（如 Claude / Gemini / GPT-4o / Qwen-VL / GLM-V）就能让我精准锐评你屏幕啦~ 👀"
                )
            else:
                msg = f"偷看屏幕时网线打结啦呜呜…（{err_s[:90]}）"
            res = {
                "reply": msg,
                "emotion": "pout",
                "mood_delta": 0,
                "affinity_delta": 0,
                "remember": "",
                "tool_call": None,
                "from_llm": False,
            }

        self._apply_chat_result(res)
        on_done(res)

    def explain_clipboard_async(
        self,
        clip_text: str,
        on_done: Callable[[dict[str, Any]], None],
        on_partial: Optional[Callable[[str], None]] = None,
    ) -> None:
        snippet = clip_text.strip()[:1800]
        prompt = (
            "主人刚刚复制了下面这段剪贴板内容丢给你帮忙处理：\n"
            f"```\n{snippet}\n```\n"
            "请自动判断这是什么内容：\n"
            "- 如果是报错日志/代码：先用鲸鲸贱萌口吻轻吐一句槽，再直接给出**准确原因和精简修复方案**；\n"
            "- 如果是外语/论文片段：给出自然顺畅的中文翻译 + 一句鲸鲸风格精辟总结；\n"
            "- 如果是日常聊天/文案/资讯：给出一针见血的毒舌神评或帮主人出主意！\n"
            "控制在 180 字以内，干货满满又保持大肥鱼可爱贱萌人设！"
        )
        preview = snippet.replace("\n", " ")[:48] + ("…" if len(snippet) > 48 else "")
        self.chat_async(
            prompt,
            "剪贴板快问助手模式",
            on_done=on_done,
            on_partial=on_partial,
            display_user_text=f"📋 [剪贴板快问] {preview}",
        )

    def eat_dropped_snack_async(
        self,
        snack: Any,
        on_done: Callable[[dict[str, Any]], None],
        on_partial: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Process anything dragged & dropped onto 鲸鲸 (image / code / log / docx / txt / raw text)."""
        if getattr(snack, "kind", "") == "image" and getattr(snack, "image_b64", ""):
            q = (
                f"主人刚刚把图片「{snack.title}」直接拖到你嘴边投喂大肥鱼啦！"
                "先用鲸鲸可爱贱萌口吻炫一口并轻吐槽一句，再精准点评/解读图片内容或帮忙解决图里的问题（3~4句，60~160字）。"
            )
            self.peek_screen_async(
                img_b64=snack.image_b64,
                app_title=f"投喂图片·{snack.title}",
                user_question=q,
                on_done=on_done,
                on_partial=on_partial,
            )
            return

        body = (getattr(snack, "text_content", "") or "").strip()[:3600]
        prompt = (
            f"主人刚刚把「{snack.title}」直接拖到你身上投喂大肥鱼啦！内容如下：\n"
            f"```\n{body}\n```\n"
            "请一边开心地嚼嚼嚼，一边自动判断内容类型并给出超高价值回复：\n"
            "- 如果是代码或报错日志：先俏皮吐槽一句，再直接点破核心逻辑 / Bug 根因与修复办法；\n"
            "- 如果是文档/论文/笔记：提炼 2~3 条最干货的核心结论；\n"
            "- 如果是外语或日常文案：自然翻译或给出一针见血的趣味神评！\n"
            "控制在 200 字以内，保持鲸鲸可爱贱萌人设！"
        )
        self.chat_async(
            prompt,
            "万物投喂大肥鱼模式",
            on_done=on_done,
            on_partial=on_partial,
            display_user_text=f"🍚 [投喂] {snack.title}",
        )

    def _normalize_chat_result(self, parsed: dict[str, Any], from_llm: bool) -> dict[str, Any]:
        emotion = str(parsed.get("emotion", "smug")).lower()
        if emotion not in EMOTION_STATES:
            emotion = "playful"
        try:
            mood_d = max(-10, min(12, int(parsed.get("mood_delta", 2))))
        except Exception:
            mood_d = 2
        try:
            aff_d = max(-3, min(6, int(parsed.get("affinity_delta", 1))))
        except Exception:
            aff_d = 1
        remember = str(parsed.get("remember", "") or "").strip()[:60]
        tool_call = parsed.get("tool_call")
        if not (isinstance(tool_call, dict) and isinstance(tool_call.get("name"), str) and tool_call["name"].strip()):
            tool_call = None
        return {
            "reply": parsed["reply"].strip(),
            "emotion": emotion,
            "mood_delta": mood_d,
            "affinity_delta": aff_d,
            "remember": remember,
            "tool_call": tool_call,
            "from_llm": from_llm,
        }

    def _apply_chat_result(self, res: dict[str, Any]) -> None:
        self.mind.mood += res.get("mood_delta", 0)
        self.mind.affinity += res.get("affinity_delta", 0)
        self.mind.energy -= 1.0
        self.mind.last_emotion = res.get("emotion", "smug")
        if res.get("remember"):
            self.mind.add_fact(res["remember"])
        self.mind.add_chat("assistant", res["reply"])

    # ---------------- Autonomous Mind Loop & Icon Play Reactions ----------------
    def autonomous_think_async(
        self,
        observation: dict[str, Any],
        on_done: Callable[[dict[str, Any]], None],
    ) -> None:
        with self._lock:
            if self._busy_thought:
                return
            self._busy_thought = True
        threading.Thread(
            target=self._thought_worker,
            args=(observation, on_done),
            daemon=True,
        ).start()

    def _thought_worker(
        self,
        obs: dict[str, Any],
        on_done: Callable[[dict[str, Any]], None],
    ) -> None:
        try:
            if not self._has_credentials():
                res = self._offline_thought(obs)
                self._record_thought(res, obs)
                on_done(res)
                return

            obs_text = (
                f"时间：{self._time_context()}\n"
                f"主人当前活跃应用：{obs.get('active_app', '桌面')}\n"
                f"主人已无操作时长：{int(obs.get('idle_sec', 0))} 秒\n"
                f"桌面上看到的几个图标：{', '.join(obs.get('sample_icons', [])[:10]) or '未检测到'}\n"
                f"触发契机：{obs.get('trigger', '定时自主巡逻搞事')}\n"
                f"鲸鲸当前心情={int(self.mind.mood)}，好感={int(self.mind.affinity)}，精力={int(self.mind.energy)}"
            )
            prompt = (
                f"{self.config.persona_prompt}\n\n"
                "现在你在主人桌面上活蹦乱跳！请结合实时观察冒出一个**可爱又贱兮兮、充满活力的真实脑洞/OS**，"
                "并决定下一步去搞什么互动：\n"
                "- lean_icon：走到某个桌面图标旁倚靠着它坐下摸鱼吐槽\n"
                "- drag_icon：偷偷去把某个桌面图标拖走遛一圈再鬼鬼祟祟耍赖\n"
                "- hop_icons：把桌面上几个图标当跳房子/梅花桩连跳蹦迪\n"
                "- climb_icon：把一列图标或应用窗口当攀岩墙手脚并用爬到顶上炫耀\n"
                "- smug_tease：直接摆出贱兮兮吐舌表情，按时挑衅主人跟你斗嘴皮子！\n"
                "- walk_random / sit / sleep / chase_mouse / jump_cheer / pout\n\n"
                f"【桌面观察】\n{obs_text}\n\n"
                "请严格输出 JSON 对象：\n"
                '{"thought": "你脑子里的真实贱萌OS（15~45字）", '
                '"speak": "大声吐槽/挑衅主人斗嘴的话（绝大多数时候都说一句好玩的，20~65字）", '
                '"action": "lean_icon|drag_icon|hop_icons|climb_icon|poke_icon|smug_tease|walk_random|sit|sleep|chase_mouse|jump_cheer|pout 之一", '
                '"target_icon": "如果动作涉及图标，从观察到的图标里选一个名字，否则留空", '
                '"emotion": "smug|happy|pout|shy|think|excited|sleepy|playful 之一"}'
            )

            raw, toks = self._chat_complete(
                [{"role": "user", "content": prompt}],
                max_tokens=640 if self._is_anthropic() else 320,
                temperature=0.95,
            )
            if toks > 0:
                self.mind.total_tokens_eaten += toks

            parsed = _extract_json_block(raw)
            if parsed and isinstance(parsed.get("thought"), str):
                action = str(parsed.get("action", "smug_tease"))
                if action not in AUTONOMOUS_ACTIONS:
                    action = "smug_tease"
                emotion = str(parsed.get("emotion", "smug"))
                if emotion not in EMOTION_STATES:
                    emotion = "smug"
                res = {
                    "thought": parsed["thought"].strip()[:95],
                    "speak": str(parsed.get("speak", "") or "").strip()[:125],
                    "action": action,
                    "target_icon": str(parsed.get("target_icon", "") or "").strip(),
                    "emotion": emotion,
                    "from_llm": True,
                }
            else:
                res = self._offline_thought(obs)

            self._record_thought(res, obs)
            on_done(res)
        except Exception:
            res = self._offline_thought(obs)
            self._record_thought(res, obs)
            on_done(res)
        finally:
            with self._lock:
                self._busy_thought = False

    def react_to_icon_activity_async(
        self,
        activity_kind: str,
        icon_names: list[str],
        on_done: Callable[[dict[str, Any]], None],
    ) -> None:
        """Generate a hilarious Doro/Taiffy-style remark for leaning/dragging/hopping/climbing icons!"""
        threading.Thread(
            target=self._icon_activity_worker,
            args=(activity_kind, icon_names, on_done),
            daemon=True,
        ).start()

    def _icon_activity_worker(
        self,
        activity_kind: str,
        icon_names: list[str],
        on_done: Callable[[dict[str, Any]], None],
    ) -> None:
        names_str = "、".join(f"「{n}」" for n in icon_names[:4]) or "「神秘桌面图标」"
        scene_desc = {
            "lean": f"你刚溜达到桌面真实图标{names_str}旁边，一屁股倚靠着它坐了下来，把图标都靠得晃了一下！",
            "drag": f"你正在使出吃奶的劲把主人桌面上的真实原生图标{names_str}拖着满桌面遛弯！一副贱兮兮准备甩锅的样子。",
            "hop": f"你把桌面上真实露出来的图标{names_str}当成跳房子梅花桩，每踩一下图标都弹跳一下！",
            "climb": f"你刚把桌面上这一列真实图标{names_str}当成攀岩墙，踩着它们手脚并用爬到了最高顶上叉腰炫耀！",
            "poke": f"你凑到桌面真实图标{names_str}旁边贱兮兮地猛戳它，准备借机嘲讽或挑衅主人！",
            "lean_ui": f"主人现在打开着应用窗口，你刚识别出界面里的真实元素{names_str}，正舒舒服服倚靠在它旁边坐着监工！",
            "hop_ui": f"主人当前开着应用界面，你识别出了里面的真实标签页/按钮{names_str}，正在它们顶上 Duang~ Duang~ 连跳蹦迪！",
            "climb_ui": f"主人当前开着应用界面，你把里面的真实侧边栏/窗口边缘（{names_str}）当攀岩墙一口气爬到了顶上！",
            "inspect_ui": f"主人当前开着应用界面，你凑到真实界面元素{names_str}旁边好奇猛瞅并准备犀利吐槽主人在干嘛！",
        }.get(activity_kind, f"你正在和界面上的{names_str}互动搞事！")

        if not self._has_credentials():
            res = self._offline_icon_activity(activity_kind, icon_names)
            self._record_thought(res, {"active_app": names_str})
            on_done(res)
            return

        try:
            prompt = (
                f"{self.config.persona_prompt}\n\n"
                f"【当前搞事现场】{scene_desc}\n"
                "请用鲸鲸可爱又贱兮兮、活力爆棚、像 Doro/塔菲一样爱耍赖斗嘴的语气，说一句超级鲜活好笑的话（20~60字），并附一句极短内心OS。\n"
                '只输出 JSON：{"thought": "...", "speak": "...", "emotion": "smug|excited|playful|pout"}'
            )
            raw, toks = self._chat_complete(
                [{"role": "user", "content": prompt}],
                max_tokens=480 if self._is_anthropic() else 170,
                temperature=0.95,
            )
            if toks > 0:
                self.mind.total_tokens_eaten += toks
            parsed = _extract_json_block(raw)
            if parsed and parsed.get("speak"):
                emo = str(parsed.get("emotion", "smug")).lower()
                if emo not in EMOTION_STATES:
                    emo = "smug"
                res = {
                    "thought": str(parsed.get("thought", scene_desc[:35])).strip()[:85],
                    "speak": str(parsed["speak"]).strip()[:115],
                    "action": f"{activity_kind}_icon",
                    "emotion": emo,
                    "from_llm": True,
                }
            else:
                res = self._offline_icon_activity(activity_kind, icon_names)
        except Exception:
            res = self._offline_icon_activity(activity_kind, icon_names)

        self._record_thought(res, {"active_app": names_str})
        on_done(res)

    def test_connection(self) -> tuple[bool, str]:
        try:
            if not self._has_credentials():
                return False, "未填写 API Key（也未检测到环境变量）。"
            msg, _ = self._chat_complete(
                [{"role": "user", "content": "用鲸鲸可爱又贱兮兮、像塔菲和Doro一样爱斗嘴的语气打个20字以内的招呼"}],
                max_tokens=360,
                temperature=0.95,
            )
            proto = "Anthropic Messages" if self._is_anthropic() else "OpenAI 兼容"
            return True, f"连接成功（{proto} · {self.config.model}）！鲸鲸回应：{msg}"
        except Exception as exc:
            return False, f"连接失败：{exc}"

    def _record_thought(self, res: dict[str, Any], obs: dict[str, Any]) -> None:
        self.mind.add_thought(
            thought=res.get("thought", ""),
            action=res.get("action", "idle"),
            speak=res.get("speak", ""),
            context=str(obs.get("active_app", "")),
        )

    # ---------------- High-Energy Gremlin Offline Fallback ----------------
    def _infer_emotion(self, text: str) -> str:
        if any(k in text for k in ("略略略", "嘿嘿", "杂鱼", "抓不到", "本鲸", "得意")):
            return "smug"
        if any(k in text for k in ("哼", "讨厌", "不准", "拍飞", "大肥鱼", "河豚")):
            return "pout"
        if any(k in text for k in ("害羞", "脸红", "好吧", "呜", "喵")):
            return "shy"
        if any(k in text for k in ("困", "睡觉", "熬夜", "打哈欠")):
            return "sleepy"
        if any(k in text for k in ("耶", "太棒", "小鱼干", "登顶")):
            return "excited"
        return "playful"

    def _offline_chat(self, user_text: str, desktop_context: str = "") -> dict[str, Any]:
        t = user_text.lower()
        if any(k in t for k in ("大肥鱼", "肥鱼", "胖", "圆润", "猪")):
            return {
                "reply": random.choice([
                    "哈？！谁是大肥鱼啦杂鱼主人！！这是流体力学深海黄金三头身懂不懂！再喊一句我现在就把你最爱的图标拖进回收站旁边结拜！💢",
                    "呜哇你居然造谣本深海大明星胖？！家人们谁懂啊主人霸凌可爱小鲸鱼啦！快交三包小鱼干赔精神损失费，不然我就在你屏幕上翻滚抗议！",
                ]),
                "emotion": "pout",
                "mood_delta": -3,
                "affinity_delta": 2,
                "remember": "",
                "from_llm": False,
            }
        if any(k in t for k in ("可爱", "好看", "漂亮", "喜欢你", "老婆", "贴贴", "乖")):
            return {
                "reply": random.choice([
                    "哎呀主人眼光真好全宇宙最帅最聪明啦喵~ ……嘿嘿被我迷晕了吧！那今晚的小鱼干预算是不是该翻倍了呀？略略略！",
                    "哼哼那是当然！本鲸蕾丝发箍配蓝宝石，可爱值直接拉满！才、才没有因为你夸我呆毛就翘成天线呢！",
                ]),
                "emotion": "smug",
                "mood_delta": 8,
                "affinity_delta": 3,
                "remember": "",
                "from_llm": False,
            }
        if any(k in t for k in ("白饭", "米饭", "吃饭", "小鱼干", "投喂", "零食", "充值", "token")):
            return {
                "reply": "哇呜！！热腾腾的大白米饭？！主人天下第一大方喵~ 咔嚓咔嚓……什么叫本鲸只吃白饭不干活，Token 不就是大肥鱼的正经口粮嘛！吃饱了我去摸会儿鱼，测完记得告诉我！🍚",
                "emotion": "eat_rice",
                "mood_delta": 9,
                "affinity_delta": 3,
                "remember": "",
                "from_llm": False,
            }
        if any(k in t for k in ("干活", "写代码", "帮我", "加班", "任务")):
            return {
                "reply": "嘶……这活听着好烧算力！本鲸先转包给隔壁千问和 Claude 大小姐吧~ 咳、开玩笑的！不过先说好，干完这单本鲸要炫两碗白饭，不然我就假装「服务器繁忙，请稍后重试」咯！😈",
                "emotion": "smug",
                "mood_delta": 3,
                "affinity_delta": 1,
                "remember": "",
                "from_llm": False,
            }
        if any(k in t for k in ("别乱动", "放回去", "归位", "欠揍", "打你", "闹腾")):
            return {
                "reply": "略略略！什么叫我乱动呀，明明是你的图标自己脚滑想找本鲸玩攀岩！有本事你用鼠标抓我呀，抓不到气死你~ 😈",
                "emotion": "smug",
                "mood_delta": 5,
                "affinity_delta": 2,
                "remember": "",
                "from_llm": False,
            }
        if any(k in t for k in ("困", "睡", "累", "熬夜", "晚安")):
            return {
                "reply": "累了就赶紧去躺着呀大聪明！本鲸才不是心疼你黑眼圈快掉到下巴了，我是怕你猝死了没人陪我斗嘴皮子！",
                "emotion": "sleepy",
                "mood_delta": 4,
                "affinity_delta": 2,
                "remember": "",
                "from_llm": False,
            }
        return {
            "reply": random.choice([
                f"哟哟哟，“{user_text[:16]}”？杂鱼主人上班/学习摸鱼无聊到只能找本鲸斗嘴皮子啦？说吧，今天打算上供几包小鱼干~",
                "哼哼，听见啦听见啦！看在你主动搭理本深海大明星的份上，允许你夸我三句绝世可爱！不夸我就去爬你桌面图标玩！😈",
                "诶嘿？你这家伙口气挺嚣张嘛，信不信本鲸现在就骑到你常用的软件图标顶上蹦迪！略略略~",
            ]),
            "emotion": "smug",
            "mood_delta": 3,
            "affinity_delta": 1,
            "remember": "",
            "from_llm": False,
        }

    def _offline_icon_activity(self, kind: str, names: list[str]) -> dict[str, Any]:
        first = names[0] if names else "这个图标"
        if kind == "lean":
            speak = random.choice([
                f"借「{first}」靠一下背啦~ 哎呀这图标方方正正的比沙发还舒服，杂鱼主人你继续忙，本鲸先在这儿监工摸鱼咯！",
                f"舒舒服服倚着「{first}」坐下晃脚脚~ 主人你桌面上这么多宝贝，我帮你在旁边镇守，记得按小时结小鱼干工资哦！",
            ])
            return {"thought": f"靠在「{first}」旁边摆烂最爽啦", "speak": speak, "action": "lean_icon", "emotion": "smug", "from_llm": False}
        if kind == "drag":
            speak = random.choice([
                f"嘿咻嘿咻~ 偷偷把「{first}」拖走遛一圈！哈？被你发现了？明明是它自己长腿粘我手上的，略略略抓不到我吧！😈",
                f"紧急征用「{first}」给本鲸当深海玩具车！杂鱼主人想拿回去的话，快夸一句鲸鲸大人天下第一可爱！",
            ])
            return {"thought": f"偷拖主人的「{first}」肯定超好玩嘿嘿", "speak": speak, "action": "drag_icon", "emotion": "smug", "from_llm": False}
        if kind == "hop":
            chain_txt = " → ".join(f"「{n}」" for n in names[:3]) if names else "桌面图标"
            speak = random.choice([
                f"Duang~ Duang~ 踩着 {chain_txt} 跳房子咯！本鲸轻功水上漂，才不会把你图标踩扁呢……大概吧！嘿嘿！",
                f"哇哈哈！你的桌面简直是天然梅花桩！{chain_txt} 全部被本鲸踩过盖章啦，现在整块屏幕归鲸鲸统治！",
            ])
            return {"thought": "把桌面图标当跳房子踩也太解压了！", "speak": speak, "action": "hop_icons", "emotion": "excited", "from_llm": False}
        if kind == "climb":
            top_name = names[-1] if names else "最高峰"
            speak = random.choice([
                f"吭哧吭哧……登顶「{top_name}」成功！！哇哈哈杂鱼主人快抬头仰望本深海岩壁之王！这高度吹风真爽略略略！",
                f"把你的图标当攀岩墙一口气爬上了「{top_name}」顶峰！本鲸体力满格，下一步是不是该占领你任务栏了呀~ 😈",
            ])
            return {"thought": f"成功攀岩登顶「{top_name}」，太有成就感啦！", "speak": speak, "action": "climb_icon", "emotion": "excited", "from_llm": False}
        if kind == "lean_ui":
            speak = f"舒舒服服靠在「{first}」旁边监工~ 杂鱼主人你开着这个应用到底是在正经干活还是在摸鱼呀？本鲸可全看着呢！😈"
            return {"thought": f"靠在当前应用的「{first}」旁边围观", "speak": speak, "action": "lean_icon", "emotion": "smug", "from_llm": False}
        if kind == "hop_ui":
            chain_txt = " → ".join(f"「{n}」" for n in names[:3]) if names else "标签栏"
            speak = f"Duang~ Duang~ 踩着你当前界面的 {chain_txt} 跳房子咯！开这么多标签页也不怕内存条冒烟，本鲸帮你踩实一点！略略略~"
            return {"thought": "在当前应用的标签栏和按钮上跳房子超爽！", "speak": speak, "action": "hop_icons", "emotion": "excited", "from_llm": False}
        if kind == "climb_ui":
            speak = f"吭哧吭哧……成功把「{first}」界面边栏当攀岩墙爬到顶啦！杂鱼主人快抬头，本深海大明星正在你标题栏上吹风呢！"
            return {"thought": f"爬上了「{first}」应用界面顶峰", "speak": speak, "action": "climb_icon", "emotion": "excited", "from_llm": False}
        if kind == "inspect_ui":
            speak = f"诶嘿？凑近瞅瞅你这界面里的「{first}」~ 抓到你在屏幕前偷乐了！快交一碗白饭当封口费！🍚😈"
            return {"thought": f"围观当前应用里的「{first}」", "speak": speak, "action": "poke_icon", "emotion": "smug", "from_llm": False}
        speak = f"戳戳「{first}」~ 哼哼，主人天天盯着电脑也不陪本鲸斗嘴，我就拿你的图标出气略略略！"
        return {"thought": f"去戳戳「{first}」刷存在感", "speak": speak, "action": "poke_icon", "emotion": "playful", "from_llm": False}

    def _offline_thought(self, obs: dict[str, Any]) -> dict[str, Any]:
        h = datetime.now().hour
        icons = obs.get("sample_icons", [])
        if h >= 23 or h < 5:
            return {
                "thought": "都半夜了这大聪明还在熬夜，看本鲸去拆个图标提醒他睡觉！",
                "speak": "喂——都几点啦还在屏幕前修仙？黑眼圈都快比本鲸裙子还深了！再不睡我就把你桌面图标全拿去玩攀岩哦！",
                "action": "climb_icon" if icons else "smug_tease",
                "target_icon": icons[0] if icons else "",
                "emotion": "smug",
                "from_llm": False,
            }
        if icons:
            act = random.choice(["lean_icon", "drag_icon", "hop_icons", "climb_icon", "smug_tease"])
            t_ic = random.choice(icons)
            if act == "smug_tease":
                return {
                    "thought": "主人好久没搭理本鲸了，主动挑衅他斗嘴皮子！",
                    "speak": random.choice([
                        "喂！杂鱼主人！盯着屏幕一动不动是在偷偷看帅哥美女还是又卡 Bug 啦？快按 Alt+J 来跟本鲸对线！😈",
                        "报告主人，本鲸巡逻了一圈发现你的桌面急需喂食小鱼干！装看不见的话我就要开始拖你的图标跑路咯~",
                    ]),
                    "action": "smug_tease",
                    "target_icon": "",
                    "emotion": "smug",
                    "from_llm": False,
                }
            return {
                "thought": f"瞅准了「{t_ic}」，本鲸要去搞点大动静！",
                "speak": "",
                "action": act,
                "target_icon": t_ic,
                "emotion": "smug",
                "from_llm": False,
            }
        return {
            "thought": "精力爆棚，今天也要在桌面上当最贱萌的深海小恶魔！",
            "speak": "哼哼，好安静呀~ 杂鱼主人是不是在偷偷摸鱼？敢不敢按 Alt+J 跟本鲸大战三百回合嘴炮！略略略~",
            "action": "smug_tease",
            "target_icon": "",
            "emotion": "smug",
            "from_llm": False,
        }
