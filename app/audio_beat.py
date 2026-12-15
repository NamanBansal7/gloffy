"""
Audio beat detection using PipeWire monitor capture with aubio/librosa.
"""

import os
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

try:
    import aubio
    AUBIO_AVAILABLE = True
except ImportError:
    AUBIO_AVAILABLE = False

try:
    import librosa
    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False

from app.contracts import BeatEvent


def _select_pulse_monitor(input_devices, monitor_sources, default_sink):
    """Select PortAudio's Pulse input and the active output's monitor source."""
    pulse_device = next(
        (
            index
            for index, device in input_devices
            if "pulse" in str(device.get("name", "")).casefold()
            and device.get("max_input_channels", 0) > 0
        ),
        None,
    )
    if pulse_device is None:
        return None

    source = _select_monitor_source(monitor_sources, default_sink)
    if source is None:
        return None
    return pulse_device, source


def _select_monitor_source(monitor_sources, default_sink):
    monitors = [source for source in monitor_sources if source.casefold().endswith(".monitor")]
    if not monitors:
        return None
    preferred = f"{default_sink}.monitor" if default_sink else ""
    return preferred if preferred in monitors else monitors[0]


@dataclass
class AudioConfig:
    """Audio capture configuration."""
    device: str = "auto"
    sample_rate: int = 44100
    fft_size: int = 1024
    hop_size: int = 512
    channels: int = 2
    silence_rms: float = 1e-4
    min_flux: float = 0.2
    flux_band: str = "full"  # "full" | "low"
    bass_cutoff_hz: int = 150


