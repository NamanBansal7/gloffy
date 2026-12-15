"""Tests for frozen dataclasses in contracts.py

Tests cover validation logic in __post_init__ for all dataclasses.
No existing test files for contracts.py - this is the first test file.
"""

import pytest
from app.contracts import (
    NowPlaying, LyricLine, Lyrics, BeatEvent, Palette, Settings
)


class TestNowPlaying:
    def test_valid_creation(self):
        np = NowPlaying(
            track="Test Track",
            artist="Test Artist",
            album="Test Album",
            duration_s=200.0,
            position_s=50.0,
            playing=True,
            source="spotify",
        )
        assert np.track == "Test Track"
        assert np.duration_s == 200.0

    def test_negative_duration_raises(self):
        with pytest.raises(ValueError, match="duration_s must be >= 0"):
            NowPlaying(
                track="T", artist="A", album="B",
                duration_s=-1.0, position_s=0.0, playing=False, source="spotify"
            )

    def test_negative_position_raises(self):
        with pytest.raises(ValueError, match="position_s must be >= 0"):
            NowPlaying(
                track="T", artist="A", album="B",
                duration_s=100.0, position_s=-1.0, playing=False, source="spotify"
            )

    def test_position_exceeds_duration_raises(self):
        with pytest.raises(ValueError, match="position_s cannot exceed duration_s"):
            NowPlaying(
                track="T", artist="A", album="B",
                duration_s=100.0, position_s=150.0, playing=False, source="spotify"
            )

    def test_position_equals_duration_ok(self):
        np = NowPlaying(
            track="T", artist="A", album="B",
            duration_s=100.0, position_s=100.0, playing=False, source="spotify"
        )
        assert np.position_s == 100.0


class TestLyricLine:
    def test_valid_creation(self):
        line = LyricLine(time_s=10.5, text="Hello world")
        assert line.time_s == 10.5
        assert line.text == "Hello world"

    def test_negative_time_raises(self):
        with pytest.raises(ValueError, match="time_s must be >= 0"):
            LyricLine(time_s=-1.0, text="test")

    def test_empty_text_raises(self):
        with pytest.raises(ValueError, match="text cannot be empty"):
            LyricLine(time_s=0.0, text="")


class TestLyrics:
    def test_valid_creation(self):
        lines = (
            LyricLine(0.0, "First line"),
            LyricLine(10.0, "Second line"),
            LyricLine(20.0, "Third line"),
        )
        lyrics = Lyrics(track_key="artist - track", lines=lines, source="lrclib")
        assert len(lyrics.lines) == 3

    def test_empty_lines_raises(self):
        with pytest.raises(ValueError, match="lines cannot be empty"):
            Lyrics(track_key="a - t", lines=(), source="lrclib")

    def test_unsorted_lines_raises(self):
        lines = (
            LyricLine(20.0, "Third"),
            LyricLine(0.0, "First"),
        )
        with pytest.raises(ValueError, match="lines must be sorted by time_s"):
            Lyrics(track_key="a - t", lines=lines, source="lrclib")


class TestBeatEvent:
    def test_valid_creation(self):
        beat = BeatEvent(time_s=1.5, strength=0.8)
        assert beat.time_s == 1.5
        assert beat.strength == 0.8

    def test_negative_time_raises(self):
        with pytest.raises(ValueError, match="time_s must be >= 0"):
            BeatEvent(time_s=-1.0, strength=0.5)

    def test_strength_out_of_bounds_raises(self):
        with pytest.raises(ValueError, match="strength must be in \\[0.0, 1.0\\]"):
            BeatEvent(time_s=0.0, strength=1.5)
        with pytest.raises(ValueError, match="strength must be in \\[0.0, 1.0\\]"):
            BeatEvent(time_s=0.0, strength=-0.1)


class TestPalette:
    def test_valid_two_colors(self):
        p = Palette(colors=("#ff0000", "#00ff00"))
        assert len(p.colors) == 2

    def test_valid_three_colors(self):
        p = Palette(colors=("#ff0000", "#00ff00", "#0000ff"))
        assert len(p.colors) == 3

    def test_valid_five_colors(self):
        p = Palette(
            colors=("#ff0000", "#ffaa00", "#00ff00", "#0000ff", "#ff00ff")
        )
        assert len(p.colors) == 5

    def test_one_color_raises(self):
        with pytest.raises(ValueError, match="colors must have 2 to 5 entries"):
            Palette(colors=("#ff0000",))

    def test_six_colors_raises(self):
        with pytest.raises(ValueError, match="colors must have 2 to 5 entries"):
            Palette(
                colors=("#ff0000", "#00ff00", "#0000ff", "#ffff00", "#ffffff", "#000000")
            )

    def test_invalid_format_raises(self):
        with pytest.raises(ValueError, match="Invalid color format"):
            Palette(colors=("#ff0000", "red"))

    def test_short_hex_raises(self):
        with pytest.raises(ValueError, match="Invalid color format"):
            Palette(colors=("#ff0000", "#f00"))


class TestSettings:
    def test_defaults(self):
        s = Settings()
        assert s.lyric_position == "center"
        assert s.lyric_font_size == 36
        assert s.glow_enabled is True
        assert s.glow_colors == ("#ff6600", "#ff3300")

    def test_from_toml_filters_unknown(self):
        data = {
            "lyric_position": "top",
            "unknown_field": "ignored",
            "glow_enabled": False,
        }
        s = Settings.from_toml(data)
        assert s.lyric_position == "top"
        assert s.glow_enabled is False

    def test_from_toml_partial(self):
        data = {"lyric_font_size": 30}
        s = Settings.from_toml(data)
        assert s.lyric_font_size == 30
        assert s.lyric_position == "center"  # default preserved

    def test_lyric_transition_options(self):
        for transition in ("cascade", "wall", "blur", "fisheye"):
            assert Settings.from_toml({"lyric_transition": transition}).lyric_transition == transition

    def test_unknown_lyric_transition_is_rejected(self):
        with pytest.raises(ValueError, match="lyric_transition"):
            Settings.from_toml({"lyric_transition": "unknown"})
