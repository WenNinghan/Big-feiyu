"""Lightweight kawaii anime UI SFX synthesizer + Real User Voice-Pack player for 鲸鲸.

Pure Python stdlib (math/wave/winsound/winmm) — zero numpy/scipy runtime dependency!
1. Procedural gentle anime UI SFX (pat, rice, hop, splash, wheel, peek, cinema, pomodoro_done, click)
   cached once as tiny 44.1kHz WAVs inside data/sfx_cache/.
2. Real custom voice-pack playback: drop recorded .wav/.mp3/.m4a clips into
   `assets/voice_clips/<event>/` (or `voice_clips/<event>/` next to the standalone EXE)
   for pat, rice, pout, smug, greet, cinema, pomodoro, peek, or general!
"""
from __future__ import annotations

import array
import ctypes
import math
import random
import threading
import time
import wave
import winsound
from pathlib import Path
from typing import Optional

from .config import ASSETS_DIR, DATA_DIR, PROJECT_ROOT, PetConfig

SR = 44100
SFX_VERSION = "v1"
AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".ogg")

_winmm = ctypes.windll.winmm
_winmm.mciSendStringW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
_winmm.mciSendStringW.restype = ctypes.c_uint


def _mci(cmd: str) -> int:
    buf = ctypes.create_unicode_buffer(128)
    return int(_winmm.mciSendStringW(cmd, buf, 128, None))


def _write_wav(path: Path, samples: list[float], master_gain: float = 0.28) -> None:
    """Write soft-limited 16-bit mono PCM WAV."""
    pcm = array.array("h")
    for s in samples:
        v = math.tanh(s * 1.1) * master_gain
        iv = max(-32767, min(32767, int(round(v * 32767.0))))
        pcm.append(iv)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _add_tone(buf: list[float], start_s: float, dur_s: float, f0: float, f1: float, amp: float, decay: float) -> None:
    i0 = int(start_s * SR)
    n = int(dur_s * SR)
    if i0 >= len(buf) or n <= 0:
        return
    phase = 0.0
    for i in range(min(n, len(buf) - i0)):
        t = i / SR
        u = i / max(1, n - 1)
        freq = f0 + (f1 - f0) * u
        phase += 2.0 * math.pi * freq / SR
        env = min(1.0, t / 0.006) * math.exp(-t * decay)
        val = (0.78 * math.sin(phase) + 0.22 * math.sin(2.0 * phase) * math.exp(-t * 14.0)) * env * amp
        buf[i0 + i] += val


