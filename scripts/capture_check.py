#!/usr/bin/env python3
"""
Manual audio capture verification script.
Run this to verify PipeWire monitor capture and beat detection.

Usage:
    python3 scripts/capture_check.py
"""

import sys
import time
import numpy as np

# Add project to path
sys.path.insert(0, '/home/naman/lyric-glow-overlay')

from app.audio_beat import BeatDetector, AudioConfig, generate_synthetic_audio


def test_synthetic_audio():
    """Test beat detector with synthetic audio."""
    print("=" * 60)
    print("TEST 1: Synthetic Audio Beat Detection")
    print("=" * 60)

    config = AudioConfig(sample_rate=44100, fft_size=1024, hop_size=512)

    # Generate 10 seconds of 120 BPM audio
    audio = generate_synthetic_audio(duration_s=10.0, bpm=120, sample_rate=44100, noise_level=0.0)

    beats = []

    def on_beat(beat):
        beats.append(beat)
        print(f"  Beat at t={beat.time_s:.3f}s, strength={beat.strength:.3f}")

    # Test with simulated time
    detector = BeatDetector(on_beat, config, threshold=0.1)

    import time as time_module
    original_monotonic = time_module.monotonic

    class MockTime:
        def __init__(self):
            self.current = 0.0
        def monotonic(self):
            return self.current

    mock_time = MockTime()
    time_module.monotonic = mock_time.monotonic

    try:
        hop_size = config.hop_size
        for i in range(0, len(audio) - hop_size, hop_size):
            chunk = audio[i:i + hop_size]
            if len(chunk) < hop_size:
                break

            spectrum = detector._compute_fft(chunk)
            mock_time.current = i / config.sample_rate
            detector._detect_beat(spectrum)

        print(f"\nTotal beats detected: {len(beats)}")
        expected = 20  # 120 BPM = 2 beats/sec * 10 sec
        print(f"Expected: ~{expected} beats")
        if abs(len(beats) - expected) <= 3:
            print("PASS: Beat count within tolerance")
        else:
            print("FAIL: Beat count outside tolerance")

    finally:
        time_module.monotonic = original_monotonic


def test_live_capture():
    """Test live audio capture from PipeWire monitor."""
    print("\n" + "=" * 60)
    print("TEST 2: Live PipeWire Monitor Capture")
    print("=" * 60)

    try:
        import sounddevice as sd

        # List available devices
        print("Available input devices:")
        devices = sd.query_devices()
        for i, dev in enumerate(devices):
            if dev['max_input_channels'] > 0:
                print(f"  [{i}] {dev['name']} (ch={dev['max_input_channels']}, sr={dev['default_samplerate']})")

        # Find monitor device
        monitor_id = None
        for i, dev in enumerate(devices):
            if 'monitor' in dev['name'].lower() and dev['max_input_channels'] > 0:
                monitor_id = i
                print(f"\nUsing monitor device [{i}]: {dev['name']}")
                break

        if monitor_id is None:
            print("\nNo monitor device found! Trying default input...")
            monitor_id = sd.default.device[0]

        if monitor_id is None or monitor_id < 0:
            print("No input device available")
            return

        # Test capture for 5 seconds
        print("\nCapturing 5 seconds of audio...")
        config = AudioConfig(sample_rate=44100, fft_size=1024, hop_size=512)

        beats = []

        def on_beat(beat):
            beats.append(beat)
            print(f"  Beat at t={beat.time_s:.3f}s, strength={beat.strength:.3f}")

        detector = BeatDetector(on_beat, config, threshold=0.15)

        # Capture audio
        duration = 5.0
        sample_rate = config.sample_rate
        hop_size = config.hop_size

        with sd.InputStream(
            device=monitor_id,
            samplerate=sample_rate,
            channels=2,
            blocksize=hop_size,
            dtype='float32',
        ) as stream:
            start_time = time.monotonic()
            chunks_processed = 0

            while time.monotonic() - start_time < duration:
                data, overflowed = stream.read(hop_size)
                if overflowed:
                    print("  Buffer overflow!")

                # Convert to mono
                if data.shape[1] > 1:
                    mono = np.mean(data, axis=1)
                else:
                    mono = data[:, 0]

                spectrum = detector._compute_fft(mono)
                detector._detect_beat(spectrum)
                chunks_processed += 1

        print(f"\nChunks processed: {chunks_processed}")
        print(f"Beats detected: {len(beats)}")

        if len(beats) > 0:
            print("PASS: Live capture and beat detection working")
        else:
            print("No beats detected (may be silent or threshold too high)")

    except ImportError:
        print("sounddevice not installed")
    except Exception as e:
        print(f"Live capture failed: {e}")


def test_noise_floor():
    """Test beat detection on silence and noise."""
    print("\n" + "=" * 60)
    print("TEST 3: Noise Floor / False Positives")
    print("=" * 60)

    config = AudioConfig(sample_rate=44100, fft_size=1024, hop_size=512)

    # Silence
    print("Testing 3 seconds of silence...")
    silence = np.zeros(3 * 44100, dtype=np.float32)

    beats = []
    def on_beat(beat):
        beats.append(beat)

    detector = BeatDetector(on_beat, config, threshold=0.3)

    import time as time_module
    original_monotonic = time_module.monotonic

    class MockTime:
        def __init__(self):
            self.current = 0.0
        def monotonic(self):
            return self.current

    mock_time = MockTime()
    time_module.monotonic = mock_time.monotonic

    try:
        hop_size = config.hop_size
        for i in range(0, len(silence) - hop_size, hop_size):
            chunk = silence[i:i + hop_size]
            spectrum = detector._compute_fft(chunk)
            mock_time.current = i / config.sample_rate
            detector._detect_beat(spectrum)

        print(f"  Silence beats: {len(beats)}")
        if len(beats) == 0:
            print("  PASS: No false positives on silence")
        else:
            print("  FAIL: False positives on silence")

        # White noise
        print("\nTesting 3 seconds of white noise...")
        np.random.seed(42)
        noise = np.random.normal(0, 0.05, 3 * 44100).astype(np.float32)

        beats = []
        detector = BeatDetector(on_beat, config, threshold=0.3)
        mock_time.current = 0.0

        for i in range(0, len(noise) - hop_size, hop_size):
            chunk = noise[i:i + hop_size]
            spectrum = detector._compute_fft(chunk)
            mock_time.current = i / config.sample_rate
            detector._detect_beat(spectrum)

        print(f"  Noise beats: {len(beats)}")
        if len(beats) == 0:
            print("  PASS: No false positives on noise")
        else:
            print("  Some detections on noise (may be acceptable)")

    finally:
        time_module.monotonic = original_monotonic


def main():
    print("Lyric Glow Overlay - Audio Capture Verification")
    print("=" * 60)

    test_synthetic_audio()
    test_noise_floor()
    test_live_capture()

    print("\n" + "=" * 60)
    print("VERIFICATION COMPLETE")
    print("=" * 60)
    print("\nIf all tests pass, audio capture and beat detection are working.")
    print("If live capture fails, check:")
    print("  - PipeWire is running: systemctl --user status pipewire")
    print("  - Monitor source exists: pactl list sources | grep monitor")
    print("  - Spotify is playing audio")
    print("  - Try adjusting beat_threshold in config.toml")


if __name__ == "__main__":
    main()