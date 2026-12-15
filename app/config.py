"""
Configuration loading from config.toml with defaults.
"""

import os
from pathlib import Path

import tomllib

from app.contracts import Settings

DEFAULT_CONFIG = """
# lyric-glow-overlay configuration
# Copy to ~/.config/lyric-glow-overlay/config.toml and modify

[overlay]
lyric_position = "center"      # "bottom", "top", "center"
lyric_font_size = 36
lyric_font_family = "Sans"
lyric_color = "#ffffff"
lyric_shadow = true
lyric_transition = "cascade"  # "cascade", "wall", "blur", "fisheye"

[glow]
enabled = true
style = "plasma"                # album-colored plasma rim
position = "both"              # "left", "right", "both"
width_px = 18
intensity = 0.65
colors = ["#ff6600", "#ff3300"]
beat_threshold = 0.3

[audio]
device = "auto"                # "auto" finds a monitor; otherwise input device name or index
fft_size = 1024
sample_rate = 44100

[lrclib]
user_agent = "lyric-glow-overlay/0.1.0 (https://github.com/example/lyric-glow-overlay)"
cache_dir = "~/.cache/lyric-glow-overlay/lrclib"
timeout_s = 10.0

[general]
update_interval_ms = 50
log_level = "INFO"             # "DEBUG", "INFO", "WARNING", "ERROR"
"""


def get_config_paths() -> list[Path]:
    """Get config file search paths in priority order."""
    paths = []

    # 1. Environment variable override
    if env_path := os.environ.get("LYRIC_GLOW_CONFIG"):
        paths.append(Path(env_path).expanduser())

    # 2. XDG config directory
    xdg_config = os.environ.get("XDG_CONFIG_HOME", "~/.config")
    paths.append(Path(xdg_config).expanduser() / "lyric-glow-overlay" / "config.toml")

    # 3. Legacy ~/.config
    paths.append(Path("~/.config/lyric-glow-overlay/config.toml").expanduser())

    # 4. Project directory (for development)
    paths.append(Path(__file__).parent.parent / "config.toml")

    return paths


def load_config() -> Settings:
    """Load configuration from TOML file, falling back to defaults."""
    section_keys = {
        "overlay": {
            "lyric_position": "lyric_position",
            "lyric_font_size": "lyric_font_size",
            "lyric_font_family": "lyric_font_family",
            "lyric_color": "lyric_color",
            "lyric_shadow": "lyric_shadow",
            "lyric_transition": "lyric_transition",
        },
        "glow": {
            "enabled": "glow_enabled",
            "style": "glow_style",
            "position": "glow_position",
            "width_px": "glow_width_px",
            "intensity": "glow_intensity",
            "colors": "glow_colors",
            "beat_threshold": "beat_threshold",
        },
        "audio": {
            "device": "audio_device",
            "fft_size": "fft_size",
            "sample_rate": "sample_rate",
        },
        "lrclib": {
            "user_agent": "lrclib_user_agent",
            "cache_dir": "lrclib_cache_dir",
            "timeout_s": "lrclib_timeout_s",
        },
        "general": {
            "update_interval_ms": "update_interval_ms",
            "log_level": "log_level",
        },
    }

    for path in get_config_paths():
        if path.exists():
            try:
                with open(path, "rb") as f:
                    data = tomllib.load(f)

                # Map documented TOML section keys to Settings field names.
                flat = {}
                for section, values in data.items():
                    if isinstance(values, dict):
                        key_map = section_keys.get(section, {})
                        for key, value in values.items():
                            settings_key = key_map.get(key, key)
                            if settings_key == "glow_colors":
                                value = tuple(value)
                            flat[settings_key] = value
                    else:
                        flat[section] = values

                settings = Settings.from_toml(flat)
                print(
                    f"[Config] Loaded {path} "
                    f"(lyric_transition={settings.lyric_transition})"
                )
                return settings
            except Exception as e:
                print(f"Warning: Failed to load config from {path}: {e}")
                continue

    # No config file found - use defaults
    return Settings()


def write_default_config(path: Path | None = None) -> Path:
    """Write default config to specified path or first valid config location."""
    if path is None:
        path = get_config_paths()[1]  # XDG config

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(DEFAULT_CONFIG.strip() + "\n")
    return path


def get_lrclib_cache_dir(settings: Settings) -> Path:
    """Get LRCLIB cache directory, expanding user path."""
    return Path(settings.lrclib_cache_dir).expanduser()
