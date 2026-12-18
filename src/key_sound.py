"""Low-latency, zero-dependency keyboard typing sound synthesizer & WinMM player.

Synthesizes crisp, warm PCM keystroke clips in pure NumPy once in memory and plays
them through a lightweight polyphonic Windows ``winmm.dll`` ``waveOut`` voice pool
(zero extra DLLs, zero PyInstaller bloat, never blocks the Qt GUI thread).

Themes:
  - ``"off"``     : Silent (holds zero audio handles)
  - ``"mahjong"`` : Creamy thocky lubed mechanical keyboard ("麻将音")
  - ``"bubble"``  : Cozy soft pentatonic bubble / water-drop pop ("软萌气泡音")
  - ``"guga"``    : Child voice chanting "咕 咕 嘎 嘎" while typing ("咕咕嘎嘎童声")
"""

from __future__ import annotations

import ctypes
import math
import os
import random
import time
import wave
from typing import Any

import numpy as np

SAMPLE_RATE = 44100
_WAVE_MAPPER = 0xFFFFFFFF
_WAVE_FORMAT_PCM = 1
_WHDR_DONE = 0x00000001

SOUND_THEMES: list[tuple[str, str]] = [
    ("off", "🔇 关闭"),
    ("mahjong", "⌨️ 麻将音机械轴"),
    ("bubble", "🫧 软萌气泡音"),
    ("guga", "🧒 咕咕嘎嘎（童声）"),
]
VALID_SOUND_THEMES = {tid for tid, _ in SOUND_THEMES}


class _WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", ctypes.c_uint16),
        ("nChannels", ctypes.c_uint16),
        ("nSamplesPerSec", ctypes.c_uint32),
        ("nAvgBytesPerSec", ctypes.c_uint32),
        ("nBlockAlign", ctypes.c_uint16),
        ("wBitsPerSample", ctypes.c_uint16),
        ("cbSize", ctypes.c_uint16),
    ]


class _WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_char_p),
        ("dwBufferLength", ctypes.c_uint32),
        ("dwBytesRecorded", ctypes.c_uint32),
        ("dwUser", ctypes.c_size_t),
        ("dwFlags", ctypes.c_uint32),
        ("dwLoops", ctypes.c_uint32),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t),
    ]


