#!/usr/bin/env python3
"""
Tune beat detection parameters by sweeping thresholds against known-BPM audio.

Usage:
    python3 scripts/tune_beats.py --tapped-bpm 120 tuning/clip1.wav
"""

import argparse
import sys
import os
import numpy as np

# Add project to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.audio_beat import generate_synthetic_audio, _test_beat_detector_on_audio, AudioConfig


def analyze_clip(filepath: str, expected_bpm: float, sample_rate: int = 44100):
    """
    Analyze a single audio clip and report beat detection accuracy.
    """
    # Load audio file
    import wave
    with wave.open(filepath, 'rb') as wf:
        n_channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        n_frames = wf.getnframes()
        sample_rate = wf.getframerate()

        audio_data = wf.readframes(n_frames)
        audio = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0

        if n_channels > 1:
            audio = audio.reshape(-1, n_channels).mean(axis=1)

    # Test sweep of thresholds
    thresholds = np.linspace(0.05, 0.5, 20)
    min_flux_values = np.linspace(0.05, 0.5, 10)

    best_score = -1
    best_params = None
    best_beats = None

    for threshold in thresholds:
        for min_flux in min_flux_values:
            config = AudioConfig(
                device="synthetic",
                sample_rate=sample_rate,
                fft_size=1024,
                hop_size=512,
                min_flux=min_flux
            )

            try:
                beats = _test_beat_detector_on_audio(audio, AudioConfig(
                    device="synthetic",
                    sample_rate=sample_rate,
                    fft_size=1024,
                    hop_size=512,
                    min_flux=min_flux
                ), threshold=threshold)
            except TypeError:
                # _test_beat_detector_on_audio signature may be different
                from app.audio_beat import _test_beat_detector_on_audio as tbd
                beats = tbd(audio, AudioConfig(
                    device="synthetic",
                    sample_rate=sample_rate,
                    fft_size=1024,
                    hop_size=512,
                    min_flux=min_flux
                ), threshold=threshold)

            # Count beats
            if len(beats) == 0:
                score = 0
            else:
                # Calculate expected interval
                expected_interval = 60.0 / expected_bpm
                intervals = [beats[i].time_s - beats[i-1].time_s for i in range(1, len(beats))]

                if intervals:
                    median_interval = np.median(intervals)
                    # Score: how close median interval is to expected
                    error = abs(median_interval - expected_interval) / expected_interval
                    score = 1.0 - min(error, 1.0)
                else:
                    score = 0

            if score > best_score:
                best_score = score
                best_params = (threshold, min_flux)
                best_beats = beats

    return best_score, best_params, best_beats


def main():
    parser = argparse.ArgumentParser(description="Tune beat detection parameters")
    parser.add_argument("--tapped-bpm", type=float, required=True, help="Expected BPM (what you tapped)")
    parser.add_argument("filepath", type=str, help="Path to audio file (WAV)")

    args = parser.parse_args()

    print(f"Analyzing {args.filepath} with expected BPM: {args.tapped_bpm}")

    # Load audio
    import wave
    with wave.open(args.filepath, 'rb') as wf:
        n_channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        n_frames = wf.getnframes()
        sample_rate = wf.getframerate()

        audio_data = wf.readframes(n_frames)
        audio = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0

        if n_channels > 1:
            audio = audio.reshape(-1, n_channels).mean(axis=1)

    # Sweep parameters
    thresholds = np.linspace(0.05, 0.5, 20)
    min_flux_values = np.linspace(0.05, 0.5, 10)

    best_score = -1
    best_params = None

    print("Sweeping parameters...")
    for threshold in thresholds:
        for min_flux in min_flux_values:
            config = type('Config', (), {
                'sample_rate': 44100,
                'fft_size': 1024,
                'hop_size': 512,
                'min_flux': min_flux
            })()

            from app.audio_beat import _test_beat_detector_on_audio as tbd
            beats = tbd(audio, type('Config', (), {
                'sample_rate': 44100,
                'fft_size': 1024,
                'hop_size': 512,
                'min_flux': min_flux
            })(), threshold=threshold)

            # Count beats and evaluate
            if len(beats) == 0:
                score = 0
            else:
                expected_interval = 60.0 / args.tapped_bpm
                intervals = [beats[i].time_s - beats[i-1].time_s for i in range(1, len(beats))]

                if intervals:
                    median_interval = np.median(intervals)
                    error = abs(median_interval - expected_interval) / expected_interval
                    score = 1.0 - min(error, 1.0)
                else:
                    score = 0

            if score > best_score:
                best_score = score
                best_params = (threshold, min_flux)

    print(f"\nBest parameters:")
    print(f"  Threshold: {best_params[0]:.3f}")
    print(f"  Min flux: {best_params[1]:.3f}")
    print(f"  Score: {best_score:.2%}")

    # Suggest config
    print(f"\nSuggested config.toml update:")
    print(f"[audio]")
    print(f"flux_band = \"full\"")
    print(f"[glow]")
    print(f"min_flux = {best_params[1]:.2f}")


if __name__ == "__main__":
    main()