class BeatDetector:
    """
    Detects beats from audio stream using aubio (preferred) or librosa fallback.
    """

    def __init__(
        self,
        on_beat: Callable[[BeatEvent], None],
        config: AudioConfig,
        threshold: float = 0.3,
        min_interval_s: float = 0.3,  # Minimum time between beats (300ms = 200 BPM max)
    ):
        self.on_beat = on_beat
        self.config = config
        self.threshold = threshold
        self.min_interval_s = min_interval_s
        self.on_error: Optional[Callable[[str], None]] = None

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stream = None

        # Beat detection state
        self._prev_spectrum: Optional[np.ndarray] = None
        self._last_beat_time: float = 0.0
        self._spectral_flux_history: list[float] = []
        self._history_size = 43  # ~1 second at 43Hz update rate
        self._debug_last_audio_log = 0.0
        self._chunk_count = 0

        # Initialize aubio tempo detector if available
        self._aubio_tempo = None
        if AUBIO_AVAILABLE:
            self._init_aubio()

    def _init_aubio(self):
        """Initialize aubio tempo detector."""
        try:
            self._aubio_tempo = aubio.tempo(
                "default",
                self.config.fft_size,
                self.config.hop_size,
                self.config.sample_rate
            )
        except Exception as e:
            print(f"[BeatDetector] Failed to initialize aubio: {e}")
            self._aubio_tempo = None

    def start(self):
        """Start beat detection in background thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop beat detection."""
        self._running = False
        if self._stream:
            try:
                self._stream.close()
            except Exception:
                pass
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run(self):
        """Main audio capture and processing loop."""
        if self.config.device == "synthetic":
            self._run_synthetic()
            return

        previous_pulse_source = os.environ.get("PULSE_SOURCE")
        if str(self.config.device).strip().casefold() in ("auto", "pulse"):
            pulse_info = self._get_pulse_monitor_info()
        else:
            pulse_info = "", []
        default_sink, monitor_sources = pulse_info
        pulse_monitor_source = _select_monitor_source(monitor_sources, default_sink)
        try:
            # PulseAudio reads PULSE_SOURCE when its client context is created,
            # so set it before importing/querying PortAudio's Pulse backend.
            if pulse_monitor_source:
                os.environ["PULSE_SOURCE"] = pulse_monitor_source
            import sounddevice as sd

            device_id = self._find_monitor_device(sd)
            if device_id is None:
                devices = sd.query_devices()
                input_devices = [
                    (index, device)
                    for index, device in enumerate(devices)
                    if device.get("max_input_channels", 0) > 0
                ]
                selected = _select_pulse_monitor(input_devices, pulse_info[1], pulse_info[0])
                if selected is not None:
                    device_id, pulse_monitor_source = selected
            if device_id is None:
                print("[BeatDetector] No system-audio monitor/loopback input found")
                devices = sd.query_devices()
                inputs = [(i, d) for i, d in enumerate(devices) if d.get("max_input_channels", 0) > 0]
                print(self._format_input_devices(inputs))
                return

            device_info = sd.query_devices(device_id)
            algorithm = "aubio" if self._aubio_tempo is not None else "spectral-flux"
            source_label = f"; monitor_source={pulse_monitor_source}" if pulse_monitor_source else ""
            print(
                f"[BeatDetector] Using device {device_id} "
                f"({device_info.get('name', 'unknown')}){source_label}; algorithm={algorithm}"
            )
            self._stream = sd.InputStream(
                device=device_id,
                samplerate=self.config.sample_rate,
                channels=self.config.channels,
                blocksize=self.config.hop_size,
                dtype='float32',
                callback=self._audio_callback,
            )
            self._stream.start()
            # Keep PULSE_SOURCE set for the lifetime of the stream. The Pulse
            # client can finish establishing its monitor connection after
            # start() returns, so restoring it here can silently route capture
            # back to the default (usually microphone) source.
            while self._running and self._stream is not None:
                time.sleep(0.1)
        except Exception as e:
            # Sounddevice not available - only use synthetic mode if explicitly configured
            if self.config.device == "synthetic":
                print("[BeatDetector] sounddevice not available, running synthetic")
                self._run_synthetic()
            else:
                print(f"[BeatDetector] sounddevice error: {e}")
                if self.on_error:
                    self.on_error(f"sounddevice not available: {e}")
        finally:
            if previous_pulse_source is None:
                os.environ.pop("PULSE_SOURCE", None)
            else:
                os.environ["PULSE_SOURCE"] = previous_pulse_source

    def _find_monitor_device(self, sd) -> Optional[int]:
        """Find a loopback input, or honor a device name/index from config."""
        devices = sd.query_devices()
        configured = str(self.config.device).strip()
        input_devices = [
            (index, dev)
            for index, dev in enumerate(devices)
            if dev.get('max_input_channels', 0) > 0
        ]

        if configured.lower() not in ("auto", "synthetic"):
            if configured.isdigit():
                device_id = int(configured)
                if any(index == device_id for index, _ in input_devices):
                    return device_id
            else:
                needle = configured.casefold()
                for index, dev in input_devices:
                    if needle in str(dev.get('name', '')).casefold():
                        return index
            print(f"[BeatDetector] Configured input {configured!r} was not found")
            print(self._format_input_devices(input_devices))
            return None

        for index, dev in input_devices:
            name = str(dev.get('name', '')).casefold()
            if 'monitor' in name or 'loopback' in name:
                return index

        return None

    @staticmethod
    def _get_pulse_monitor_info():
        """Return default sink and source names from the user's Pulse server."""
        try:
            default_sink = subprocess.run(
                ["pactl", "get-default-sink"],
                check=True,
                capture_output=True,
                text=True,
                timeout=2.0,
            ).stdout.strip()
            source_output = subprocess.run(
                ["pactl", "list", "short", "sources"],
                check=True,
                capture_output=True,
                text=True,
                timeout=2.0,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            return "", []

        source_names = [
            fields[1]
            for line in source_output.splitlines()
            if len(fields := line.split()) >= 2
        ]
        return default_sink, source_names

    @staticmethod
    def _format_input_devices(input_devices) -> str:
        if not input_devices:
            return "[BeatDetector] Available capture inputs: none"
        devices = "; ".join(
            f"{index}: {dev.get('name', 'unknown')}"
            for index, dev in input_devices
        )
        return f"[BeatDetector] Available capture inputs: {devices}"

    def _audio_callback(self, indata, frames, time_info, status):
        """Process audio callback from sounddevice."""
        if status:
            print(f"[BeatDetector] Stream status: {status}")

        # Convert to mono
        if indata.shape[1] > 1:
            mono = np.mean(indata, axis=1)
        else:
            mono = indata[:, 0]

        now = time.monotonic()
        rms = self._process_audio_chunk(mono, now=now)
        if now - self._debug_last_audio_log >= 5.0:
            print(f"[BeatDetector] Input RMS={rms:.5f} stream_status={status or 'ok'}")
            self._debug_last_audio_log = now

    def _process_audio_chunk(
        self,
        audio: np.ndarray,
        now: Optional[float] = None,
        prefer_aubio: bool = True,
    ) -> float:
        """Gate silence and feed audible chunks into the selected beat detector."""
        rms = float(np.sqrt(np.mean(np.square(audio))))
        if rms < self.config.silence_rms:
            self._prev_spectrum = None
            self._spectral_flux_history.clear()
            self._chunk_count = 0
            return rms

        spectrum = self._compute_fft(audio)
        # Detect beat using aubio if available, else fallback
        if prefer_aubio and self._aubio_tempo is not None:
            self._detect_beat_aubio(audio, now=now)
        else:
            self._detect_beat_fallback(spectrum, now=now)
        return rms

    def _compute_fft(self, audio: np.ndarray) -> np.ndarray:
        """Compute magnitude spectrum."""
        # Apply window
        windowed = audio * np.hanning(len(audio))
        # FFT
        fft = np.fft.rfft(windowed, n=self.config.fft_size)
        # Magnitude
        magnitude = np.abs(fft)
        return magnitude

    def _detect_beat_aubio(self, audio: np.ndarray, now: Optional[float] = None):
        """Detect beat using aubio tempo detector."""
        if self._aubio_tempo is None:
            return

        # aubio expects float32
        audio_f32 = audio.astype(np.float32)

        # Get beat detection result
        is_beat = self._aubio_tempo(audio_f32)
        if is_beat:
            # Get beat confidence
            confidence = self._aubio_tempo.get_confidence()
            bpm = self._aubio_tempo.get_bpm()

            now = time.monotonic() if now is None else now
            if now - self._last_beat_time > self.min_interval_s:
                strength = min(1.0, confidence) if confidence > 0 else 0.5
                beat = BeatEvent(time_s=now, strength=strength)
                self.on_beat(beat)
                self._last_beat_time = now

    def _detect_beat_fallback(self, spectrum: np.ndarray, now: Optional[float] = None):
        """Fallback beat detection using spectral flux."""
        if self._prev_spectrum is None:
            self._prev_spectrum = spectrum
            return

        # Spectral flux: sum of positive differences
        flux = np.sum(np.maximum(0, spectrum - self._prev_spectrum))
        self._prev_spectrum = spectrum

        # Normalize by spectrum energy
        energy = np.sum(spectrum)
        if energy > 0:
            normalized_flux = flux / energy
        else:
            normalized_flux = 0.0

        # Skip the first few chunks to avoid initialization transient
        self._chunk_count += 1
        if self._chunk_count < 10:
            return

        # Add to history
        self._spectral_flux_history.append(normalized_flux)
        if len(self._spectral_flux_history) > self._history_size:
            self._spectral_flux_history.pop(0)

        # Need enough history
        if len(self._spectral_flux_history) < 30:
            return

        history_arr = np.array(self._spectral_flux_history)

        # Check for local maximum (peak in flux)
        is_local_max = False
        if len(history_arr) >= 7:
            is_local_max = all(normalized_flux > history_arr[-i] for i in range(2, 8))

        # Adaptive threshold: median + 3 * MAD of stable baseline (exclude recent peaks)
        baseline = history_arr[-40:-10]
        if len(baseline) < 15:
            return

        median_flux = np.median(baseline)
        mad = np.median(np.abs(baseline - median_flux))
        robust_std = mad * 1.4826

        # Threshold is max of configured threshold and adaptive
        dynamic_threshold = max(self.threshold, median_flux + 3.0 * robust_std)

        # Also require minimum absolute flux
        min_absolute_flux = self.config.min_flux

        now = time.monotonic() if now is None else now
        if (normalized_flux > dynamic_threshold and
                normalized_flux > self.config.min_flux and
                is_local_max and
                now - self._last_beat_time > self.min_interval_s):

            # Beat detected!
            excess = max(0.0, normalized_flux / (dynamic_threshold + 1e-6) - 1.0)
            strength = min(1.0, 0.2 + excess / 3.0 * 0.8)
            beat = BeatEvent(time_s=now, strength=strength)
            self.on_beat(beat)
            self._last_beat_time = now

    def _run_synthetic(self):
        """Synthetic beat generation for testing without audio hardware."""
        print("[BeatDetector] Running in synthetic mode")
        bpm = 120
        interval = 60.0 / bpm
        next_beat = time.monotonic() + interval

        while self._running:
            now = time.monotonic()
            if now >= next_beat:
                beat = BeatEvent(time_s=now, strength=0.8)
                self.on_beat(beat)
                next_beat += interval
            time.sleep(0.01)


def generate_synthetic_audio(
    duration_s: float,
    bpm: float = 120,
    sample_rate: int = 44100,
    noise_level: float = 0.0,
) -> np.ndarray:
    """
    Generate synthetic audio for testing beat detection.

    Args:
        duration_s: Duration in seconds
        bpm: Beats per minute for kick drum
        sample_rate: Sample rate
        noise_level: White noise level (0.0 to 1.0)

    Returns:
        Audio array (mono, float32)
    """
    t = np.arange(int(duration_s * sample_rate)) / sample_rate
    audio = np.zeros_like(t)

    # Generate kick drum at each beat - more sustained kick for better detection
    beat_interval = 60.0 / bpm
    num_beats = int(duration_s / beat_interval) + 1

    for i in range(num_beats):
        beat_time = i * beat_interval
        if beat_time >= duration_s:
            break

        # Kick drum: longer sustained kick with more frequency content
        kick_start = int(beat_time * sample_rate)
        kick_duration = int(0.2 * sample_rate)  # 200ms - longer for better detection
        kick_end = min(kick_start + kick_duration, len(audio))

        if kick_start < kick_end:
            kick_t = np.arange(kick_end - kick_start) / sample_rate
            # Sustained kick with multiple frequency components for better spectral flux
            kick = (
                np.exp(-kick_t * 50) * 1.0 +           # Sub-bass (slow decay)
                np.exp(-kick_t * 100) * 0.5 +          # Mid-bass
                np.exp(-kick_t * 200) * 0.3            # Punch (fast decay)
            )
            audio[kick_start:kick_end] += kick

    # Add noise
    if noise_level > 0:
        audio += np.random.normal(0, noise_level, len(audio))

    # Normalize
    max_val = np.max(np.abs(audio))
    if max_val > 0:
        audio = audio / max_val * 0.9

    return audio.astype(np.float32)


def _test_beat_detector_on_audio(audio: np.ndarray, config: AudioConfig, threshold: float = 0.3, min_interval_s: float = 0.3) -> list[BeatEvent]:
    """
    Test beat detector on pre-recorded audio (headless).

    Uses audio position as simulated time (i / sample_rate).

    Returns list of detected beats.
    """
    beats = []

    def on_beat(beat: BeatEvent):
        beats.append(beat)

    detector = BeatDetector(on_beat, config, threshold, min_interval_s)

    # Process audio in chunks using audio position as simulated time
    hop_size = config.hop_size
    for i in range(0, len(audio) - hop_size, hop_size):
        chunk = audio[i:i + hop_size]
        if len(chunk) < hop_size:
            break

        simulated_time = i / config.sample_rate
        # Use spectral flux fallback for consistent beat detection results
        # aubio tempo detection is unreliable with synthetic kick drum audio
        detector._process_audio_chunk(chunk, now=simulated_time, prefer_aubio=False)

    return beats