def _smooth_edges(sig: np.ndarray, attack_ms: float = 1.2, release_ms: float = 3.0) -> np.ndarray:
    n = len(sig)
    a_n = max(1, min(n // 4, int(SAMPLE_RATE * attack_ms / 1000.0)))
    r_n = max(1, min(n // 3, int(SAMPLE_RATE * release_ms / 1000.0)))
    out = sig.copy()
    out[:a_n] *= np.linspace(0.0, 1.0, a_n, dtype=np.float32) ** 0.7
    out[-r_n:] *= np.linspace(1.0, 0.0, r_n, dtype=np.float32) ** 1.2
    return out


def _to_pcm16_bytes(sig: np.ndarray, gain: float = 0.58) -> bytes:
    peak = float(np.max(np.abs(sig))) if len(sig) else 0.0
    if peak > 1e-6:
        sig = sig / peak
    sig = np.tanh(sig * 1.18) / math.tanh(1.18)
    pcm = np.clip(sig * gain * 32767.0, -32767.0, 32767.0).astype(np.int16)
    return pcm.tobytes()


def _bandpass_noise(rng: np.random.Generator, n: int, lo_hz: float, hi_hz: float) -> np.ndarray:
    noise = rng.standard_normal(n).astype(np.float32)
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    # Smooth cosine-tapered band window
    mask = np.zeros_like(freqs, dtype=np.float32)
    in_band = (freqs >= lo_hz) & (freqs <= hi_hz)
    mask[in_band] = 1.0
    if lo_hz > 20.0:
        edge = (freqs >= lo_hz * 0.65) & (freqs < lo_hz)
        mask[edge] = 0.5 * (1.0 - np.cos(math.pi * (freqs[edge] - lo_hz * 0.65) / (lo_hz * 0.35)))
    hi_end = min(SAMPLE_RATE * 0.49, hi_hz * 1.35)
    if hi_end > hi_hz:
        edge = (freqs > hi_hz) & (freqs <= hi_end)
        mask[edge] = 0.5 * (1.0 + np.cos(math.pi * (freqs[edge] - hi_hz) / (hi_end - hi_hz)))
    return np.fft.irfft(spec * mask, n=n).astype(np.float32)


def _synth_mahjong_key(rng: np.random.Generator, pitch_mul: float = 1.0, kind: str = "normal") -> bytes:
    """Synthesize a creamy, warm 'mahjong / thocky' PBT mechanical switch keystroke."""
    if kind == "space":
        dur = 0.088
        f_body = 215.0 * pitch_mul
        f_wood = 470.0 * pitch_mul
        f_sub = 122.0 * pitch_mul
        tau_body = 0.019
        gain = 0.66
    elif kind == "enter":
        dur = 0.098
        f_body = 245.0 * pitch_mul
        f_wood = 560.0 * pitch_mul
        f_sub = 138.0 * pitch_mul
        tau_body = 0.020
        gain = 0.72
    elif kind == "back":
        dur = 0.058
        f_body = 385.0 * pitch_mul
        f_wood = 860.0 * pitch_mul
        f_sub = 190.0 * pitch_mul
        tau_body = 0.011
        gain = 0.56
    else:
        dur = 0.070
        f_body = 325.0 * pitch_mul
        f_wood = 710.0 * pitch_mul
        f_sub = 160.0 * pitch_mul
        tau_body = 0.014
        gain = 0.58

    n = int(SAMPLE_RATE * dur)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE

    # Subtle downward pitch envelope gives authentic percussive PBT keycap "thock"
    f_inst = f_body * (1.0 + 0.16 * np.exp(-t / 0.0055))
    phase_body = 2.0 * math.pi * np.cumsum(f_inst) / SAMPLE_RATE
    body = np.sin(phase_body) * np.exp(-t / tau_body)

    wood = np.sin(2.0 * math.pi * f_wood * t) * np.exp(-t / (tau_body * 0.55)) * 0.42
    sub = np.sin(2.0 * math.pi * f_sub * t) * np.exp(-t / (tau_body * 1.25)) * 0.52

    # Crisp muted stem contact transient
    click_noise = _bandpass_noise(rng, n, 1250.0, 3600.0)
    click = click_noise * np.exp(-t / 0.0032) * 0.58

    # Soft bottom-out rebound (adds realistic mechanical depth)
    t_reb = np.maximum(0.0, t - 0.010)
    rebound_mask = (t >= 0.010).astype(np.float32)
    rebound = (
        rebound_mask
        * np.sin(2.0 * math.pi * (f_body * 1.18) * t_reb)
        * np.exp(-t_reb / 0.008)
        * (0.38 if kind == "enter" else 0.18)
    )

    sig = body + wood + sub + click + rebound
    sig = _smooth_edges(sig, attack_ms=0.8, release_ms=4.5)
    return _to_pcm16_bytes(sig, gain=gain)


def _synth_bubble_key(rng: np.random.Generator, base_hz: float, kind: str = "normal") -> bytes:
    """Synthesize a cozy, soft bubble / water-drop pop sound."""
    if kind == "enter":
        dur = 0.135
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        # Cheerful double-pop (C5 + G5)
        f1 = 523.25 * (0.86 + 0.24 * (1.0 - np.exp(-t / 0.012)))
        p1 = 2.0 * math.pi * np.cumsum(f1) / SAMPLE_RATE
        s1 = (np.sin(p1) + 0.16 * np.sin(2.0 * p1)) * np.exp(-t / 0.022)

        t2 = np.maximum(0.0, t - 0.032)
        m2 = (t >= 0.032).astype(np.float32)
        f2 = 783.99 * (0.88 + 0.22 * (1.0 - np.exp(-t2 / 0.012)))
        p2 = 2.0 * math.pi * np.cumsum(f2 * m2) / SAMPLE_RATE
        s2 = m2 * (np.sin(p2) + 0.14 * np.sin(2.0 * p2)) * np.exp(-t2 / 0.026) * 0.92

        sig = _smooth_edges(s1 + s2, attack_ms=1.5, release_ms=6.0)
        return _to_pcm16_bytes(sig, gain=0.52)

    if kind == "back":
        dur = 0.072
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        # Gentle downward mini-bloop for delete/backspace
        f = 580.0 * (1.08 - 0.28 * (1.0 - np.exp(-t / 0.016)))
        phase = 2.0 * math.pi * np.cumsum(f) / SAMPLE_RATE
        sig = (np.sin(phase) + 0.12 * np.sin(2.0 * phase)) * np.exp(-t / 0.018)
        sig = _smooth_edges(sig, attack_ms=1.4, release_ms=5.0)
        return _to_pcm16_bytes(sig, gain=0.44)

    dur = 0.098 if kind == "space" else 0.085
    n = int(SAMPLE_RATE * dur)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    glide = 0.25 if kind == "space" else 0.22
    tau = 0.024 if kind == "space" else 0.019
    f = base_hz * (0.85 + glide * (1.0 - np.exp(-t / 0.013)))
    phase = 2.0 * math.pi * np.cumsum(f) / SAMPLE_RATE
    core = np.sin(phase) * np.exp(-t / tau)
    shimmer = np.sin(2.0 * phase) * np.exp(-t / (tau * 0.55)) * 0.16
    puff = _bandpass_noise(rng, n, 600.0, 2200.0) * np.exp(-t / 0.0025) * 0.14
    sig = _smooth_edges(core + shimmer + puff, attack_ms=1.4, release_ms=6.0)
    return _to_pcm16_bytes(sig, gain=0.50 if kind == "space" else 0.46)


def _child_formants(vowel: str) -> tuple[tuple[float, float, float], ...]:
    """Child-voice formant table (center Hz, bandwidth Hz, weight).

    Children have shorter vocal tracts, so formants sit ~15-20 % higher than an
    adult's; that shift is a big part of why a voice reads as "kid" rather than
    "small adult".
    """
    if vowel == "ga":
        # Open "a" -> 嘎: bright F1, singing F2
        return ((830.0, 165.0, 1.00), (1400.0, 210.0, 0.66), (2900.0, 340.0, 0.28))
    # Rounded "u" -> 咕: low dark F1, gentle F2, keeps the "cute pout" colour
    return ((345.0, 105.0, 1.00), (880.0, 165.0, 0.56), (2500.0, 310.0, 0.24))


def _synth_child_syllable(rng: np.random.Generator, vowel: str = "gu", kind: str = "normal",
                          pitch_mul: float = 1.0) -> bytes:
    """Synthesize a child's voice saying one syllable: 咕 (gu) or 嘎 (ga).

    Three layers, all pure NumPy:
      1. the /g/ onset  - short velar closure plus a tiny release burst,
      2. a glottal harmonic stack shaped by child-sized vowel formants,
      3. humanising detail - rising kid intonation, slow vibrato, breath noise.
    No amplitude growl (that is what made the earlier version sound like a duck).
    """
    vowel = "ga" if vowel == "ga" else "gu"

    if kind == "back":
        # Short, slightly higher "咕" for delete / esc
        dur, f0, tau, gain, vib_hz = 0.115, 505.0, 0.050, 0.52, 6.2
    elif kind == "space":
        dur, f0, tau, gain, vib_hz = 0.150, 400.0, 0.070, 0.56, 5.4
    elif kind == "enter":
        dur, f0, tau, gain, vib_hz = 0.160, 395.0, 0.075, 0.58, 5.2
    elif vowel == "ga":
        dur, f0, tau, gain, vib_hz = 0.135, 470.0, 0.060, 0.56, 5.6
    else:
        dur, f0, tau, gain, vib_hz = 0.125, 430.0, 0.055, 0.54, 5.8

    f0 *= pitch_mul
    n = int(SAMPLE_RATE * dur)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE

    # Kid intonation: starts a touch low, lifts into the vowel (rising = cute)
    f_inst = f0 * (0.955 + 0.075 * (1.0 - np.exp(-t / 0.045)))
    f_inst = f_inst * (1.0 + 0.006 * np.sin(2.0 * math.pi * vib_hz * t))
    # Micro pitch jitter (0.3 %) keeps it from sounding like a pure oscillator
    jitter = rng.standard_normal(n).astype(np.float32) * 0.003
    f_inst = f_inst * (1.0 + jitter)
    phase = 2.0 * math.pi * np.cumsum(f_inst) / SAMPLE_RATE

    f_nom = float(np.mean(f_inst))
    formants = _child_formants(vowel)
    sig = np.zeros(n, dtype=np.float32)
    for k in range(1, 14):
        fk = k * f_nom
        if fk > SAMPLE_RATE * 0.45:
            break
        amp = 0.34 / (k ** 0.72)  # soft glottal tilt: gentle, not buzzy
        for center, bw, weight in formants:
            amp += weight * math.exp(-0.5 * ((fk - center) / bw) ** 2)
        sig += float(amp) * np.sin(k * phase)

    # Soft breath riding the voice (kids sound airy, not laser-clean)
    breath = _bandpass_noise(rng, n, 2600.0, 6200.0) * 0.055

    env = np.exp(-t / tau)
    a_n = max(1, int(SAMPLE_RATE * 0.010))
    env[:a_n] *= np.linspace(0.0, 1.0, a_n, dtype=np.float32) ** 0.8

    voice = (sig + breath) * env

    # --- /g/ onset: brief closure, then a soft velar release burst ---
    out = voice
    closure_n = max(1, int(SAMPLE_RATE * 0.012))
    burst_n = max(1, int(SAMPLE_RATE * 0.007))
    if closure_n + burst_n < n:
        atten = np.ones(n, dtype=np.float32)
        atten[:closure_n] = 0.06  # mouth closed: only a hint of voicing
        burst = _bandpass_noise(rng, burst_n, 1100.0, 2900.0)
        burst = burst * np.linspace(1.0, 0.0, burst_n, dtype=np.float32) ** 1.6 * 0.30
        out = out * atten
        out[closure_n:closure_n + burst_n] += burst

    out = _smooth_edges(out, attack_ms=3.0, release_ms=9.0)
    return _to_pcm16_bytes(out, gain=gain)


def _join_clips(clips: list[bytes], gap_sec: float = 0.012) -> bytes:
    """Concatenate PCM16 clips with a short silent gap (for multi-syllable phrases)."""
    gap = b"\x00\x00" * max(0, int(SAMPLE_RATE * gap_sec))
    parts: list[bytes] = []
    for i, clip in enumerate(clips):
        if i:
            parts.append(gap)
        parts.append(clip)
    return b"".join(parts)


def _guga_sample_dir() -> str | None:
    """Folder holding the recorded "咕咕嘎嘎" boy-voice clips (``assets/sounds``)."""
    try:
        from .env_check import resource_dir

        return os.path.join(resource_dir(), "assets", "sounds")
    except Exception:
        return None


def _load_pcm_clip(path: str) -> bytes | None:
    """Load a 16-bit WAV as mono 44.1 kHz PCM16 bytes (None when unusable)."""
    try:
        with wave.open(path, "rb") as w:
            if w.getsampwidth() != 2:
                return None
            sr = w.getframerate()
            ch = w.getnchannels()
            raw = w.readframes(w.getnframes())
        data = np.frombuffer(raw, dtype=np.int16)
        if ch > 1:
            data = data.reshape(-1, ch).mean(axis=1).astype(np.int16)
        if sr != SAMPLE_RATE and len(data) > 1:
            n = max(2, int(len(data) * SAMPLE_RATE / sr))
            idx = np.linspace(0.0, len(data) - 1.0, n)
            data = np.interp(idx, np.arange(len(data)), data.astype(np.float32)).astype(np.int16)
        return np.ascontiguousarray(data, dtype=np.int16).tobytes()
    except Exception:
        return None


def _build_guga_bank(rng: np.random.Generator) -> dict[str, list[bytes]]:
    """Kid-voice bank: four 咕/咕/嘎/嘎 syllables plus the whole "咕咕嘎嘎" phrase.

    Prefers the baked recorded clips in ``assets/sounds``; falls back to the
    parametric child-voice synth when those files are not shipped.
    """
    names = ("guga_gu1", "guga_gu2", "guga_ga1", "guga_ga2")
    sample_dir = _guga_sample_dir()
    if sample_dir:
        syllables = [_load_pcm_clip(os.path.join(sample_dir, f"{n}.wav")) for n in names]
        if all(syllables):
            phrase = _load_pcm_clip(os.path.join(sample_dir, "guga_phrase.wav"))
            return {
                "syllables": [s for s in syllables if s],
                "phrase": [phrase] if phrase else [_join_clips([s for s in syllables if s], 0.015)],
            }

    gu = [_synth_child_syllable(rng, "gu", "normal", m) for m in (0.95, 1.00, 1.05)]
    ga = [_synth_child_syllable(rng, "ga", "normal", m) for m in (0.95, 1.00, 1.05)]
    syllables = [gu[0], gu[1], ga[0], ga[1]]
    return {"syllables": syllables, "phrase": [_join_clips(syllables, 0.016)]}


def _build_sound_banks() -> dict[str, dict[str, list[bytes]]]:
    rng = np.random.default_rng(20261216)

    mahjong_normal = [
        _synth_mahjong_key(rng, m, "normal")
        for m in (0.94, 0.97, 1.00, 1.03, 1.06, 1.09)
    ]
    mahjong = {
        "normal": mahjong_normal,
        "space": [_synth_mahjong_key(rng, 0.98, "space"), _synth_mahjong_key(rng, 1.02, "space")],
        "enter": [_synth_mahjong_key(rng, 1.00, "enter")],
        "back": [_synth_mahjong_key(rng, 0.98, "back"), _synth_mahjong_key(rng, 1.03, "back")],
    }

    # Soft C-major pentatonic bubble notes (cozy & musical while typing)
    pentatonic = (523.25, 587.33, 659.25, 783.99, 880.00, 1046.50)
    bubble = {
        "normal": [_synth_bubble_key(rng, hz, "normal") for hz in pentatonic],
        "space": [_synth_bubble_key(rng, 392.00, "space")],
        "enter": [_synth_bubble_key(rng, 523.25, "enter")],
        "back": [_synth_bubble_key(rng, 580.00, "back")],
    }

    # Kid voice chanting "咕咕嘎嘎": one syllable per key, whole phrase on Enter
    guga = _build_guga_bank(rng)

    return {"mahjong": mahjong, "bubble": bubble, "guga": guga}


class _WinMMVoicePool:
    """Polyphonic Windows winmm waveOut pool (6 concurrent voices, zero dependencies)."""

    def __init__(self, num_voices: int = 6) -> None:
        self._num_voices = num_voices
        self._winmm: Any = None
        self._voices: list[dict[str, Any]] = []
        self._cursor = 0
        self._failed = False

    def _ensure_open(self) -> bool:
        if self._voices:
            return True
        if self._failed:
            return False
        try:
            winmm = ctypes.windll.winmm
            winmm.waveOutOpen.argtypes = [
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.c_uint,
                ctypes.POINTER(_WAVEFORMATEX),
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.c_uint,
            ]
            winmm.waveOutOpen.restype = ctypes.c_uint
            winmm.waveOutPrepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WAVEHDR), ctypes.c_uint]
            winmm.waveOutPrepareHeader.restype = ctypes.c_uint
            winmm.waveOutWrite.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WAVEHDR), ctypes.c_uint]
            winmm.waveOutWrite.restype = ctypes.c_uint
            winmm.waveOutUnprepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WAVEHDR), ctypes.c_uint]
            winmm.waveOutUnprepareHeader.restype = ctypes.c_uint
            winmm.waveOutReset.argtypes = [ctypes.c_void_p]
            winmm.waveOutReset.restype = ctypes.c_uint
            winmm.waveOutClose.argtypes = [ctypes.c_void_p]
            winmm.waveOutClose.restype = ctypes.c_uint

            wfx = _WAVEFORMATEX(
                _WAVE_FORMAT_PCM,
                1,
                SAMPLE_RATE,
                SAMPLE_RATE * 2,
                2,
                16,
                0,
            )
            voices: list[dict[str, Any]] = []
            for _ in range(self._num_voices):
                h = ctypes.c_void_p()
                rc = winmm.waveOutOpen(ctypes.byref(h), _WAVE_MAPPER, ctypes.byref(wfx), 0, 0, 0)
                if rc == 0 and h.value:
                    voices.append({"handle": h, "buf": None, "hdr": None, "prepared": False})
            if not voices:
                self._failed = True
                return False
            self._winmm = winmm
            self._voices = voices
            return True
        except Exception:
            self._failed = True
            return False

    def _release_slot_header(self, slot: dict[str, Any], force_reset: bool = False) -> None:
        if not slot["prepared"] or slot["hdr"] is None or self._winmm is None:
            return
        hdr = slot["hdr"]
        if force_reset or not (hdr.dwFlags & _WHDR_DONE):
            self._winmm.waveOutReset(slot["handle"])
        self._winmm.waveOutUnprepareHeader(slot["handle"], ctypes.byref(hdr), ctypes.sizeof(_WAVEHDR))
        slot["prepared"] = False
        slot["hdr"] = None
        slot["buf"] = None

    def play_pcm(self, pcm_bytes: bytes) -> None:
        if not pcm_bytes or not self._ensure_open():
            return
        try:
            # Prefer a voice that has already finished playing; otherwise recycle round-robin
            chosen: dict[str, Any] | None = None
            n = len(self._voices)
            for offset in range(n):
                idx = (self._cursor + offset) % n
                slot = self._voices[idx]
                if (not slot["prepared"]) or (slot["hdr"] is not None and (slot["hdr"].dwFlags & _WHDR_DONE)):
                    chosen = slot
                    self._cursor = (idx + 1) % n
                    break
            if chosen is None:
                chosen = self._voices[self._cursor]
                self._cursor = (self._cursor + 1) % n
                self._release_slot_header(chosen, force_reset=True)
            else:
                self._release_slot_header(chosen, force_reset=False)

            buf = ctypes.create_string_buffer(pcm_bytes, len(pcm_bytes))
            hdr = _WAVEHDR(
                ctypes.cast(buf, ctypes.c_char_p),
                len(pcm_bytes),
                0,
                0,
                0,
                0,
                None,
                0,
            )
            rc = self._winmm.waveOutPrepareHeader(chosen["handle"], ctypes.byref(hdr), ctypes.sizeof(_WAVEHDR))
            if rc != 0:
                return
            chosen["buf"] = buf
            chosen["hdr"] = hdr
            chosen["prepared"] = True
            rc = self._winmm.waveOutWrite(chosen["handle"], ctypes.byref(hdr), ctypes.sizeof(_WAVEHDR))
            if rc != 0:
                self._release_slot_header(chosen, force_reset=True)
        except Exception:
            pass

    def close(self) -> None:
        if not self._voices or self._winmm is None:
            return
        for slot in self._voices:
            try:
                self._release_slot_header(slot, force_reset=True)
                self._winmm.waveOutClose(slot["handle"])
            except Exception:
                pass
        self._voices.clear()


