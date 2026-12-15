#!/usr/bin/env python3
"""
Record reference audio from PipeWire monitor for beat detection tuning.

Usage:
    python3 scripts/record_reference.py --duration 30 --output tuning/clip1.wav
"""

import argparse
import sys
import wave
import threading
import time


def record_audio(duration_s: float, sample_rate: int = 44100, channels: int = 2, device: str = "auto"):
    """
    Record audio from the system monitor device.
    """
    try:
        import sounddevice as sd
    except ImportError:
        print("Error: sounddevice not installed. Install with: pip install sounddevice")
        sys.exit(1)

    # Find monitor device
    import sounddevice as sd
    devices = sd.query_devices()
    device_id = None

    for i, dev in enumerate(devices):
        if 'monitor' in dev.get('name', '').lower() and dev.get('max_input_channels', 0) > 0:
            device_id = i
            break

    if device_id is None:
        device_id = sd.default.device[0]
        if device_id < 0:
            raise RuntimeError("No input device available")

    print(f"Recording from device {device_id} for {duration_s} seconds...")

    # Record audio
    audio_data = sd.rec(
        int(duration_s * sample_rate),
        samplerate=sample_rate,
        channels=channels,
        device=device_id,
        dtype='float32'
    )

    # Show progress
    for i in range(int(duration_s)):
        time.sleep(1)
        if (i + 1) % 5 == 0:
            print(f"  {i + 1}/{duration_s} seconds recorded...")

    sd.wait()
    print("Recording complete!")

    # Convert to mono
    if channels > 1:
        audio = np.mean(audio_data, axis=1)
    else:
        audio = audio_data[:, 0]

    # Normalize
    max_val = np.max(np.abs(audio))
    if max_val > 0:
        audio = audio / max_val * 0.9

    return audio.astype(np.float32)


def save_wav(audio: np.ndarray, output_path: str, sample_rate: int = 44100):
    """Save audio as WAV file."""
    import os
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # Convert to 16-bit PCM
    audio_int16 = (audio * 32767).astype(np.int16)

    with wave.open(output_path, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_int16.tobytes())

    print(f"Saved to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Record reference audio for beat detection tuning")
    parser.add_argument("--duration", type=float, default=30.0, help="Recording duration in seconds")
    parser.add_argument("--sample-rate", type=int, default=44100, help="Sample rate")
    parser.add_argument("--channels", type=int, default=2, help="Input channels")
    parser.add_argument("--output", type=str, required=True, help="Output WAV file path")

    args = parser.parse_args()

    print(f"Recording {args.duration}s audio at {args.sample_rate}Hz...")

    try:
        import sounddevice as sd
        import numpy as np
    except ImportError:
        print("Error: sounddevice not installed. Install with: pip install sounddevice")
        sys.exit(1)

    try:
        audio = record_audio(
            duration_s=args.duration,
            sample_rate=args.sample_rate,
            channels=args.channels
        )

        save_wav(audio, args.output)
        print(f"Done! Duration: {len(audio)/44100:.1f}s")

    except ImportError:
        print("Error: sounddevice not installed. Install with: pip install sounddevice")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()