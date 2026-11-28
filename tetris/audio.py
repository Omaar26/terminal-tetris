"""Pure-Python 44.1 kHz 8-bit chiptune synthesizer and low-latency streaming PCM mixer."""

from __future__ import annotations

import array
import io
import math
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

SAMPLE_RATE = 44100
MIX_CHUNK_SAMPLES = 512  # ~11.6 ms per mixed audio block
_ZERO_CHUNK = b"\x00" * (MIX_CHUNK_SAMPLES * 2)

# Note frequency lookup (A4 = 440 Hz).
_SEMITONES = {
    "C": -9,
    "C#": -8,
    "Db": -8,
    "D": -7,
    "D#": -6,
    "Eb": -6,
    "E": -5,
    "F": -4,
    "F#": -3,
    "Gb": -3,
    "G": -2,
    "G#": -1,
    "Ab": -1,
    "A": 0,
    "A#": 1,
    "Bb": 1,
    "B": 2,
}


def note_freq(note: str | None) -> float:
    """Convert scientific pitch notation like 'E5' or 'G#4' to Hz (0.0 for rests)."""
    if not note or note == "-":
        return 0.0
    name = note[:-1]
    octave = int(note[-1])
    semitone_offset = _SEMITONES[name] + (octave - 4) * 12
    return 440.0 * (2.0 ** (semitone_offset / 12.0))


def _clamp16_int(val: int) -> int:
    if val > 32767:
        return 32767
    if val < -32768:
        return -32768
    return val


def _clamp16(val: float) -> int:
    return _clamp16_int(int(val * 32767.0))


def _lowpass_inplace(samples: array.array, cutoff_hz: float = 6800.0) -> array.array:
    """Apply a gentle 1-pole low-pass filter to warm up digital square-wave aliasing."""
    if not samples or cutoff_hz <= 0.0:
        return samples
    rc = 1.0 / (2.0 * math.pi * cutoff_hz)
    dt = 1.0 / SAMPLE_RATE
    alpha = dt / (rc + dt)
    one_minus = 1.0 - alpha
    y = float(samples[0])
    for i in range(len(samples)):
        y = alpha * samples[i] + one_minus * y
        samples[i] = _clamp16_int(int(y))
    return samples


def _synth_tone(
    freq_start: float,
    freq_end: float,
    duration: float,
    waveform: str = "square",
    duty: float = 0.25,
    volume: float = 0.28,
    attack: float = 0.003,
    decay_tau: float | None = None,
    release: float = 0.015,
    exp_pitch: bool = False,
    lowpass_hz: float | None = 7200.0,
    vibrato_hz: float = 0.0,
    vibrato_depth: float = 0.0,
    vibrato_delay: float = 0.14,
) -> array.array:
    """Synthesize a crisp 44.1 kHz mono 16-bit PCM tone with exponential DMG-style decay."""
    n = max(1, int(SAMPLE_RATE * duration))
    out = array.array("h", [0]) * n
    if freq_start <= 0.0 and waveform != "hat":
        return out

    attack_n = max(1, int(SAMPLE_RATE * attack))
    release_n = max(1, int(SAMPLE_RATE * release))
    vib_delay_n = int(SAMPLE_RATE * vibrato_delay)
    phase = 0.0
    inv_sr = 1.0 / SAMPLE_RATE
    pitch_ratio = (freq_end / freq_start) if (exp_pitch and freq_end > 0.0) else 1.0
    inv_tau = (1.0 / decay_tau) if (decay_tau and decay_tau > 0.0) else 0.0
    lfsr = 0xBEEF
    prev_noise = 0.0

    for i in range(n):
        t_frac = i / n
        if exp_pitch:
            freq = freq_start * (pitch_ratio ** t_frac)
        else:
            freq = freq_start + (freq_end - freq_start) * t_frac

        if vibrato_hz > 0.0 and vibrato_depth > 0.0 and i > vib_delay_n:
            vt = (i - vib_delay_n) * inv_sr
            ramp = min(1.0, vt / 0.12)
            freq *= 1.0 + vibrato_depth * ramp * math.sin(2.0 * math.pi * vibrato_hz * vt)

        env = 1.0
        if i < attack_n:
            env = i / attack_n
        elif inv_tau > 0.0:
            env = math.exp(-(i - attack_n) * inv_sr * inv_tau)

        if i >= n - release_n:
            tail = max(0.0, (n - i) / release_n)
            env *= tail

        if waveform == "hat":
            # Crisp high-passed retro noise tick for light hi-hat / snare shimmer
            bit = ((lfsr >> 0) ^ (lfsr >> 2) ^ (lfsr >> 3) ^ (lfsr >> 5)) & 1
            lfsr = (lfsr >> 1) | (bit << 15)
            raw = 1.0 if (lfsr & 1) else -1.0
            sample = 0.5 * (raw - prev_noise)
            prev_noise = raw
        else:
            phase = (phase + freq * inv_sr) % 1.0
            if waveform == "square":
                sample = 1.0 if phase < duty else -1.0
            elif waveform == "triangle":
                sample = 4.0 * phase - 1.0 if phase < 0.5 else 3.0 - 4.0 * phase
            elif waveform == "bass":
                # Warm triangle fundamental + subtle octave overtone so bass stays clear on laptop speakers
                tri = 4.0 * phase - 1.0 if phase < 0.5 else 3.0 - 4.0 * phase
                oct_p = (phase * 2.0) % 1.0
                oct_sq = 1.0 if oct_p < 0.35 else -1.0
                sample = 0.78 * tri + 0.22 * oct_sq
            elif waveform == "sine":
                sample = math.sin(2.0 * math.pi * phase)
            else:
                sample = 0.0

        out[i] = _clamp16(sample * volume * env)

    if lowpass_hz is not None and waveform in ("square", "bass"):
        _lowpass_inplace(out, cutoff_hz=lowpass_hz)
    return out


