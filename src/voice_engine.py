"""Cute Chinese TTS playback (edge-tts + Win32 winmm MCI) and Push-to-Talk mic recorder."""
from __future__ import annotations

import asyncio
import ctypes
import hashlib
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from .config import PetConfig, TEMP_AUDIO_DIR

winmm = ctypes.windll.winmm
winmm.mciSendStringW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
winmm.mciSendStringW.restype = ctypes.c_uint


def _mci(cmd: str) -> tuple[int, str]:
    buf = ctypes.create_unicode_buffer(256)
    err = winmm.mciSendStringW(cmd, buf, 256, None)
    return int(err), buf.value


def clean_speech_text(text: str) -> str:
    """Strip emojis, stage directions in parentheses, and markdown for natural TTS."""
    t = re.sub(r"（[^）]{1,18}）|\([^)]{1,18}\)", "", text)
    t = re.sub(r"[*`#_~>]+", "", t)
    # Remove emoji / pictographs
    t = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:180]


class VoiceEngine:
    """Non-blocking TTS synthesis & playback + Push-to-Talk WAV recorder."""

    def __init__(self, config: PetConfig) -> None:
        self.config = config
        TEMP_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._speak_seq = 0
        self._is_playing = False
        self._is_recording = False
        self._edge_blocked = False
        self._rec_file = TEMP_AUDIO_DIR / "ptt_input.wav"
        self.on_speaking_changed: Optional[Callable[[bool], None]] = None

    def stop_speaking(self) -> None:
        with self._lock:
            self._speak_seq += 1
            _mci("stop jj_voice")
            _mci("close jj_voice")
            if self._is_playing:
                self._is_playing = False
                if self.on_speaking_changed:
                    self.on_speaking_changed(False)

    def speak(self, text: str) -> None:
        if not self.config.voice_enabled:
            return
        cleaned = clean_speech_text(text)
        if not cleaned:
            return
        with self._lock:
            self._speak_seq += 1
            seq = self._speak_seq
        threading.Thread(target=self._speak_worker, args=(cleaned, seq), daemon=True).start()

    def _synth_windows_sapi(self, text: str, out_wav: Path) -> bool:
        """Offline zero-dependency Chinese female TTS via Windows SAPI (Microsoft Yaoyao / Huihui)."""
        try:
            safe_txt = text.replace("'", "''").replace("\r", " ").replace("\n", " ")
            safe_out = str(out_wav).replace("'", "''")
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Name -like '*Yaoyao*' } | Select-Object -First 1; "
                "if (-not $v) { $v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Name -like '*Huihui*' } | Select-Object -First 1 }; "
                "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
                "$s.Rate = 1; "
                f"$s.SetOutputToWaveFile('{safe_out}'); "
                f"$s.Speak('{safe_txt}'); "
                "$s.Dispose();"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                timeout=12,
                creationflags=0x08000000,
            )
            return proc.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 200
        except Exception:
            return False

    def _speak_worker(self, text: str, seq: int) -> None:
        cache_key = hashlib.md5(
            f"{self.config.voice_name}|{self.config.voice_rate}|{self.config.voice_pitch}|{text}".encode("utf-8")
        ).hexdigest()[:14]
        out_mp3 = TEMP_AUDIO_DIR / f"tts_{cache_key}.mp3"
        out_wav = TEMP_AUDIO_DIR / f"tts_{cache_key}.wav"
        audio_file: Optional[Path] = None
        mci_type = "mpegvideo"

        # 1. Try Edge-TTS neural voice first (unless endpoint previously returned 403/unavailable)
        if out_mp3.exists() and out_mp3.stat().st_size > 200:
            audio_file = out_mp3
            mci_type = "mpegvideo"
        elif not self._edge_blocked:
            try:
                import edge_tts

                async def _synth() -> None:
                    comm = edge_tts.Communicate(
                        text=text,
                        voice=self.config.voice_name,
                        rate=self.config.voice_rate,
                        pitch=self.config.voice_pitch,
                    )
                    await comm.save(str(out_mp3))

                asyncio.run(_synth())
                if out_mp3.exists() and out_mp3.stat().st_size > 200:
                    audio_file = out_mp3
                    mci_type = "mpegvideo"
            except Exception as exc:
                if "403" in str(exc) or "WSServerHandshakeError" in str(exc):
                    self._edge_blocked = True

        # 2. Do NOT fall back to robotic Windows SAPI Yaoyao voice (keep silent until real voice pack / neural TTS works)
        # Future: play matched real user-recorded clips from assets/voice_clips/ when available.
        if audio_file is None:
            return

        if seq != self._speak_seq or audio_file is None or not audio_file.exists():
            return

        with self._lock:
            if seq != self._speak_seq:
                return
            _mci("stop jj_voice")
            _mci("close jj_voice")
            err, _ = _mci(f'open "{audio_file}" type {mci_type} alias jj_voice')
            if err != 0:
                return
            _mci("play jj_voice")
            self._is_playing = True
            if self.on_speaking_changed:
                self.on_speaking_changed(True)

        # Poll MCI playback status cleanly until finished or interrupted
        try:
            for _ in range(300):
                if seq != self._speak_seq:
                    break
                err, mode = _mci("status jj_voice mode")
                if err != 0 or mode.lower() not in ("playing", "seeking"):
                    break
                time.sleep(0.1)
        finally:
            with self._lock:
                if seq == self._speak_seq:
                    _mci("close jj_voice")
                    self._is_playing = False
                    if self.on_speaking_changed:
                        self.on_speaking_changed(False)

        # Keep temp cache bounded
        self._prune_cache()

    def _prune_cache(self, max_files: int = 40) -> None:
        try:
            files = sorted(
                list(TEMP_AUDIO_DIR.glob("tts_*.mp3")) + list(TEMP_AUDIO_DIR.glob("tts_*.wav")),
                key=lambda p: p.stat().st_mtime,
            )
            for old in files[:-max_files]:
                old.unlink(missing_ok=True)
        except Exception:
            pass

    # ---------------- Push-to-Talk Recording & STT ----------------
    def start_recording(self) -> bool:
        self.stop_speaking()
        with self._lock:
            if self._is_recording:
                return True
            _mci("close jj_rec")
            if self._rec_file.exists():
                try:
                    self._rec_file.unlink()
                except Exception:
                    pass
            err, _ = _mci("open new type waveaudio alias jj_rec")
            if err != 0:
                return False
            _mci("set jj_rec time format ms bitspersample 16 channels 1 samplespersec 16000")
            err, _ = _mci("record jj_rec")
            if err != 0:
                _mci("close jj_rec")
                return False
            self._is_recording = True
            return True

    def stop_recording_and_transcribe(self, callback: Callable[[str, Optional[str]], None]) -> None:
        """Stop recording and transcribe asynchronously -> callback(text, error_msg)."""
        with self._lock:
            if not self._is_recording:
                callback("", "没有正在进行的录音")
                return
            self._is_recording = False
            _mci("stop jj_rec")
            _mci(f'save jj_rec "{self._rec_file}"')
            _mci("close jj_rec")

        threading.Thread(
            target=self._transcribe_worker,
            args=(self._rec_file, callback),
            daemon=True,
        ).start()

    def _transcribe_worker(self, wav_path: Path, callback: Callable[[str, Optional[str]], None]) -> None:
        if not wav_path.exists() or wav_path.stat().st_size < 1200:
            callback("", "录音太短啦，按住按钮说清楚一点嘛~")
            return

        # Option 1: OpenAI-compatible STT endpoint if configured (or OpenAI key available)
        stt_key = self.config.stt_api_key.strip() or (
            self.config.effective_api_key()
            if "openai.com" in self.config.api_base_url or "siliconflow" in self.config.api_base_url
            else ""
        )
        stt_base = self.config.stt_base_url.strip() or (
            self.config.api_base_url
            if ("openai.com" in self.config.api_base_url or "siliconflow" in self.config.api_base_url)
            else ""
        )
        if stt_key and stt_base:
            try:
                from openai import OpenAI
                client = OpenAI(api_key=stt_key, base_url=stt_base, timeout=20.0)
                with open(wav_path, "rb") as af:
                    resp = client.audio.transcriptions.create(
                        model=self.config.stt_model or "whisper-1",
                        file=af,
                        language="zh",
                    )
                text = (getattr(resp, "text", "") or "").strip()
                if text:
                    callback(text, None)
                    return
            except Exception:
                pass

        # Option 2: Windows native System.Speech.Recognition (offline SAPI)
        try:
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine((New-Object System.Globalization.CultureInfo('zh-CN'))); "
                "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
                f"$rec.SetInputToWaveFile('{str(wav_path)}'); "
                "$res = $rec.Recognize(); "
                "if ($res) { Write-Output $res.Text }"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=12,
                creationflags=0x08000000,  # CREATE_NO_WINDOW
            )
            text = (proc.stdout or "").strip()
            if text:
                callback(text, None)
                return
        except Exception:
            pass

        callback("", "没听清或者未配置语音识别接口~ 可直接在设置里填入 Whisper STT 或直接打字跟我斗嘴！")
