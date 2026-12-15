#!/usr/bin/env python3
"""Check whether the configured Pulse/PipeWire capture receives audible playback.

Run while Spotify (or another player) is audibly playing a track:
    /usr/bin/python3 scripts/diagnose_audio_capture.py --seconds 10

The probe reports only routing names and aggregate levels; it does not save audio.
Exit codes: 0 = signal and beat events detected, 2 = near-silence during the probe,
3 = likely stereo-to-mono cancellation, 4 = capture setup failed, 5 = signal captured
but the app's detector emitted no beats.
"""

import argparse
import os
import statistics
import subprocess
import sys
import threading
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.audio_beat import AudioConfig, BeatDetector, _select_monitor_source, _select_pulse_monitor
from app.config import load_config


def pactl_output(*args: str) -> str:
    try:
        result = subprocess.run(
            ["pactl", *args], check=True, capture_output=True, text=True, timeout=2.0
        )
    except (OSError, subprocess.SubprocessError) as error:
        return f"unavailable ({type(error).__name__})"
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=10.0)
    args = parser.parse_args()
    if args.seconds <= 0 or args.seconds > 60:
        parser.error("--seconds must be between 0 and 60")

    settings = load_config()
    config = AudioConfig(
        device=settings.audio_device,
        sample_rate=settings.sample_rate,
        fft_size=settings.fft_size,
    )
    default_sink, monitor_sources = BeatDetector._get_pulse_monitor_info()
    selected_source = _select_monitor_source(monitor_sources, default_sink)
    print(f"[AudioProbe] configured_device={config.device!r}")
    print(f"[AudioProbe] default_sink={default_sink or 'unavailable'}")
    print(f"[AudioProbe] selected_monitor={selected_source or 'unavailable'}")
    print(f"[AudioProbe] pactl_default_sink={pactl_output('get-default-sink')}")

    previous_source = os.environ.get("PULSE_SOURCE")
    if selected_source and config.device.casefold() in ("auto", "pulse"):
        os.environ["PULSE_SOURCE"] = selected_source

    try:
        import sounddevice as sd

        beats = []
        detector = BeatDetector(beats.append, config, threshold=settings.beat_threshold)
        algorithm = "aubio" if detector._aubio_tempo is not None else "spectral-flux"
        print(
            f"[AudioProbe] detector={algorithm} threshold={settings.beat_threshold:.3f} "
            f"silence_rms={config.silence_rms:g} min_flux={config.min_flux:g}"
        )
        device_id = detector._find_monitor_device(sd)
        if device_id is None:
            input_devices = [
                (i, device)
                for i, device in enumerate(sd.query_devices())
                if device.get("max_input_channels", 0) > 0
            ]
            selected = _select_pulse_monitor(input_devices, monitor_sources, default_sink)
            if selected is not None:
                device_id, selected_source = selected
        if device_id is None:
            print("[AudioProbe] ERROR: no monitor capture input selected")
            return 4

        device = sd.query_devices(device_id)
        print(
            f"[AudioProbe] device={device_id} name={device.get('name', 'unknown')!r} "
            f"channels={config.channels} sample_rate={config.sample_rate}"
        )
        if selected_source:
            print(f"[AudioProbe] PULSE_SOURCE={selected_source}")

        levels: list[tuple[float, float, float]] = []
        callback_errors: list[str] = []
        lock = threading.Lock()

        def capture(indata, _frames, _time_info, status):
            if status:
                callback_errors.append(str(status))
            channel_rms = np.sqrt(np.mean(np.square(indata), axis=0))
            mono_rms = float(np.sqrt(np.mean(np.square(np.mean(indata, axis=1)))))
            detector._process_audio_chunk(np.mean(indata, axis=1), now=time.monotonic())
            with lock:
                levels.append((mono_rms, float(np.max(channel_rms)), float(np.mean(channel_rms))))

        print(f"[AudioProbe] measuring {args.seconds:g}s; keep music audibly playing")
        with sd.InputStream(
            device=device_id,
            samplerate=config.sample_rate,
            channels=config.channels,
            blocksize=config.hop_size,
            dtype="float32",
            callback=capture,
        ):
            time.sleep(args.seconds)

        with lock:
            samples = list(levels)
        if not samples:
            print("[AudioProbe] ERROR: capture stream delivered no samples")
            return 4

        mono = [sample[0] for sample in samples]
        per_channel = [sample[1] for sample in samples]
        print(
            f"[AudioProbe] mono_rms median={statistics.median(mono):.6f} "
            f"peak={max(mono):.6f}; "
            f"strongest_channel_rms median={statistics.median(per_channel):.6f} "
            f"peak={max(per_channel):.6f}; chunks={len(samples)}"
        )
        if callback_errors:
            print(f"[AudioProbe] callback_status={callback_errors[0]}")

        intervals = [
            beats[index].time_s - beats[index - 1].time_s
            for index in range(1, len(beats))
        ]
        median_interval = statistics.median(intervals) if intervals else 0.0
        print(
            f"[AudioProbe] detected_beats={len(beats)} "
            f"median_interval={median_interval:.3f}s "
            f"strengths={[round(beat.strength, 2) for beat in beats[:12]]}"
        )

        mono_median = statistics.median(mono)
        channel_median = statistics.median(per_channel)
        if channel_median >= config.silence_rms and mono_median < config.silence_rms:
            print("[AudioProbe] RESULT: channels contain audio, but mono downmix cancels it")
            return 3
        if mono_median < config.silence_rms:
            print("[AudioProbe] RESULT: selected monitor is near-silent during playback")
            return 2
        if not beats:
            print("[AudioProbe] RESULT: audio reaches the detector, but detector emits no beats")
            return 5
        print(f"[AudioProbe] RESULT: detector emitted {len(beats)} beat events")
        return 0
    except Exception as error:
        print(f"[AudioProbe] ERROR: {type(error).__name__}: {error}")
        return 4
    finally:
        if previous_source is None:
            os.environ.pop("PULSE_SOURCE", None)
        else:
            os.environ["PULSE_SOURCE"] = previous_source


if __name__ == "__main__":
    raise SystemExit(main())