def _concat_samples(chunks: list[array.array]) -> array.array:
    out = array.array("h")
    for chunk in chunks:
        out.extend(chunk)
    return out


def _mix_samples(a: array.array, b: array.array, offset: int = 0) -> array.array:
    length = max(len(a), len(b) + offset)
    out = array.array("h", [0]) * length
    la, lb = len(a), len(b)
    for i in range(la):
        out[i] = a[i]
    for j in range(lb):
        idx = j + offset
        s = out[idx] + b[j]
        out[idx] = _clamp16_int(s)
    return out


def _arpeggio(
    notes: list[str],
    step_dur: float,
    waveform: str = "square",
    duty: float = 0.25,
    volume: float = 0.24,
    decay_tau: float | None = None,
    hold_last_mult: float = 1.0,
) -> array.array:
    chunks: list[array.array] = []
    last_idx = len(notes) - 1
    for idx, n in enumerate(notes):
        dur = step_dur * (hold_last_mult if idx == last_idx else 1.0)
        f = note_freq(n)
        chunks.append(
            _synth_tone(
                f,
                f,
                dur,
                waveform=waveform,
                duty=duty,
                volume=volume,
                attack=0.0025,
                decay_tau=decay_tau or (dur * 1.1),
                release=min(0.025, dur * 0.3),
            )
        )
    return _concat_samples(chunks)


def write_wav(path: Path, samples: array.array, sample_rate: int = SAMPLE_RATE) -> None:
    """Write a mono 16-bit PCM WAV file."""
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())


