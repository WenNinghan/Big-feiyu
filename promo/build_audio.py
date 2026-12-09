"""Synthesizes an original, copyright-free 48kHz stereo kawaii ocean-pop BGM
and gentle frame-synced tactile SFX for the 鲸鲸 60fps promo trailer.
(Pure music + SFX by default — ZERO robotic AI TTS voice. If real recorded clips
are later placed in promo/custom_voices/, they can be optionally mixed in.)
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMO_DIR = PROJECT_ROOT / "promo"
CUSTOM_VOICES_DIR = PROMO_DIR / "custom_voices"
TMP_DIR = PROJECT_ROOT / "data" / "promo_tmp"
FFMPEG = Path(os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg") or "ffmpeg")

SR = 48000
DURATION = 36.0
TOTAL_SAMPLES = int(SR * DURATION)


def _midi_hz(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def _lowpass(sig: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    b, a = butter(order, min(0.98, cutoff / (SR * 0.5)), btype="low")
    return lfilter(b, a, sig)


def _add_mono(buf: np.ndarray, start_sec: float, sig: np.ndarray, gain: float = 1.0, pan: float = 0.0) -> None:
    i0 = int(round(start_sec * SR))
    if i0 >= len(buf) or i0 + len(sig) <= 0:
        return
    s0 = max(0, -i0)
    d0 = max(0, i0)
    n = min(len(sig) - s0, len(buf) - d0)
    if n <= 0:
        return
    lg = gain * math.sqrt(0.5 * (1.0 - pan))
    rg = gain * math.sqrt(0.5 * (1.0 + pan))
    seg = sig[s0 : s0 + n]
    buf[d0 : d0 + n, 0] += seg * lg
    buf[d0 : d0 + n, 1] += seg * rg


# ---------------- Original Kawaii Ocean-Pop BGM (124 BPM) ----------------
def build_bgm() -> np.ndarray:
    buf = np.zeros((TOTAL_SAMPLES, 2), dtype=np.float64)
    bpm = 124.0
    beat = 60.0 / bpm
    bar = beat * 4.0

    # Bubbly J-Pop / anime chord progression: Fmaj7 -> G7 -> Em7 -> Am7 -> Dm7 -> G7 -> Cmaj7 -> C7
    chords = [
        [65, 69, 72, 76],  # Fmaj7
        [67, 71, 74, 77],  # G7
        [64, 67, 71, 74],  # Em7
        [69, 72, 76, 79],  # Am7
        [62, 65, 69, 72],  # Dm7
        [67, 71, 74, 77],  # G7
        [60, 64, 67, 71],  # Cmaj7
        [60, 64, 67, 70],  # C7
    ]
    bass_roots = [41, 43, 40, 45, 38, 43, 36, 43]

    # Playful sparkling melody motifs (MIDI notes per 8th-note grid)
    melody_bars = [
        [(0.0, 81, 0.45), (0.5, 79, 0.45), (1.0, 76, 0.7), (2.0, 79, 0.45), (2.5, 81, 0.45), (3.0, 84, 0.85)],
        [(0.0, 83, 0.45), (0.5, 79, 0.45), (1.0, 74, 0.7), (2.0, 76, 0.45), (2.5, 79, 0.45), (3.0, 83, 0.85)],
        [(0.0, 83, 0.45), (0.5, 84, 0.45), (1.0, 79, 0.7), (2.0, 76, 0.45), (2.5, 79, 0.45), (3.0, 81, 0.85)],
        [(0.0, 84, 0.45), (0.5, 83, 0.45), (1.0, 81, 0.65), (2.0, 79, 0.45), (2.5, 76, 0.45), (3.0, 72, 0.85)],
        [(0.0, 77, 0.45), (0.5, 79, 0.45), (1.0, 81, 0.7), (2.0, 84, 0.45), (2.5, 81, 0.45), (3.0, 79, 0.85)],
        [(0.0, 79, 0.45), (0.5, 81, 0.45), (1.0, 83, 0.7), (2.0, 86, 0.5), (2.5, 83, 0.45), (3.0, 79, 0.85)],
        [(0.0, 84, 0.7), (1.0, 79, 0.5), (1.5, 81, 0.45), (2.0, 84, 0.75), (3.0, 88, 0.9)],
        [(0.0, 86, 0.45), (0.5, 84, 0.45), (1.0, 83, 0.65), (2.0, 79, 0.5), (3.0, 81, 0.85)],
    ]

    num_bars = int(math.ceil(DURATION / bar))
    rng = np.random.default_rng(2026)

    for b_idx in range(num_bars):
        t0 = b_idx * bar
        chord = chords[b_idx % len(chords)]
        root = bass_roots[b_idx % len(bass_roots)]
        # Fade energy slightly in last 2s for smooth outro resolve
        bar_energy = 1.0 if t0 < 32.5 else max(0.35, (36.0 - t0) / 3.5)

        # 1. Warm Rhodes electric-piano pad chord
        c_dur = bar * 0.96
        tt = np.arange(int(c_dur * SR)) / SR
        env = np.minimum(1.0, tt / 0.03) * np.exp(-tt * 1.15)
        pad = np.zeros_like(tt)
        for idx_n, m in enumerate(chord):
            hz = _midi_hz(m)
            pad += (0.55 * np.sin(2 * np.pi * hz * tt) + 0.16 * np.sin(2 * np.pi * hz * 2 * tt) * np.exp(-tt * 3.5))
        pad = _lowpass(pad * env, 2400.0)
        _add_mono(buf, t0, pad, gain=0.068 * bar_energy, pan=0.0)

        # 2. Bouncy plucked kalimba/bell arpeggio on 8th notes
        for step in range(8):
            m = chord[step % len(chord)] + (12 if step >= 4 else 0)
            st_t = t0 + step * (beat * 0.5)
            d = 0.28
            t_a = np.arange(int(d * SR)) / SR
            hz = _midi_hz(m)
            pluck = (
                0.75 * np.sin(2 * np.pi * hz * t_a)
                + 0.25 * np.sin(2 * np.pi * hz * 2.0 * t_a) * np.exp(-t_a * 16.0)
            ) * np.exp(-t_a * 9.5) * np.minimum(1.0, t_a / 0.004)
            _add_mono(buf, st_t, pluck, gain=0.042 * bar_energy, pan=-0.35 if step % 2 == 0 else 0.35)

        # 3. Warm bouncy synth bass on beats 0, 1.5, 2, 3.5
        for bp in (0.0, 1.5, 2.0, 3.5):
            st_t = t0 + bp * beat
            d = beat * 0.55
            t_b = np.arange(int(d * SR)) / SR
            hz = _midi_hz(root + (12 if bp in (1.5, 3.5) else 0))
            bs = (np.sin(2 * np.pi * hz * t_b) + 0.22 * np.sin(2 * np.pi * hz * 2 * t_b))
            bs *= np.minimum(1.0, t_b / 0.008) * np.exp(-t_b * 5.2)
            _add_mono(buf, st_t, bs, gain=0.14 * bar_energy, pan=0.0)

        # 4. Warm sparkling music-box / anime synth lead melody (soft low-pass warmth, zero harshness)
        if 0.6 <= t0 <= 33.0:
            for offset_beats, note, ndur in melody_bars[b_idx % len(melody_bars)]:
                st_t = t0 + offset_beats * beat
                if st_t >= 34.5:
                    continue
                d = ndur * beat * 1.12
                t_m = np.arange(int(d * SR)) / SR
                hz = _midi_hz(note)
                # Warm doubled stereo bell-flute lead (gentle vibrato + smooth decay)
                vib = 1.0 + 0.003 * np.sin(2 * np.pi * 5.2 * t_m)
                phase = 2 * np.pi * hz * np.cumsum(vib) / SR
                lead = (
                    0.76 * np.sin(phase)
                    + 0.18 * np.sin(2 * phase) * np.exp(-t_m * 4.0)
                    + 0.06 * np.sin(3 * phase) * np.exp(-t_m * 8.0)
                )
                lead = _lowpass(lead, 4200.0)
                lead *= np.minimum(1.0, t_m / 0.015) * np.exp(-t_m * 3.4)
                _add_mono(buf, st_t, lead, gain=0.088 * bar_energy, pan=0.14 * math.sin(st_t))

        # 5. Clean light percussion (kick on 0 & 2, soft snap on 1 & 3, airy hi-hat on 8ths)
        if t0 < 33.2:
            for k_b in (0.0, 2.0):
                t_k = np.arange(int(0.14 * SR)) / SR
                f_k = 135.0 * np.exp(-t_k * 28.0) + 46.0
                kick = np.sin(2 * np.pi * np.cumsum(f_k) / SR) * np.exp(-t_k * 20.0)
                _add_mono(buf, t0 + k_b * beat, kick, gain=0.18 * bar_energy)
            for s_b in (1.0, 3.0):
                t_s = np.arange(int(0.09 * SR)) / SR
                snap = _lowpass(rng.standard_normal(len(t_s)), 5200.0) * np.exp(-t_s * 34.0)
                tone = np.sin(2 * np.pi * 240.0 * t_s) * np.exp(-t_s * 38.0)
                _add_mono(buf, t0 + s_b * beat, snap * 0.55 + tone * 0.35, gain=0.11 * bar_energy)
            for h_i in range(8):
                t_h = np.arange(int(0.035 * SR)) / SR
                hat = rng.standard_normal(len(t_h))
                hat = hat - _lowpass(hat, 7500.0)
                hat *= np.exp(-t_h * 75.0)
                _add_mono(buf, t0 + h_i * beat * 0.5, hat, gain=(0.045 if h_i % 2 == 1 else 0.024) * bar_energy, pan=0.22)

    # Final warm ocean sparkle chord at 33.5s
    t_end = np.arange(int(2.4 * SR)) / SR
    end_c = np.zeros_like(t_end)
    for m in (60, 64, 67, 71, 76, 84):
        end_c += np.sin(2 * np.pi * _midi_hz(m) * t_end)
    end_c *= np.minimum(1.0, t_end / 0.05) * np.exp(-t_end * 1.4)
    _add_mono(buf, 33.4, end_c, gain=0.055)

    return buf


# ---------------- Tactile Anime Sound Effects ----------------
def sfx_boing(pitch: float = 1.0) -> np.ndarray:
    t = np.arange(int(0.24 * SR)) / SR
    f = (260.0 + 360.0 * (1.0 - np.exp(-t * 18.0))) * pitch
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 11.0) * np.minimum(1.0, t / 0.005)


def sfx_sparkle(base_hz: float = 1046.5, notes: int = 5) -> np.ndarray:
    out = np.zeros(int(0.55 * SR))
    ratios = [1.0, 1.25, 1.5, 2.0, 2.5, 3.0]
    for i in range(min(notes, len(ratios))):
        i0 = int(i * 0.045 * SR)
        t = np.arange(int(0.28 * SR)) / SR
        hz = base_hz * ratios[i]
        ch = (np.sin(2 * np.pi * hz * t) + 0.25 * np.sin(2 * np.pi * hz * 2 * t)) * np.exp(-t * 12.0)
        n = min(len(ch), len(out) - i0)
        out[i0 : i0 + n] += ch[:n] * 0.35
    return out


def sfx_pop(hz: float = 520.0) -> np.ndarray:
    t = np.arange(int(0.08 * SR)) / SR
    f = hz * np.exp(t * 9.0)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 36.0)


def sfx_splash() -> np.ndarray:
    rng = np.random.default_rng(99)
    t = np.arange(int(0.28 * SR)) / SR
    noise = _lowpass(rng.standard_normal(len(t)), 3400.0) * np.exp(-t * 13.0)
    bloop = sfx_boing(1.4)
    out = noise * 0.55
    out[: len(bloop)] += bloop * 0.45
    return out


def sfx_click() -> np.ndarray:
    t = np.arange(int(0.028 * SR)) / SR
    return np.sin(2 * np.pi * 1650.0 * t) * np.exp(-t * 140.0)


def sfx_tech_blip() -> np.ndarray:
    t = np.arange(int(0.22 * SR)) / SR
    f = np.where(t < 0.09, 880.0, 1318.5)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 12.0)


def sfx_cinema_boom() -> np.ndarray:
    t = np.arange(int(0.75 * SR)) / SR
    f = 110.0 * np.exp(-t * 4.5) + 42.0
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.0)
    shimmer = sfx_sparkle(880.0, 6)
    out = sub * 0.75
    out[: len(shimmer)] += shimmer * 0.55
    return out


def load_custom_voice_clip(clip_path: Path) -> np.ndarray:
    """Decode any user-recorded .wav/.mp3/.m4a/.ogg clip into 48kHz mono float64 via ffmpeg."""
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    clean_wav = TMP_DIR / f"custom_{clip_path.stem}.wav"
    subprocess.run(
        [
            str(FFMPEG), "-y", "-i", str(clip_path),
            "-af", "highpass=f=100,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ac", "1", "-ar", "48000", "-sample_fmt", "s16",
            str(clean_wav),
        ],
        check=True,
        capture_output=True,
    )
    with wave.open(str(clean_wav), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0


def build_full_audio(out_wav: Path) -> Path:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    buf = build_bgm()

    # Subtle, crisp anime tactile SFX blended gently into the ocean-pop BGM
    sfx_events = [
        # Intro drop & sparkle
        (0.55, sfx_boing(1.05), 0.22, 0.0),
        (0.85, sfx_sparkle(1046.5, 6), 0.24, 0.0),
        # Shot 1: Icon Drag (4.2s) + Hopscotch (6.1, 6.75, 7.4s) + Climb summit (9.1s)
        (4.15, sfx_pop(480), 0.18, -0.2),
        (5.10, sfx_sparkle(1174.6, 4), 0.18, 0.1),
        (6.05, sfx_boing(1.15), 0.20, -0.25),
        (6.65, sfx_boing(1.30), 0.20, 0.0),
        (7.25, sfx_boing(1.48), 0.22, 0.25),
        (8.10, sfx_pop(620), 0.15, 0.2),
        (8.55, sfx_pop(720), 0.15, 0.2),
        (9.05, sfx_sparkle(1318.5, 5), 0.24, 0.0),
        # Shot 2: Radial Wheel Bloom (9.9s) + Feed White Rice (11.2, 12.6, 13.9s)
        (9.95, sfx_sparkle(1046.5, 5), 0.22, 0.0),
        (11.15, sfx_pop(700), 0.18, 0.0),
        (11.40, sfx_sparkle(1174.6, 4), 0.18, 0.1),
        (12.65, sfx_pop(780), 0.18, -0.1),
        (13.85, sfx_boing(0.85), 0.18, 0.0),
        # Shot 3: Head Pat (16.1s), Tail Poke Splash (17.7s), Drag Drop Boing (20.0s)
        (16.05, sfx_sparkle(1396.9, 5), 0.22, 0.0),
        (17.70, sfx_splash(), 0.22, 0.2),
        (19.95, sfx_boing(1.1), 0.22, 0.0),
        # Shot 4: Open App Window + UIA Scan Blips (21.3s) + Tab Hops (23.3, 24.1, 24.9s)
        (21.25, sfx_tech_blip(), 0.20, 0.0),
        (22.10, sfx_sparkle(1046.5, 4), 0.16, 0.0),
        (23.35, sfx_boing(1.22), 0.19, -0.2),
        (24.15, sfx_boing(1.36), 0.19, 0.0),
        (24.95, sfx_boing(1.52), 0.21, 0.2),
        # Shot 5: Alt+J Chat Panel + typing + reply + Meme Flash Montage (Beg / Busy / Cinema!)
        (27.05, sfx_tech_blip(), 0.18, 0.0),
        (27.55, sfx_click(), 0.15, -0.1),
        (27.70, sfx_click(), 0.15, 0.1),
        (27.85, sfx_click(), 0.15, -0.1),
        (28.00, sfx_click(), 0.15, 0.1),
        (28.55, sfx_sparkle(1174.6, 5), 0.22, 0.0),
        (30.35, sfx_pop(640), 0.18, 0.0),
        (31.10, sfx_splash(), 0.20, 0.0),
        (31.85, sfx_cinema_boom(), 0.28, 0.0),
        # Outro sparkle
        (32.90, sfx_sparkle(1046.5, 6), 0.26, 0.0),
    ]
    for ts, sig, g, pan in sfx_events:
        _add_mono(buf, ts, sig, gain=g, pan=pan)

    # Optional: ONLY mix real user-recorded clips if placed in promo/custom_voices/
    # Supported filenames: hook.(wav|mp3|m4a), rice.(wav|mp3|m4a), app.(wav|mp3|m4a), cinema.(wav|mp3|m4a)
    if CUSTOM_VOICES_DIR.exists():
        cue_map = [("hook", 1.05), ("rice", 11.35), ("app", 22.40), ("cinema", 31.85)]
        for stem, ts in cue_map:
            clip = next(
                (CUSTOM_VOICES_DIR / f"{stem}{ext}" for ext in (".wav", ".mp3", ".m4a", ".ogg")
                 if (CUSTOM_VOICES_DIR / f"{stem}{ext}").exists()),
                None,
            )
            if clip is not None:
                vsig = load_custom_voice_clip(clip)
                fade_n = int(0.06 * SR)
                i0 = max(0, int((ts - 0.08) * SR))
                i1 = min(TOTAL_SAMPLES, int((ts + len(vsig) / SR + 0.12) * SR))
                span = i1 - i0
                if span > 2 * fade_n:
                    env = np.full(span, 0.42, dtype=np.float64)
                    ramp = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_n)))
                    env[:fade_n] = 0.42 + 0.58 * ramp
                    env[-fade_n:] = 0.42 + 0.58 * ramp[::-1]
                    buf[i0:i1] *= env[:, None]
                _add_mono(buf, ts, vsig, gain=0.78, pan=0.0)

    # Smooth fade-in (0.25s) & fade-out (1.3s)
    fi = int(0.25 * SR)
    fo = int(1.3 * SR)
    buf[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    buf[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]

    # Clean social-video music mastering: punchy -15.5 dBFS RMS, zero clipping (-1.2 dBFS peak)
    rms = float(np.sqrt(np.mean(buf ** 2))) + 1e-9
    target_rms = 10.0 ** (-15.5 / 20.0)
    drive = min(4.2, target_rms / rms)
    buf = np.tanh(buf * drive * 0.90) * 0.87

    pcm = (np.clip(buf, -1.0, 1.0) * 32767.0).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    print(f"Built pure BGM + SFX promo audio track (NO AI TTS): {out_wav} ({DURATION:.1f}s, 48kHz stereo)")
    return out_wav


if __name__ == "__main__":
    build_full_audio(TMP_DIR / "promo_audio.wav")
