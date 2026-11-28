"""Tests for 8-bit chiptune WAV synthesis and AudioEngine silent mode."""

from __future__ import annotations

import tempfile
import unittest
import wave
from pathlib import Path

from tetris.audio import (
    SAMPLE_RATE,
    AudioEngine,
    _file_play_cmd,
    _raw_stream_cmd,
    _wav_bytes,
    note_freq,
    synthesize_korobeiniki_bgm,
    synthesize_sfx_bank,
    write_wav,
)


class TestAudioSynthesis(unittest.TestCase):
    def test_note_frequencies(self) -> None:
        self.assertAlmostEqual(note_freq("A4"), 440.0, places=3)
        self.assertAlmostEqual(note_freq("A5"), 880.0, places=3)
        self.assertEqual(note_freq(None), 0.0)

    def test_sfx_bank_non_silent_and_valid_wav(self) -> None:
        bank = synthesize_sfx_bank()
        expected = {
            "move",
            "rotate",
            "soft_drop",
            "lock",
            "hard_drop",
            "hold",
            "line_clear",
            "tetris",
            "tspin",
            "combo",
            "level_up",
            "game_over",
            "victory",
            "pause",
            "menu_move",
            "menu_select",
        }
        self.assertTrue(expected.issubset(bank.keys()))
        self.assertEqual(SAMPLE_RATE, 44100)

        with tempfile.TemporaryDirectory() as tmp:
            for name, samples in bank.items():
                self.assertGreater(len(samples), 100, f"SFX {name} too short")
                self.assertGreater(max(abs(s) for s in samples), 500, f"SFX {name} silent")
                path = Path(tmp) / f"{name}.wav"
                write_wav(path, samples)
                with wave.open(str(path), "rb") as wf:
                    self.assertEqual(wf.getnchannels(), 1)
                    self.assertEqual(wf.getsampwidth(), 2)
                    self.assertEqual(wf.getframerate(), SAMPLE_RATE)
                    self.assertEqual(wf.getnframes(), len(samples))

    def test_korobeiniki_bgm_synthesis(self) -> None:
        bgm = synthesize_korobeiniki_bgm(bpm=150.0)
        # 24 bars = 192 eighth notes at 150 BPM -> exactly 38.4 seconds
        duration = len(bgm) / SAMPLE_RATE
        self.assertAlmostEqual(duration, 38.4, delta=0.05)
        peak = max(abs(s) for s in bgm)
        self.assertGreater(peak, 4000)
        # Ensure generous headroom so SFX can mix on top without clipping.
        self.assertLess(peak, 24000)

    def test_audio_engine_silent_fallback_safe(self) -> None:
        engine = AudioEngine(music_enabled=True, sfx_enabled=True, backend=None)
        self.assertFalse(engine.available)
        self.assertFalse(engine.music_enabled)
        self.assertFalse(engine.sfx_enabled)
        engine.play_sfx("tetris")
        engine.set_bgm_active(True)
        self.assertFalse(engine.toggle_music())
        self.assertFalse(engine.toggle_sfx())
        engine.close()

    def test_realtime_mixer_combines_sfx_and_bgm_chunks(self) -> None:
        engine = AudioEngine(music_enabled=True, sfx_enabled=True, backend=None)
        # Manually populate assets to test the PCM mixing pipeline headlessly.
        engine.backend = "pw-play"
        engine.music_enabled = True
        engine.sfx_enabled = True
        engine._sfx_bank = synthesize_sfx_bank()
        bgm = synthesize_korobeiniki_bgm(bpm=150.0)
        engine._bgm_samples = bgm
        engine._bgm_bytes = memoryview(bgm.tobytes())

        # Idle -> silence
        idle_chunk = engine.render_mix_chunk(256)
        self.assertEqual(idle_chunk, b"\x00" * 512)

        # BGM + overlapping SFX -> non-silent mixed PCM of exact byte length
        engine.set_bgm_active(True)
        engine.play_sfx("rotate")
        engine.play_sfx("hard_drop")
        mixed = engine.render_mix_chunk(256)
        self.assertEqual(len(mixed), 512)
        self.assertTrue(any(b != 0 for b in mixed))
        engine.close()

    def test_cross_platform_audio_commands_and_memory_wav(self) -> None:
        self.assertIsNotNone(_raw_stream_cmd("pw-play"))
        self.assertIsNotNone(_raw_stream_cmd("paplay"))
        self.assertIsNotNone(_raw_stream_cmd("aplay"))
        self.assertIsNotNone(_raw_stream_cmd("play"))
        self.assertIsNone(_raw_stream_cmd("afplay"))
        self.assertEqual(_file_play_cmd("afplay", Path("/tmp/a.wav")), ["afplay", "/tmp/a.wav"])
        self.assertEqual(
            _file_play_cmd("ffplay", Path("/tmp/a.wav")),
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "/tmp/a.wav"],
        )

        # In-memory WAV buffer used by Windows winsound backend has valid RIFF/WAVE header.
        sfx = synthesize_sfx_bank()["move"]
        wav_buf = _wav_bytes(sfx)
        self.assertTrue(wav_buf.startswith(b"RIFF"))
        self.assertEqual(wav_buf[8:12], b"WAVE")


if __name__ == "__main__":
    unittest.main()