def synthesize_sfx_bank() -> dict[str, array.array]:
    """Synthesize warm, crisp Game Boy / NES style 8-bit sound effects."""
    # Gentle crisp click when shifting left/right (never harsh during rapid taps)
    move = _synth_tone(
        740.0,
        740.0,
        0.028,
        waveform="square",
        duty=0.125,
        volume=0.14,
        attack=0.0015,
        decay_tau=0.009,
        release=0.008,
        lowpass_hz=5500.0,
    )

    # Classic stepped 2-tone Game Boy rotate blip (G5 -> C6)
    rotate = _concat_samples(
        [
            _synth_tone(
                note_freq("G5"),
                note_freq("G5"),
                0.020,
                waveform="square",
                duty=0.25,
                volume=0.19,
                attack=0.0015,
                decay_tau=0.025,
                release=0.005,
                lowpass_hz=6400.0,
            ),
            _synth_tone(
                note_freq("C6"),
                note_freq("C6"),
                0.036,
                waveform="square",
                duty=0.25,
                volume=0.20,
                attack=0.0015,
                decay_tau=0.018,
                release=0.012,
                lowpass_hz=6400.0,
            ),
        ]
    )

    # Subtle soft mechanical tick on soft drop
    soft_drop = _synth_tone(
        280.0,
        210.0,
        0.026,
        waveform="triangle",
        volume=0.20,
        attack=0.0015,
        decay_tau=0.010,
        release=0.008,
        exp_pitch=True,
    )

    # Tactile woody "tok" when a piece lands/locks naturally
    lock_body = _synth_tone(
        195.0,
        92.0,
        0.052,
        waveform="triangle",
        volume=0.30,
        attack=0.0015,
        decay_tau=0.020,
        release=0.015,
        exp_pitch=True,
    )
    lock_click = _synth_tone(
        480.0,
        320.0,
        0.016,
        waveform="square",
        duty=0.25,
        volume=0.12,
        attack=0.001,
        decay_tau=0.006,
        release=0.005,
        exp_pitch=True,
        lowpass_hz=4200.0,
    )
    lock = _mix_samples(lock_body, lock_click)

    # Deep punchy arcade slam on Hard Drop (warm sub-kick + crisp impact snap)
    hd_sub = _synth_tone(
        215.0,
        46.0,
        0.105,
        waveform="sine",
        volume=0.44,
        attack=0.0015,
        decay_tau=0.036,
        release=0.025,
        exp_pitch=True,
    )
    hd_punch = _synth_tone(
        340.0,
        85.0,
        0.055,
        waveform="triangle",
        volume=0.28,
        attack=0.001,
        decay_tau=0.018,
        release=0.012,
        exp_pitch=True,
    )
    hd_snap = _synth_tone(
        680.0,
        280.0,
        0.018,
        waveform="square",
        duty=0.25,
        volume=0.14,
        attack=0.001,
        decay_tau=0.006,
        release=0.005,
        exp_pitch=True,
        lowpass_hz=4500.0,
    )
    hard_drop = _mix_samples(_mix_samples(hd_sub, hd_punch), hd_snap)

    # Clean upward swap chime for Hold
    hold = _mix_samples(
        _arpeggio(["E5", "B5"], 0.038, waveform="square", duty=0.25, volume=0.18, hold_last_mult=1.5),
        _arpeggio(["E4", "B4"], 0.038, waveform="triangle", volume=0.16, hold_last_mult=1.5),
    )

    # Sparkling classic rising chime for 1-3 line clears (no scratchy noise)
    line_clear = _mix_samples(
        _arpeggio(
            ["E5", "G#5", "B5", "E6"],
            0.044,
            waveform="square",
            duty=0.25,
            volume=0.22,
            decay_tau=0.08,
            hold_last_mult=2.2,
        ),
        _arpeggio(
            ["E4", "B4", "E5", "G#5"],
            0.044,
            waveform="triangle",
            volume=0.18,
            decay_tau=0.09,
            hold_last_mult=2.2,
        ),
    )

    # Triumphant two-voice 4-line TETRIS fanfare
    tetris_lead = _arpeggio(
        ["A4", "C5", "E5", "A5", "B4", "E5", "G#5", "B5", "E6"],
        0.046,
        waveform="square",
        duty=0.25,
        volume=0.25,
        decay_tau=0.12,
        hold_last_mult=3.2,
    )
    tetris_bass = _arpeggio(
        ["A3", "A3", "C4", "E4", "E3", "G#3", "B3", "E4", "A4"],
        0.046,
        waveform="triangle",
        volume=0.24,
        decay_tau=0.14,
        hold_last_mult=3.2,
    )
    tetris_fanfare = _mix_samples(tetris_lead, tetris_bass)

    # Bright sparkling T-Spin chime
    tspin_sfx = _mix_samples(
        _arpeggio(["A5", "C6", "E6", "A6"], 0.042, waveform="square", duty=0.25, volume=0.22, hold_last_mult=2.0),
        _arpeggio(["A4", "E5", "A5", "C6"], 0.042, waveform="triangle", volume=0.20, hold_last_mult=2.0),
    )

    combo = _arpeggio(["C6", "E6", "G6"], 0.036, waveform="square", duty=0.25, volume=0.18, hold_last_mult=1.6)

    level_up = _mix_samples(
        _arpeggio(["A4", "C#5", "E5", "A5", "C#6", "E6"], 0.055, waveform="square", duty=0.25, volume=0.23, hold_last_mult=2.4),
        _arpeggio(["A3", "A3", "C#4", "E4", "A4", "A4"], 0.055, waveform="triangle", volume=0.20, hold_last_mult=2.4),
    )

    victory = _mix_samples(
        _arpeggio(["A4", "C5", "E5", "A5", "G5", "A5", "C6"], 0.075, waveform="square", duty=0.25, volume=0.25, hold_last_mult=2.6),
        _arpeggio(["A3", "E3", "A3", "C4", "G3", "A3", "A4"], 0.075, waveform="triangle", volume=0.22, hold_last_mult=2.6),
    )

    game_over = _mix_samples(
        _arpeggio(["E5", "D5", "C5", "B4", "A4"], 0.135, waveform="square", duty=0.5, volume=0.22, decay_tau=0.16, hold_last_mult=2.2),
        _arpeggio(["A3", "G3", "F3", "E3", "A2"], 0.135, waveform="triangle", volume=0.24, decay_tau=0.20, hold_last_mult=2.2),
    )

    # Classic 4-note Game Boy pause chime
    pause = _arpeggio(["E6", "C6", "E6", "C6"], 0.045, waveform="square", duty=0.25, volume=0.18, hold_last_mult=1.5)

    menu_move = _synth_tone(
        note_freq("A5"),
        note_freq("A5"),
        0.024,
        waveform="square",
        duty=0.25,
        volume=0.13,
        attack=0.0015,
        decay_tau=0.009,
        release=0.007,
        lowpass_hz=6000.0,
    )

    menu_select = _arpeggio(["E5", "A5"], 0.042, waveform="square", duty=0.25, volume=0.18, hold_last_mult=1.8)

    return {
        "move": move,
        "rotate": rotate,
        "soft_drop": soft_drop,
        "lock": lock,
        "hard_drop": hard_drop,
        "hold": hold,
        "line_clear": line_clear,
        "tetris": tetris_fanfare,
        "tspin": tspin_sfx,
        "combo": combo,
        "level_up": level_up,
        "game_over": game_over,
        "victory": victory,
        "pause": pause,
        "menu_move": menu_move,
        "menu_select": menu_select,
    }