class KeySoundPlayer:
    """High-level keyboard sound manager with theme switching and burst protection."""

    def __init__(self, theme: str = "mahjong") -> None:
        self._theme = theme if theme in VALID_SOUND_THEMES else "off"
        self._banks: dict[str, dict[str, list[bytes]]] | None = None
        self._pool = _WinMMVoicePool(num_voices=6)
        self._last_play_time = -10.0
        self._note_idx = 0
        if self._theme != "off":
            self._ensure_banks()

    def _ensure_banks(self) -> None:
        if self._banks is None:
            self._banks = _build_sound_banks()

    @property
    def theme(self) -> str:
        return self._theme

    def set_theme(self, theme: str, preview: bool = False) -> None:
        self._theme = theme if theme in VALID_SOUND_THEMES else "off"
        if self._theme == "off":
            self._pool.close()
        else:
            self._ensure_banks()
            if preview:
                self.play_key("normal", force=True)

    def play_label(self, label: str) -> None:
        """Map a KeyBubble label (e.g. 'Space', '↵', '⌫', 'A') to the right key sound."""
        if self._theme == "off":
            return
        base = label.split("+")[-1].lstrip("⇧")
        if base == "↵":
            kind = "enter"
        elif base == "Space":
            kind = "space"
        elif base in ("⌫", "Del", "Esc"):
            kind = "back"
        else:
            kind = "normal"
        self.play_key(kind)

    def play_key(self, kind: str = "normal", force: bool = False) -> None:
        if self._theme == "off":
            return
        now = time.perf_counter()
        if not force and (now - self._last_play_time) < 0.018:
            return
        self._last_play_time = now
        self._ensure_banks()
        if self._banks is None:
            return
        bank = self._banks.get(self._theme)
        if not bank:
            return

        if self._theme == "guga":
            # One syllable per keystroke (咕 咕 嘎 嘎 cycling); Enter says the whole name
            if kind == "enter":
                phrase = bank.get("phrase") or bank.get("syllables")
                if phrase:
                    self._pool.play_pcm(random.choice(phrase))
                return
            syllables = bank.get("syllables") or bank.get("normal")
            if not syllables:
                return
            pcm = syllables[self._note_idx % len(syllables)]
            self._note_idx += 1
            self._pool.play_pcm(pcm)
            return

        clips = bank.get(kind) or bank.get("normal")
        if not clips:
            return

        if self._theme == "bubble" and kind == "normal":
            # Gentle melodic walk up/down the pentatonic scale with small playful jumps
            idx = self._note_idx % len(clips)
            self._note_idx += random.choice((1, 1, 1, 2))
            pcm = clips[idx]
        else:
            pcm = random.choice(clips)
        self._pool.play_pcm(pcm)

    def close(self) -> None:
        self._pool.close()
