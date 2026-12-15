"""
Frozen dataclasses - the contract between all modules.
Every agent codes against these. Do not modify without consensus.
"""

from dataclasses import dataclass, field
from typing import Literal
from time import monotonic


@dataclass(frozen=True, slots=True)
class NowPlaying:
    """Current track metadata from MPRIS player."""
    track: str
    artist: str
    album: str
    duration_s: float
    position_s: float
    playing: bool
    source: Literal["spotify", "other"]
    cover_url: str = ""
    timestamp_monotonic: float = field(default_factory=monotonic)

    def __post_init__(self):
        if self.duration_s < 0:
            raise ValueError("duration_s must be >= 0")
        if self.position_s < 0:
            raise ValueError("position_s must be >= 0")
        if self.position_s > self.duration_s and self.duration_s > 0:
            raise ValueError("position_s cannot exceed duration_s")

    def position_at(self, now_monotonic: float | None = None) -> float:
        """Estimate the current playback position from the latest MPRIS sample."""
        if not self.playing:
            return self.position_s
        elapsed_s = max(
            (monotonic() if now_monotonic is None else now_monotonic)
            - self.timestamp_monotonic,
            0.0,
        )
        position_s = self.position_s + elapsed_s
        if self.duration_s > 0:
            position_s = min(position_s, self.duration_s)
        return position_s


@dataclass(frozen=True, slots=True)
class LyricLine:
    """Single timestamped lyric line."""
    time_s: float
    text: str

    def __post_init__(self):
        if self.time_s < 0:
            raise ValueError("time_s must be >= 0")
        if not self.text:
            raise ValueError("text cannot be empty")


@dataclass(frozen=True, slots=True)
class Lyrics:
    """Full lyrics for a track."""
    track_key: str  # "artist - track" normalized
    lines: tuple[LyricLine, ...]
    source: Literal["lrclib", "embedded", "fallback"]

    def __post_init__(self):
        if not self.lines:
            raise ValueError("lines cannot be empty")
        # Ensure sorted by time
        times = [line.time_s for line in self.lines]
        if times != sorted(times):
            raise ValueError("lines must be sorted by time_s")


@dataclass(frozen=True, slots=True)
class BeatEvent:
    """Single detected beat."""
    time_s: float
    strength: float  # 0.0 to 1.0

    def __post_init__(self):
        if self.time_s < 0:
            raise ValueError("time_s must be >= 0")
        if not 0.0 <= self.strength <= 1.0:
            raise ValueError("strength must be in [0.0, 1.0]")


@dataclass(frozen=True, slots=True)
class Palette:
    """Color palette extracted from cover art."""
    colors: tuple[str, ...]  # Hex strings like "#ff6600"

    def __post_init__(self):
        if not 2 <= len(self.colors) <= 5:
            raise ValueError("colors must have 2 to 5 entries")
        for c in self.colors:
            if not (c.startswith("#") and len(c) == 7):
                raise ValueError(f"Invalid color format: {c}, expected #RRGGBB")


@dataclass(frozen=True, slots=True)
class Settings:
    """Application settings loaded from config.toml."""

    # Overlay behavior
    lyric_position: Literal["bottom", "top", "center"] = "center"
    lyric_font_size: int = 36
    lyric_font_family: str = "Sans"
    lyric_color: str = "#ffffff"
    lyric_shadow: bool = True
    lyric_transition: Literal["cascade", "wall", "blur", "fisheye"] = "cascade"

    # Glow behavior
    glow_enabled: bool = True
    glow_style: Literal["plasma"] = "plasma"
    glow_position: Literal["left", "right", "both"] = "both"
    glow_width_px: int = 18
    glow_intensity: float = 0.65
    glow_colors: tuple[str, ...] = ("#ff6600", "#ff3300")
    beat_threshold: float = 0.3

    # Audio
    audio_device: str = "auto"  # PipeWire monitor source
    fft_size: int = 1024
    sample_rate: int = 44100

    # LRCLIB
    lrclib_user_agent: str = "lyric-glow-overlay/0.1.0 (https://github.com/example/lyric-glow-overlay)"
    lrclib_cache_dir: str = "~/.cache/lyric-glow-overlay/lrclib"
    lrclib_timeout_s: float = 10.0

    # General
    update_interval_ms: int = 50  # Main loop tick
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @classmethod
    def from_toml(cls, data: dict) -> "Settings":
        """Create Settings from TOML dict, with validation."""
        # Filter to known fields
        known = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in known}
        # Migrate known previous effects to the new album-colored plasma rim.
        legacy_glow_styles = {"liquid", "cloud", "morph", "spectrum"}
        if filtered.get("glow_style") in legacy_glow_styles:
            filtered["glow_style"] = "plasma"
        elif filtered.get("glow_style") not in (None, "plasma"):
            raise ValueError("glow_style must be plasma")
        lyric_transition = filtered.get("lyric_transition")
        if lyric_transition not in (None, "cascade", "wall", "blur", "fisheye"):
            raise ValueError("lyric_transition must be cascade, wall, blur, or fisheye")
        return cls(**filtered)


# Event Bus Signal Names (Qt Signals)
# These are emitted by worker threads, received on main thread
class Signals:
    """Qt signal names for the event bus. Widgets connect to these."""
    NOW_PLAYING_CHANGED = "nowPlayingChanged"
    LYRIC_LINE_CHANGED = "lyricLineChanged"
    BEAT_DETECTED = "beat"
    PALETTE_CHANGED = "paletteChanged"
    ERROR_OCCURRED = "errorOccurred"