def synthesize_korobeiniki_bgm(bpm: float = 148.0) -> array.array:
    """Synthesize a rich 4-channel Game Boy / NES arrangement of Korobeiniki (Tetris Type-A).

    Channels (sample-locked to an exact eighth-note grid for tight rhythm & seamless looping):
      1. Lead Melody   — warm 25% pulse wave with gentle vibrato on held notes
      2. Harmony       — classic parallel-thirds 12.5% pulse counter-melody
      3. Bassline      — punchy warm triangle/overtone bass in clear register
      4. Percussion    — subtle crisp chiptune kick, offbeat hat, and snare fills
    """
    eighth_dur = 30.0 / bpm
    eighth_n = max(1, round(SAMPLE_RATE * eighth_dur))

    # Durations are in exact integer eighth-notes (8 per 4/4 bar).
    melody_a: list[tuple[str | None, int]] = [
        ("E5", 2), ("B4", 1), ("C5", 1), ("D5", 2), ("C5", 1), ("B4", 1),
        ("A4", 2), ("A4", 1), ("C5", 1), ("E5", 2), ("D5", 1), ("C5", 1),
        ("B4", 3), ("C5", 1), ("D5", 2), ("E5", 2),
        ("C5", 2), ("A4", 2), ("A4", 2), (None, 2),
        (None, 1), ("D5", 2), ("F5", 1), ("A5", 2), ("G5", 1), ("F5", 1),
        ("E5", 3), ("C5", 1), ("E5", 2), ("D5", 1), ("C5", 1),
        ("B4", 2), ("B4", 1), ("C5", 1), ("D5", 2), ("E5", 2),
        ("C5", 2), ("A4", 2), ("A4", 2), (None, 2),
    ]

    melody_b: list[tuple[str | None, int]] = [
        ("E5", 4), ("C5", 4),
        ("D5", 4), ("B4", 4),
        ("C5", 4), ("A4", 4),
        ("G#4", 4), ("B4", 2), (None, 2),
        ("E5", 4), ("C5", 4),
        ("D5", 4), ("B4", 4),
        ("C5", 2), ("E5", 2), ("A5", 4),
        ("G#5", 6), (None, 2),
    ]

    harm_a: list[tuple[str | None, int]] = [
        ("B4", 2), ("G#4", 1), ("A4", 1), ("B4", 2), ("A4", 1), ("G#4", 1),
        ("E4", 2), ("E4", 1), ("A4", 1), ("C5", 2), ("B4", 1), ("A4", 1),
        ("G#4", 3), ("A4", 1), ("B4", 2), ("C5", 2),
        ("A4", 2), ("E4", 2), ("E4", 2), (None, 2),
        (None, 1), ("A4", 2), ("D5", 1), ("F5", 2), ("E5", 1), ("D5", 1),
        ("C5", 3), ("A4", 1), ("C5", 2), ("B4", 1), ("A4", 1),
        ("G#4", 2), ("G#4", 1), ("A4", 1), ("B4", 2), ("C5", 2),
        ("A4", 2), ("E4", 2), ("E4", 2), (None, 2),
    ]

    harm_b: list[tuple[str | None, int]] = [
        ("C5", 4), ("A4", 4),
        ("B4", 4), ("G#4", 4),
        ("A4", 4), ("E4", 4),
        ("E4", 4), ("G#4", 2), (None, 2),
        ("C5", 4), ("A4", 4),
        ("B4", 4), ("G#4", 4),
        ("A4", 2), ("C5", 2), ("E5", 4),
        ("E5", 6), (None, 2),
    ]

    bass_a: list[tuple[str | None, int]] = [
        ("E2", 1), ("E3", 1), ("E2", 1), ("E3", 1), ("E2", 1), ("E3", 1), ("E2", 1), ("E3", 1),
        ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1),
        ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1), ("E2", 1), ("E3", 1), ("E2", 1), ("E3", 1),
        ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("B2", 1), ("C3", 1), ("D3", 1),
        ("D3", 1), ("A3", 1), ("D3", 1), ("A3", 1), ("D3", 1), ("A3", 1), ("F3", 1), ("D3", 1),
        ("C3", 1), ("G3", 1), ("C3", 1), ("G3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1),
        ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1), ("E2", 1), ("E3", 1), ("G#2", 1), ("B2", 1),
        ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E2", 1), ("A2", 1), (None, 1),
    ]

    bass_b: list[tuple[str | None, int]] = [
        ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1),
        ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1),
        ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1),
        ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1), ("E2", 1), ("G#2", 1), ("B2", 1), ("E3", 1),
        ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1),
        ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1), ("G#2", 1), ("E3", 1),
        ("A2", 1), ("E3", 1), ("A2", 1), ("E3", 1), ("A2", 1), ("C3", 1), ("E3", 1), ("A3", 1),
        ("G#2", 1), ("B2", 1), ("E3", 1), ("B2", 1), ("E2", 1), ("G#2", 1), ("B2", 1), ("E3", 1),
    ]

    # Cache repeated (voice, note, eighths) chunks so 4-channel 44.1 kHz BGM builds rapidly.
    cache: dict[tuple[str, str | None, int], array.array] = {}

    def _fit_length(tone: array.array, target_n: int) -> array.array:
        if len(tone) == target_n:
            return tone
        if len(tone) > target_n:
            return tone[:target_n]
        return _concat_samples([tone, array.array("h", [0]) * (target_n - len(tone))])

    def _render_note(voice: str, n: str | None, eighths: int) -> array.array:
        key = (voice, n, eighths)
        cached = cache.get(key)
        if cached is not None:
            return cached

        total_n = eighth_n * eighths
        dur = total_n / SAMPLE_RATE
        if n is None:
            res = array.array("h", [0]) * total_n
        elif voice == "lead":
            note_dur = dur * (0.92 if eighths >= 3 else 0.86)
            vib = 5.4 if eighths >= 3 else 0.0
            tone = _synth_tone(
                note_freq(n),
                note_freq(n),
                note_dur,
                waveform="square",
                duty=0.25,
                volume=0.125,
                attack=0.003,
                decay_tau=max(0.32, note_dur * 1.45),
                release=min(0.032, note_dur * 0.22),
                lowpass_hz=5200.0,
                vibrato_hz=vib,
                vibrato_depth=0.0045 if vib else 0.0,
                vibrato_delay=0.14,
            )
            res = _fit_length(tone, total_n)
        elif voice == "harm":
            note_dur = dur * (0.90 if eighths >= 3 else 0.84)
            tone = _synth_tone(
                note_freq(n),
                note_freq(n),
                note_dur,
                waveform="square",
                duty=0.125,
                volume=0.068,
                attack=0.004,
                decay_tau=max(0.28, note_dur * 1.35),
                release=min(0.030, note_dur * 0.24),
                lowpass_hz=4300.0,
            )
            res = _fit_length(tone, total_n)
        else:
            note_dur = dur * 0.78
            tone = _synth_tone(
                note_freq(n),
                note_freq(n),
                note_dur,
                waveform="bass",
                volume=0.135,
                attack=0.0025,
                decay_tau=max(0.18, note_dur * 1.25),
                release=min(0.018, note_dur * 0.25),
                lowpass_hz=1800.0,
            )
            res = _fit_length(tone, total_n)

        cache[key] = res
        return res

    # Synthesize subtle retro percussion hits once and tile across the 24 bars.
    kick = _fit_length(
        _synth_tone(
            135.0,
            45.0,
            0.075,
            waveform="sine",
            volume=0.12,
            attack=0.001,
            decay_tau=0.025,
            release=0.015,
            exp_pitch=True,
        ),
        eighth_n,
    )
    hat = _fit_length(
        _synth_tone(
            0.0,
            0.0,
            0.024,
            waveform="hat",
            volume=0.045,
            attack=0.001,
            decay_tau=0.008,
            release=0.006,
            lowpass_hz=None,
        ),
        eighth_n,
    )
    snare = _fit_length(
        _mix_samples(
            _synth_tone(
                210.0,
                110.0,
                0.042,
                waveform="triangle",
                volume=0.065,
                attack=0.001,
                decay_tau=0.014,
                release=0.010,
                exp_pitch=True,
            ),
            _synth_tone(
                0.0,
                0.0,
                0.052,
                waveform="hat",
                volume=0.065,
                attack=0.001,
                decay_tau=0.018,
                release=0.012,
                lowpass_hz=None,
            ),
        ),
        eighth_n,
    )
    rest_drum = array.array("h", [0]) * eighth_n

    bar_groove = _concat_samples([kick, hat, snare, hat, kick, hat, snare, hat])
    bar_fill = _concat_samples([kick, hat, snare, hat, kick, snare, snare, rest_drum])
    bar_bridge = _concat_samples([kick, hat, rest_drum, hat, snare, hat, rest_drum, hat])

    def _sum_tracks(tracks: list[array.array]) -> array.array:
        total_len = min(len(t) for t in tracks)
        try:
            import numpy as np  # Optional accelerator; pure-Python fallback below.

            acc = np.zeros(total_len, dtype=np.int32)
            for t in tracks:
                acc += np.frombuffer(t, dtype=np.int16, count=total_len)
            np.clip(acc, -32768, 32767, out=acc)
            res = array.array("h")
            res.frombytes(acc.astype(np.int16).tobytes())
            return res
        except ImportError:
            out = array.array("h", [0]) * total_len
            t0, t1, t2, t3 = tracks
            for i in range(total_len):
                s = t0[i] + t1[i] + t2[i] + t3[i]
                if s > 32767:
                    s = 32767
                elif s < -32768:
                    s = -32768
                out[i] = s
            return out

    drums_a = _concat_samples([bar_groove] * 7 + [bar_fill])
    drums_b = _concat_samples([bar_bridge] * 7 + [bar_fill])

    sec_a = _sum_tracks([
        _concat_samples([_render_note("lead", n, e) for n, e in melody_a]),
        _concat_samples([_render_note("harm", n, e) for n, e in harm_a]),
        _concat_samples([_render_note("bass", n, e) for n, e in bass_a]),
        drums_a,
    ])
    sec_b = _sum_tracks([
        _concat_samples([_render_note("lead", n, e) for n, e in melody_b]),
        _concat_samples([_render_note("harm", n, e) for n, e in harm_b]),
        _concat_samples([_render_note("bass", n, e) for n, e in bass_b]),
        drums_b,
    ])
    return _concat_samples([sec_a, sec_a, sec_b])