def _gen_sfx_samples(kind: str) -> list[float]:
    if kind == "pat":
        # Gentle affectionate double music-box sparkle (E6 -> B6)
        buf = [0.0] * int(0.36 * SR)
        _add_tone(buf, 0.00, 0.24, 1318.5, 1326.0, 0.55, 11.0)
        _add_tone(buf, 0.07, 0.28, 1975.5, 1984.0, 0.52, 9.5)
        return buf

    if kind == "rice":
        # Happy crispy nibble pop + cheerful major triad chime (C6-E6-G6)
        buf = [0.0] * int(0.42 * SR)
        _add_tone(buf, 0.00, 0.06, 480.0, 820.0, 0.55, 28.0)
        _add_tone(buf, 0.06, 0.22, 1046.5, 1052.0, 0.45, 11.0)
        _add_tone(buf, 0.12, 0.24, 1318.5, 1324.0, 0.45, 10.5)
        _add_tone(buf, 0.18, 0.24, 1568.0, 1575.0, 0.48, 9.5)
        return buf

    if kind == "hop":
        # Soft Q-bouncy "Duang~" rubbery marimba boing
        buf = [0.0] * int(0.20 * SR)
        _add_tone(buf, 0.00, 0.19, 320.0, 690.0, 0.65, 14.0)
        return buf

    if kind == "splash":
        # Cute ocean water droplet bloop + tiny fizz
        buf = [0.0] * int(0.24 * SR)
        _add_tone(buf, 0.00, 0.14, 420.0, 1180.0, 0.55, 18.0)
        _add_tone(buf, 0.05, 0.15, 680.0, 1420.0, 0.35, 19.0)
        rng = random.Random(42)
        for i in range(int(0.14 * SR)):
            t = i / SR
            buf[i] += (rng.random() * 2.0 - 1.0) * 0.12 * math.exp(-t * 26.0)
        return buf

    if kind == "wheel":
        # Dreamy 4-note ocean star-ring bloom (C6-E6-G6-C7)
        buf = [0.0] * int(0.38 * SR)
        for idx, hz in enumerate((1046.5, 1318.5, 1568.0, 2093.0)):
            _add_tone(buf, idx * 0.038, 0.22, hz, hz * 1.003, 0.36, 12.5)
        return buf

    if kind == "peek":
        # Crisp playful camera/radar sparkle blip
        buf = [0.0] * int(0.24 * SR)
        _add_tone(buf, 0.00, 0.09, 987.8, 987.8, 0.48, 22.0)
        _add_tone(buf, 0.08, 0.15, 1480.0, 1568.0, 0.52, 14.0)
        return buf

    if kind == "cinema":
        # Warm dramatic shimmer chord
        buf = [0.0] * int(0.55 * SR)
        _add_tone(buf, 0.00, 0.48, 130.8, 110.0, 0.55, 5.2)
        for idx, hz in enumerate((523.3, 659.3, 784.0, 1046.5, 1568.0)):
            _add_tone(buf, 0.02 + idx * 0.025, 0.42, hz, hz, 0.26, 6.8)
        return buf

    if kind == "pomodoro_done":
        # Joyful 5-note music-box celebration jingle (C6-E6-G6-B6-C7)
        buf = [0.0] * int(0.95 * SR)
        notes = [(0.00, 1046.5), (0.11, 1318.5), (0.22, 1568.0), (0.34, 1975.5), (0.48, 2093.0)]
        for st, hz in notes:
            _add_tone(buf, st, 0.42, hz, hz * 1.002, 0.44, 6.5)
        return buf

    # Default 'click': soft pearl tap
    buf = [0.0] * int(0.06 * SR)
    _add_tone(buf, 0.00, 0.05, 1240.0, 1620.0, 0.40, 52.0)
    return buf


