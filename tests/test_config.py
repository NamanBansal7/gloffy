"""Tests for config loading (app/config.py)"""

import tempfile
from pathlib import Path
import pytest

from app.config import get_config_paths, get_lrclib_cache_dir, load_config, write_default_config
from app.contracts import Settings


class TestConfigLoading:
    def test_loads_documented_section_keys(self, monkeypatch, tmp_path, capsys):
        config_path = tmp_path / "config.toml"
        config_path.write_text(
            '''[overlay]
lyric_position = "top"
lyric_transition = "wall"

[glow]
enabled = false
style = "cloud"
position = "left"
width_px = 12
intensity = 0.4
colors = ["#112233", "#445566"]
beat_threshold = 0.7

[audio]
device = "alsa_monitor"
fft_size = 2048
sample_rate = 48000

[lrclib]
user_agent = "test-agent"
cache_dir = "~/test-cache"
timeout_s = 3.5
'''
        )
        monkeypatch.setenv("LYRIC_GLOW_CONFIG", str(config_path))

        settings = load_config()

        assert settings.lyric_position == "top"
        assert settings.lyric_transition == "wall"
        assert settings.glow_enabled is False
        assert settings.glow_style == "plasma"
        assert settings.glow_position == "left"
        assert settings.glow_width_px == 12
        assert settings.glow_intensity == 0.4
        assert settings.glow_colors == ("#112233", "#445566")
        assert settings.beat_threshold == 0.7
        assert settings.audio_device == "alsa_monitor"
        assert settings.fft_size == 2048
        assert settings.sample_rate == 48000
        assert settings.lrclib_user_agent == "test-agent"
        assert settings.lrclib_cache_dir == "~/test-cache"
        assert settings.lrclib_timeout_s == 3.5
        output = capsys.readouterr().out
        assert f"[Config] Loaded {config_path} (lyric_transition=wall)" in output

    def test_load_defaults_when_no_file(self, monkeypatch):
        # Clear all config paths
        monkeypatch.setenv("XDG_CONFIG_HOME", "/nonexistent")
        monkeypatch.delenv("LYRIC_GLOW_CONFIG", raising=False)

        settings = load_config()
        assert isinstance(settings, Settings)
        assert settings.lyric_position == "center"
        assert settings.lyric_font_size == 36
        assert settings.glow_enabled is True
        assert settings.glow_style == "plasma"

    def test_rejects_unknown_glow_style(self):
        with pytest.raises(ValueError, match="glow_style"):
            Settings.from_toml({"glow_style": "unknown"})

    def test_legacy_glow_styles_migrate_to_plasma(self):
        for legacy_style in ("liquid", "cloud", "morph", "spectrum"):
            settings = Settings.from_toml({"glow_style": legacy_style})
            assert settings.glow_style == "plasma"

    def test_plasma_style_is_supported(self):
        assert Settings.from_toml({"glow_style": "plasma"}).glow_style == "plasma"

    def test_removed_spectrum_style_migrates_to_plasma(self):
        settings = Settings.from_toml({"glow_style": "spectrum", "lyric_font_size": 31})

        assert settings.glow_style == "plasma"
        assert settings.lyric_font_size == 31

    def test_load_from_custom_path(self, monkeypatch):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".toml", delete=False) as f:
            f.write("""
lyric_position = "top"
lyric_font_size = 30
glow_enabled = false
beat_threshold = 0.5
""")
            temp_path = Path(f.name)

        try:
            monkeypatch.setenv("LYRIC_GLOW_CONFIG", str(temp_path))
            settings = load_config()
            assert settings.lyric_position == "top"
            assert settings.lyric_font_size == 30
            assert settings.glow_enabled is False
            assert settings.beat_threshold == 0.5
        finally:
            temp_path.unlink()

    def test_unknown_fields_ignored(self, monkeypatch):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".toml", delete=False) as f:
            f.write("""
unknown_field = "ignored"
lyric_position = "center"
""")
            temp_path = Path(f.name)

        try:
            monkeypatch.setenv("LYRIC_GLOW_CONFIG", str(temp_path))
            settings = load_config()
            assert settings.lyric_position == "center"
        finally:
            temp_path.unlink()

    def test_write_default_config(self, tmp_path):
        config_path = tmp_path / "config.toml"
        written = write_default_config(config_path)
        assert written == config_path
        assert config_path.exists()
        content = config_path.read_text()
        assert "lyric_position" in content
        assert "glow" in content


class TestGetConfigPaths:
    def test_includes_xdg(self, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", "/custom/config")
        paths = get_config_paths()
        assert any("lyric-glow-overlay/config.toml" in str(p) for p in paths)
        assert any("/custom/config" in str(p) for p in paths)

    def test_env_override_first(self, monkeypatch):
        monkeypatch.setenv("LYRIC_GLOW_CONFIG", "/custom/path.toml")
        paths = get_config_paths()
        assert paths[0] == Path("/custom/path.toml")


class TestGetLrclibCacheDir:
    def test_expands_tilde(self):
        settings = Settings(lrclib_cache_dir="~/mycache")
        cache_dir = get_lrclib_cache_dir(settings)
        assert str(cache_dir).startswith(str(Path.home()))
        assert cache_dir.name == "mycache"