def _wav_bytes(samples: array.array, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Encode mono 16-bit PCM samples as an in-memory WAV byte buffer."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())
    return buf.getvalue()


def detect_audio_backend(platform: str | None = None) -> str | None:
    """Return the preferred installed audio backend for the current OS, or None."""
    plat = platform or sys.platform
    if plat == "win32":
        try:
            import winsound  # noqa: F401

            return "winsound"
        except ImportError:
            return "ffplay" if shutil.which("ffplay") else None
    if plat == "darwin":
        for cmd in ("play", "afplay", "ffplay"):
            if shutil.which(cmd):
                return cmd
        return None
    for cmd in ("pw-play", "paplay", "aplay", "play", "ffplay"):
        if shutil.which(cmd):
            return cmd
    return None


def _raw_stream_cmd(backend: str) -> list[str] | None:
    """Return command for a persistent 44.1 kHz s16le mono raw PCM pipe."""
    if backend == "pw-play":
        return [
            "pw-play",
            "--raw",
            "--rate",
            str(SAMPLE_RATE),
            "--channels",
            "1",
            "--channel-map",
            "mono",
            "--format",
            "s16",
            "--latency",
            "25ms",
            "-",
        ]
    if backend == "paplay":
        return [
            "paplay",
            "--raw",
            f"--rate={SAMPLE_RATE}",
            "--channels=1",
            "--format=s16le",
            "--latency-msec=30",
        ]
    if backend == "aplay":
        return [
            "aplay",
            "-q",
            "-t",
            "raw",
            "-r",
            str(SAMPLE_RATE),
            "-c",
            "1",
            "-f",
            "S16_LE",
        ]
    if backend == "play":
        # SoX `play` (available on macOS via Homebrew & Linux)
        return [
            "play",
            "-q",
            "-t",
            "raw",
            "-r",
            str(SAMPLE_RATE),
            "-e",
            "signed-integer",
            "-b",
            "16",
            "-c",
            "1",
            "-L",
            "--buffer",
            "2048",
            "-",
        ]
    return None


def _file_play_cmd(backend: str, wav_path: Path) -> list[str] | None:
    if backend == "afplay":
        return ["afplay", str(wav_path)]
    if backend == "ffplay":
        return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(wav_path)]
    return None


