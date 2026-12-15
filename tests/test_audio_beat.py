"""Tests for audio beat detection (app/audio_beat.py)

Tests use synthetic audio - no real audio hardware required.
"""

import os
import sys
import threading
import time
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from app.audio_beat import (
    AudioConfig,
    BeatDetector,
    _select_pulse_monitor,
    _test_beat_detector_on_audio,
    generate_synthetic_audio,
)


def add_tone_bed(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Keep synthetic music above the silence gate between kick transients."""
    times = np.arange(len(audio), dtype=np.float32) / sample_rate
    return audio + (0.01 * np.sin(2 * np.pi * 110 * times)).astype(np.float32)


class TestSyntheticAudioGeneration:
    def test_generate_120bpm_kick(self):
        audio = generate_synthetic_audio(duration_s=2.0, bpm=120, sample_rate=44100)
        assert len(audio) == 2 * 44100
        assert audio.dtype == np.float32
        assert np.max(np.abs(audio)) <= 1.0

    def test_generate_with_noise(self):
        audio = generate_synthetic_audio(duration_s=1.0, bpm=120, noise_level=0.1)
        # Should have some non-zero values throughout
        assert np.any(audio != 0)

    def test_generate_silence(self):
        audio = generate_synthetic_audio(duration_s=1.0, bpm=120, noise_level=0.0)
        # Should have beats but silence between
        assert np.max(np.abs(audio)) > 0  # Beats present


class TestBeatDetectorOnSynthetic:
    @pytest.fixture
    def config(self):
        return AudioConfig(
            device="synthetic",
            sample_rate=44100,
            fft_size=1024,
            hop_size=512,
        )

    def test_detect_120bpm_beats(self, config):
        """Test beat detection on 120 BPM synthetic audio (2 seconds = 4 beats)."""
        audio = add_tone_bed(
            generate_synthetic_audio(duration_s=2.0, bpm=120, sample_rate=config.sample_rate),
            config.sample_rate,
        )
        beats = _test_beat_detector_on_audio(audio, config, threshold=0.1)

        # Should detect ~4 beats (120 BPM = 2 beats/sec * 2 sec = 4)
        # Allow some tolerance for detection algorithm
        assert 3 <= len(beats) <= 6

        # Check timing - beats should be ~0.5s apart
        for i in range(1, len(beats)):
            interval = beats[i].time_s - beats[i-1].time_s
            assert 0.4 < interval < 0.7, f"Beat interval {interval:.3f}s out of range"

    def test_detect_60bpm_beats(self, config):
        """Test beat detection on 60 BPM (1 beat/sec)."""
        audio = add_tone_bed(
            generate_synthetic_audio(duration_s=3.0, bpm=60, sample_rate=config.sample_rate),
            config.sample_rate,
        )
        beats = _test_beat_detector_on_audio(audio, config, threshold=0.1)

        # Should detect ~3 beats
        assert 2 <= len(beats) <= 5

        for i in range(1, len(beats)):
            interval = beats[i].time_s - beats[i-1].time_s
            assert 0.8 < interval < 1.3, f"Beat interval {interval:.3f}s out of range"

    def test_no_false_beats_in_silence(self, config):
        """Test that silence produces no beats."""
        audio = np.zeros(44100, dtype=np.float32)  # 1 second silence
        beats = _test_beat_detector_on_audio(audio, config, threshold=0.1)
        assert len(beats) == 0

    def test_noise_does_not_trigger_beats(self, config):
        """Test that white noise alone doesn't trigger beats above threshold."""
        np.random.seed(42)
        audio = np.random.normal(0, 0.1, 44100).astype(np.float32)  # 1 second noise
        beats = _test_beat_detector_on_audio(audio, config, threshold=0.3)
        # With threshold 0.3, noise should not trigger beats
        assert len(beats) == 0

    def test_near_silence_loopback_noise_does_not_trigger_beats(self, config):
        """Relative flux in a silent monitor must not become fake, full-strength beats."""
        noise = np.random.default_rng(7).normal(
            0.0, 2e-5, config.sample_rate * 8
        ).astype(np.float32)

        beats = _test_beat_detector_on_audio(noise, config)

        assert beats == []

    def test_beat_strength_in_range(self, config):
        """Test that detected beat strength is in valid range [0, 1]."""
        audio = generate_synthetic_audio(
            duration_s=2.0, bpm=120, sample_rate=config.sample_rate
        )
        audio = add_tone_bed(audio, config.sample_rate)
        beats = _test_beat_detector_on_audio(audio, config, threshold=0.3)

        assert beats
        for beat in beats:
            assert 0.0 <= beat.strength <= 1.0
            assert beat.time_s >= 0.0
        assert any(beat.strength < 1.0 for beat in beats)

    def test_app_default_interval_filters_subbeat_flux_peaks(self, config):
        """The app's default detector should track a 120 BPM beat, not subdivisions."""
        audio = add_tone_bed(
            generate_synthetic_audio(
                duration_s=10.0, bpm=120, sample_rate=config.sample_rate
            ),
            config.sample_rate,
        )
        beats = []
        detector = BeatDetector(beats.append, config, threshold=0.3)

        for i in range(0, len(audio) - config.hop_size, config.hop_size):
            chunk = audio[i : i + config.hop_size]
            detector._process_audio_chunk(
                chunk, now=i / config.sample_rate, prefer_aubio=False
            )

        intervals = [
            beats[i].time_s - beats[i - 1].time_s for i in range(1, len(beats))
        ]
        assert 18 <= len(beats) <= 21
        assert all(0.4 <= interval <= 0.6 for interval in intervals)


class TestBeatDetectorClass:
    def test_pulse_fallback_selects_default_sink_monitor(self):
        inputs = [
            (9, {"name": "pulse", "max_input_channels": 32}),
            (10, {"name": "default", "max_input_channels": 2}),
        ]
        sources = [
            "alsa_input.usb_microphone",
            "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor",
            "alsa_output.usb_dac.analog-stereo.monitor",
        ]

        selected = _select_pulse_monitor(
            inputs,
            sources,
            "alsa_output.pci-0000_00_1f.3.analog-stereo",
        )

        assert selected == (9, "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor")

    def test_pulse_fallback_refuses_default_input_without_monitor_source(self):
        inputs = [(10, {"name": "default", "max_input_channels": 2})]

        assert _select_pulse_monitor(inputs, [], "") is None

    def test_auto_capture_keeps_monitor_source_until_stream_stops(self, monkeypatch):
        sink = "alsa_output.pci-0000_00_1f.3.analog-stereo"
        source = f"{sink}.monitor"
        device_list = [
            {"name": "pulse", "max_input_channels": 32},
            {"name": "default", "max_input_channels": 2},
        ]
        fake_sounddevice = ModuleType("sounddevice")
        fake_sounddevice.query_devices = lambda device=None: (
            device_list[device] if device is not None else device_list
        )
        detector = BeatDetector(lambda _: None, AudioConfig(device="auto"))
        detector._running = True
        detector._get_pulse_monitor_info = lambda: (sink, [source])
        stream_started = threading.Event()

        class FakeStream:
            def __init__(self, **kwargs):
                assert os.environ.get("PULSE_SOURCE") == source
                assert kwargs["device"] == 0

            def start(self):
                stream_started.set()

        fake_sounddevice.InputStream = FakeStream
        monkeypatch.setitem(sys.modules, "sounddevice", fake_sounddevice)
        monkeypatch.setenv("PULSE_SOURCE", "previous-source")

        thread = threading.Thread(target=detector._run)
        thread.start()
        assert stream_started.wait(timeout=1.0)
        assert os.environ.get("PULSE_SOURCE") == source
        detector._running = False
        thread.join(timeout=1.0)

        assert not thread.is_alive()
        assert os.environ["PULSE_SOURCE"] == "previous-source"

    def test_auto_selects_monitor_instead_of_default_capture(self):
        detector = BeatDetector(lambda _: None, AudioConfig(device="auto"))
        devices = [
            {"name": "default", "max_input_channels": 2},
            {"name": "PipeWire Monitor: Built-in Audio", "max_input_channels": 2},
        ]
        sd = SimpleNamespace(query_devices=lambda: devices)

        assert detector._find_monitor_device(sd) == 1

    def test_auto_does_not_fall_back_to_silent_default_capture(self):
        detector = BeatDetector(lambda _: None, AudioConfig(device="auto"))
        devices = [{"name": "default", "max_input_channels": 2}]
        sd = SimpleNamespace(query_devices=lambda: devices)

        assert detector._find_monitor_device(sd) is None

    def test_configured_input_can_select_name_or_index(self):
        devices = [
            {"name": "default", "max_input_channels": 2},
            {"name": "PipeWire Monitor: Built-in Audio", "max_input_channels": 2},
        ]
        sd = SimpleNamespace(query_devices=lambda: devices)

        by_name = BeatDetector(lambda _: None, AudioConfig(device="PipeWire Monitor"))
        by_index = BeatDetector(lambda _: None, AudioConfig(device="1"))

        assert by_name._find_monitor_device(sd) == 1
        assert by_index._find_monitor_device(sd) == 1

    def test_start_stop(self, config):
        """Test that detector can start and stop without error."""
        beats = []

        def on_beat(beat):
            beats.append(beat)

        detector = BeatDetector(on_beat, config, threshold=0.1)
        detector.start()
        time.sleep(0.1)
        detector.stop()

        # Should not crash
        assert True

    def test_synthetic_mode_with_config(self, config):
        """Test synthetic mode using AudioConfig(device='synthetic')."""
        beats = []

        def on_beat(beat):
            beats.append(beat)

        config = AudioConfig(device="synthetic", sample_rate=44100, fft_size=1024, hop_size=512)
        detector = BeatDetector(on_beat, config, threshold=0.1)
        detector.start()
        time.sleep(1.5)  # 120 BPM = 1 beat per 0.5s, wait for ~3 beats
        detector.stop()

        # Should have generated ~3 beats since device="synthetic"
        assert len(beats) >= 1

    def test_synthetic_mode_no_beats_when_not_configured(self, config):
        """Test that synthetic mode does NOT produce beats when device != synthetic."""
        beats = []

        def on_beat(beat):
            beats.append(beat)

        config = AudioConfig(device="auto", sample_rate=44100, fft_size=1024, hop_size=512)
        detector = BeatDetector(on_beat, config, threshold=0.1)
        detector.start()
        time.sleep(0.5)
        detector.stop()

        # Should NOT generate beats since device != synthetic
        assert len(beats) == 0