class SfxAndVoicePackEngine:
    """Handles lightweight anime UI SFX + user's real recorded / 大肥鱼 (yu01) voice pack.

    Zero GPU VRAM & <0.2% CPU during runtime — plays compact pre-rendered 24kHz WAVs via Win32 winsound!
    """

    SFX_KINDS = ("pat", "rice", "hop", "splash", "wheel", "peek", "cinema", "pomodoro_done", "click")
    EMOTION_VOICE_MAP = {
        "happy": "happy",
        "talk": "happy",
        "playful": "smug",
        "smug": "smug",
        "pout": "pout",
        "shy": "pat",
        "excited": "excited",
        "sleepy": "sleepy",
        "eat_rice": "rice",
        "beg_rice": "beg_rice",
        "cinema": "cinema",
        "busy": "busy",
        "think": "smug",
    }

    def __init__(self, config: PetConfig) -> None:
        self.config = config
        self.cache_dir = DATA_DIR / "sfx_cache"
        self._wav_paths: dict[str, Path] = {}
        self._last_play_ts: dict[str, float] = {}
        self._last_clip_by_cat: dict[str, str] = {}
        self._lock = threading.Lock()
        # Generate tiny WAVs cleanly in background so startup is instant
        threading.Thread(target=self._ensure_sfx_files, daemon=True).start()

    def _ensure_sfx_files(self) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            for kind in self.SFX_KINDS:
                p = self.cache_dir / f"sfx_{kind}_{SFX_VERSION}.wav"
                if not p.exists() or p.stat().st_size < 100:
                    _write_wav(p, _gen_sfx_samples(kind))
                self._wav_paths[kind] = p
        except Exception:
            pass

    def voice_pack_dirs(self) -> list[Path]:
        """Search both portable ./voice_clips beside the EXE and assets/voice_clips."""
        dirs = [
            PROJECT_ROOT / "voice_clips",
            PROJECT_ROOT / "assets" / "voice_clips",
            ASSETS_DIR / "voice_clips",
        ]
        seen: set[str] = set()
        out: list[Path] = []
        for d in dirs:
            key = str(d.resolve()) if d.exists() else str(d)
            if key not in seen:
                seen.add(key)
                out.append(d)
        return out

    def count_real_voice_clips(self) -> int:
        total = 0
        for root in self.voice_pack_dirs():
            if root.exists():
                for p in root.rglob("*"):
                    if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
                        total += 1
        return total

    def _find_voice_clip(self, event: str, exact_stem: Optional[str] = None) -> Optional[Path]:
        """Pick a non-repeating real/大肥鱼 voice clip matching event subfolder or filename prefix."""
        cands: list[Path] = []
        ev = event.lower().strip()
        for root in self.voice_pack_dirs():
            if not root.exists():
                continue
            sub = root / ev
            if sub.is_dir():
                cands.extend(p for p in sub.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS)
            # Also allow flat files named like pat_01.wav / rice_hello.mp3
            for p in root.iterdir():
                if p.is_file() and p.suffix.lower() in AUDIO_EXTS and p.stem.lower().startswith(ev):
                    cands.append(p)
        if not cands:
            return None
        if exact_stem:
            for c in cands:
                if c.stem.lower() == exact_stem.lower():
                    return c
        # Avoid playing the exact same voice clip twice in a row!
        last = self._last_clip_by_cat.get(ev, "")
        fresh = [c for c in cands if c.name != last] or cands
        chosen = random.choice(fresh)
        self._last_clip_by_cat[ev] = chosen.name
        return chosen

    def _play_media_file(self, path: Path) -> None:
        try:
            if path.suffix.lower() == ".wav":
                winsound.PlaySound(
                    str(path),
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
            else:
                def _mci_play() -> None:
                    with self._lock:
                        _mci("stop jj_vclip")
                        _mci("close jj_vclip")
                        if _mci(f'open "{path}" type mpegvideo alias jj_vclip') == 0:
                            _mci("play jj_vclip")
                threading.Thread(target=_mci_play, daemon=True).start()
        except Exception:
            pass

    def play_event(
        self,
        event: str,
        fallback_sfx: Optional[str] = None,
        min_interval: float = 0.14,
        exact_stem: Optional[str] = None,
    ) -> bool:
        """Play an authentic voice clip if available (and voice_pack enabled), else play soft anime SFX.

        Returns True if a voice clip was played, False if SFX or silent.
        """
        now = time.monotonic()
        last = self._last_play_ts.get(event, 0.0)
        if now - last < min_interval:
            return False
        self._last_play_ts[event] = now

        # 1. Authentic 大肥鱼 voice pack clip takes priority when present!
        if getattr(self.config, "voice_pack_enabled", True):
            clip = self._find_voice_clip(event, exact_stem=exact_stem)
            if clip is not None:
                self._play_media_file(clip)
                return True

        # 2. Gentle cute procedural anime UI SFX
        if not getattr(self.config, "sfx_enabled", True):
            return False
        sfx_kind = fallback_sfx or (event if event in self.SFX_KINDS else "click")
        wav_path = self._wav_paths.get(sfx_kind) or (self.cache_dir / f"sfx_{sfx_kind}_{SFX_VERSION}.wav")
        if wav_path.exists():
            self._play_media_file(wav_path)
        return False

    def play_chat_emotion(self, emotion: str) -> bool:
        """Galgame-style instant emotion voice clip for AI chat replies (0% GPU, 0ms latency!)."""
        if not getattr(self.config, "voice_pack_enabled", True):
            return False
        cat = self.EMOTION_VOICE_MAP.get((emotion or "smug").lower(), "smug")
        return self.play_event(cat, fallback_sfx="click", min_interval=0.8)

    def stop_all(self) -> None:
        try:
            winsound.PlaySound(None, 0)
            _mci("stop jj_vclip")
            _mci("close jj_vclip")
        except Exception:
            pass