class AudioEngine:
    """Cross-platform audio engine: real-time raw PCM mixer on Linux/SoX, afplay on macOS, winsound/MCI on Windows."""

    MAX_VOICES = 8

    def __init__(
        self,
        music_enabled: bool = True,
        sfx_enabled: bool = True,
        backend: str | None = "auto",
    ) -> None:
        self.backend = detect_audio_backend() if backend == "auto" else backend
        self.music_enabled = music_enabled and (self.backend is not None)
        self.sfx_enabled = sfx_enabled and (self.backend is not None)

        self._sfx_bank: dict[str, array.array] = {}
        self._sfx_wav_bytes: dict[str, bytes] = {}
        self._bgm_samples: array.array | None = None
        self._bgm_bytes: memoryview | None = None
        self._bgm_pos: int = 0
        self._bgm_want_play: bool = False
        self._active_voices: list[list[object]] = []  # [array.array, pos_int]

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._bgm_ready = threading.Event()
        self._stream_proc: subprocess.Popen[bytes] | None = None
        self._mixer_thread: threading.Thread | None = None
        self._synth_thread: threading.Thread | None = None

        # File-based fallback state (macOS afplay, ffplay, and Windows MCI BGM).
        self._tmpdir: tempfile.TemporaryDirectory[str] | None = None
        self._sfx_paths: dict[str, Path] = {}
        self._bgm_path: Path | None = None
        self._file_bgm_proc: subprocess.Popen[bytes] | None = None
        self._file_bgm_thread: threading.Thread | None = None
        self._fallback_procs: list[subprocess.Popen[bytes]] = []
        self._mci_open: bool = False

        if self.backend is not None:
            self._init_assets()

    @property
    def available(self) -> bool:
        return self.backend is not None

    def _is_raw_streaming(self) -> bool:
        return self.backend is not None and _raw_stream_cmd(self.backend) is not None

    def _init_assets(self) -> None:
        self._sfx_bank = synthesize_sfx_bank()
        needs_files = self.backend in ("afplay", "ffplay", "winsound")

        if needs_files:
            self._tmpdir = tempfile.TemporaryDirectory(prefix="terminal_tetris_audio_")
            base = Path(self._tmpdir.name)
            if self.backend == "winsound":
                for name, samples in self._sfx_bank.items():
                    self._sfx_wav_bytes[name] = _wav_bytes(samples)
            else:
                for name, samples in self._sfx_bank.items():
                    p = base / f"sfx_{name}.wav"
                    write_wav(p, samples)
                    self._sfx_paths[name] = p

        def _build_bgm() -> None:
            try:
                samples = synthesize_korobeiniki_bgm()
                if not self._stop_event.is_set():
                    with self._lock:
                        self._bgm_samples = samples
                        self._bgm_bytes = memoryview(samples.tobytes())
                        self._bgm_pos = 0
                    if needs_files and self._tmpdir is not None:
                        bgm_file = Path(self._tmpdir.name) / "bgm_korobeiniki.wav"
                        write_wav(bgm_file, samples)
                        with self._lock:
                            self._bgm_path = bgm_file
            except Exception:
                pass
            finally:
                self._bgm_ready.set()

        self._synth_thread = threading.Thread(target=_build_bgm, daemon=True)
        self._synth_thread.start()

        if self._is_raw_streaming():
            self._mixer_thread = threading.Thread(target=self._mixer_loop, daemon=True)
            self._mixer_thread.start()
        elif self.backend in ("afplay", "ffplay"):
            self._file_bgm_thread = threading.Thread(target=self._file_bgm_loop, daemon=True)
            self._file_bgm_thread.start()
        elif self.backend == "winsound":
            self._file_bgm_thread = threading.Thread(target=self._win_mci_bgm_loop, daemon=True)
            self._file_bgm_thread.start()

    def play_sfx(self, name: str) -> None:
        """Play a named SFX without blocking the game loop."""
        if not self.sfx_enabled or self.backend is None:
            return
        samples = self._sfx_bank.get(name)
        if samples is None:
            return

        if self._is_raw_streaming():
            with self._lock:
                if len(self._active_voices) >= self.MAX_VOICES:
                    self._active_voices.pop(0)
                self._active_voices.append([samples, 0])
            return

        if self.backend == "winsound":
            data = self._sfx_wav_bytes.get(name)
            if data is not None:
                try:
                    import winsound

                    winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC)
                except Exception:
                    pass
            return

        # File-based playback (macOS afplay / ffplay)
        wav_path = self._sfx_paths.get(name)
        if wav_path is None:
            return
        cmd = _file_play_cmd(self.backend, wav_path)
        if not cmd:
            return
        with self._lock:
            self._fallback_procs = [p for p in self._fallback_procs if p.poll() is None]
            if len(self._fallback_procs) >= 6:
                return
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self._fallback_procs.append(proc)
            except OSError:
                self.backend = None
                self.sfx_enabled = False
                self.music_enabled = False

    def set_bgm_active(self, active: bool, restart: bool = False) -> None:
        """Start, pause, or restart looping background music (respects music_enabled)."""
        with self._lock:
            if restart:
                self._bgm_pos = 0
            self._bgm_want_play = active
            if not (active and self.music_enabled):
                self._terminate_file_bgm_locked()

    def toggle_music(self) -> bool:
        if self.backend is None:
            return False
        with self._lock:
            self.music_enabled = not self.music_enabled
            if not self.music_enabled:
                self._terminate_file_bgm_locked()
            return self.music_enabled

    def toggle_sfx(self) -> bool:
        if self.backend is None:
            return False
        with self._lock:
            self.sfx_enabled = not self.sfx_enabled
            if not self.sfx_enabled:
                self._active_voices.clear()
            return self.sfx_enabled

    def _terminate_file_bgm_locked(self) -> None:
        proc = self._file_bgm_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass

    def _file_bgm_loop(self) -> None:
        """Looping BGM worker for file-based backends (macOS afplay / ffplay)."""
        self._bgm_ready.wait()
        while not self._stop_event.is_set():
            with self._lock:
                should_play = (
                    self._bgm_want_play
                    and self.music_enabled
                    and self._bgm_path is not None
                    and self.backend is not None
                )
                path = self._bgm_path
                backend = self.backend
            if not should_play or path is None or backend is None:
                self._stop_event.wait(0.08)
                continue

            cmd = _file_play_cmd(backend, path)
            if not cmd:
                return
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:
                return

            with self._lock:
                self._file_bgm_proc = proc
                if not (self._bgm_want_play and self.music_enabled) or self._stop_event.is_set():
                    self._terminate_file_bgm_locked()

            while proc.poll() is None:
                if self._stop_event.wait(0.06):
                    break
                with self._lock:
                    if not (self._bgm_want_play and self.music_enabled):
                        self._terminate_file_bgm_locked()
                        break

            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
            with self._lock:
                if self._file_bgm_proc is proc:
                    self._file_bgm_proc = None

    def _win_mci_bgm_loop(self) -> None:
        """Looping BGM worker on Windows via built-in winmm MCI (plays alongside winsound SFX)."""
        self._bgm_ready.wait()
        try:
            import ctypes

            mci = ctypes.windll.winmm.mciSendStringW
        except Exception:
            return

        alias = "tetris_bgm"
        playing = False

        def _mci(command: str) -> None:
            try:
                mci(command, None, 0, None)
            except Exception:
                pass

        try:
            while not self._stop_event.is_set():
                with self._lock:
                    should_play = (
                        self._bgm_want_play
                        and self.music_enabled
                        and self._bgm_path is not None
                    )
                    path = self._bgm_path

                if should_play and not playing and path is not None:
                    if not self._mci_open:
                        _mci(f'open "{path}" type waveaudio alias {alias}')
                        self._mci_open = True
                    _mci(f"play {alias} from 0 repeat")
                    playing = True
                elif not should_play and playing:
                    _mci(f"stop {alias}")
                    playing = False

                self._stop_event.wait(0.08)
        finally:
            if self._mci_open:
                _mci(f"stop {alias}")
                _mci(f"close {alias}")
                self._mci_open = False

    def render_mix_chunk(self, chunk_size: int = MIX_CHUNK_SAMPLES) -> bytes:
        """Mix the next PCM chunk from active BGM + SFX voices (also unit-testable)."""
        with self._lock:
            bgm_on = self._bgm_want_play and self.music_enabled and self._bgm_samples is not None
            has_voices = bool(self._active_voices)

            if not bgm_on and not has_voices:
                return _ZERO_CHUNK if chunk_size == MIX_CHUNK_SAMPLES else (b"\x00" * (chunk_size * 2))

            # Fast zero-copy path when only BGM is playing (no SFX overlap)
            if bgm_on and not has_voices and self._bgm_samples is not None and self._bgm_bytes is not None:
                bgm_len = len(self._bgm_samples)
                pos = self._bgm_pos
                end = pos + chunk_size
                if end <= bgm_len:
                    chunk = self._bgm_bytes[pos * 2 : end * 2].tobytes()
                    self._bgm_pos = 0 if end == bgm_len else end
                    return chunk
                # Wrap seamlessly around loop boundary
                first = self._bgm_bytes[pos * 2 :].tobytes()
                rem = end - bgm_len
                second = self._bgm_bytes[: rem * 2].tobytes()
                self._bgm_pos = rem
                return first + second

            # Active mixing path: sum BGM (if active) + all playing SFX voices
            out = array.array("h", [0]) * chunk_size

            if bgm_on and self._bgm_samples is not None:
                bgm = self._bgm_samples
                bgm_len = len(bgm)
                pos = self._bgm_pos
                for i in range(chunk_size):
                    out[i] = bgm[pos]
                    pos += 1
                    if pos >= bgm_len:
                        pos = 0
                self._bgm_pos = pos

            if has_voices:
                remaining_voices: list[list[object]] = []
                for voice in self._active_voices:
                    buf = voice[0]
                    assert isinstance(buf, array.array)
                    vpos = int(voice[1])
                    vlen = len(buf)
                    take = min(chunk_size, vlen - vpos)
                    for i in range(take):
                        s = out[i] + buf[vpos + i]
                        if s > 32767:
                            s = 32767
                        elif s < -32768:
                            s = -32768
                        out[i] = s
                    vpos += take
                    if vpos < vlen:
                        voice[1] = vpos
                        remaining_voices.append(voice)
                self._active_voices = remaining_voices

            return out.tobytes()

    def _mixer_loop(self) -> None:
        if self.backend is None:
            return
        cmd = _raw_stream_cmd(self.backend)
        if not cmd:
            return

        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            with self._lock:
                self.backend = None
                self.music_enabled = False
                self.sfx_enabled = False
            return

        with self._lock:
            self._stream_proc = proc

        assert proc.stdin is not None
        chunk_dur = MIX_CHUNK_SAMPLES / SAMPLE_RATE
        next_deadline = time.monotonic()

        try:
            while not self._stop_event.is_set() and proc.poll() is None:
                data = self.render_mix_chunk(MIX_CHUNK_SAMPLES)
                proc.stdin.write(data)
                proc.stdin.flush()

                next_deadline += chunk_dur
                now = time.monotonic()
                sleep_for = next_deadline - now
                if sleep_for > 0:
                    self._stop_event.wait(sleep_for)
                elif now - next_deadline > 0.15:
                    # Resync clock if the system briefly stalled.
                    next_deadline = now
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=0.3)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        proc.kill()
                    except OSError:
                        pass

    def close(self) -> None:
        """Stop the audio stream and clean up resources."""
        self._stop_event.set()
        self._bgm_ready.set()
        with self._lock:
            self._bgm_want_play = False
            self._active_voices.clear()
            self._terminate_file_bgm_locked()
            proc = self._stream_proc
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
            for fproc in self._fallback_procs:
                if fproc.poll() is None:
                    try:
                        fproc.terminate()
                    except OSError:
                        pass
            self._fallback_procs.clear()

        if self._mixer_thread is not None and self._mixer_thread.is_alive():
            self._mixer_thread.join(timeout=0.5)
        if self._file_bgm_thread is not None and self._file_bgm_thread.is_alive():
            self._file_bgm_thread.join(timeout=0.5)

        if self._tmpdir is not None:
            try:
                self._tmpdir.cleanup()
            except OSError:
                pass
            self._tmpdir = None
