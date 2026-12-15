"""Regression coverage for overlay text and pulse animation scheduling."""

import time

from PyQt6.QtWidgets import QApplication

from app.contracts import Settings
from app.main import LyricGlowApp
from overlay.surface import GlowOverlay, LyricsOverlay

_APP = QApplication.instance() or QApplication([])


def test_controller_creates_configured_overlays():
    controller = LyricGlowApp(Settings(glow_enabled=True))

    controller._create_overlays()

    assert controller.lyrics_overlay is not None
    assert controller.lyrics_overlay.click_through
    assert controller.glow_overlay is not None
    controller.lyrics_overlay.close()
    controller.glow_overlay.close()


def test_lyrics_overlay_commits_text_and_finishes_animation():
    overlay = LyricsOverlay()
    overlay.resize(800, 150)

    overlay.set_text("Current line", "Next line")

    assert overlay._current_text == "Current line"
    assert overlay._next_text == "Next line"
    assert overlay._text_anim_timer.isActive()
    assert overlay._text_anim_type == "ripple"
    assert not overlay.grab().isNull()

    overlay.set_text("Another current line", "Following line")
    assert overlay._text_anim_type == "split"
    assert not overlay.grab().isNull()

    overlay.set_text("Final current line", "Next line")
    assert overlay._text_anim_type == "cascade"
    assert not overlay.grab().isNull()

    overlay._text_anim_start = time.monotonic() - overlay._text_anim_duration - 0.1
    overlay._animate_text()

    assert overlay._text_anim_progress == 1.0
    assert not overlay._text_anim_timer.isActive()
    overlay.close()


def test_glow_overlay_schedules_and_decays_beat():
    overlay = GlowOverlay()

    overlay.trigger_beat(0.8)
    assert overlay._animation_timer.isActive()

    overlay._last_anim_time = time.monotonic() - 0.1
    overlay._animate()

    assert 0 < overlay._beat_strength < 0.8
    assert overlay._animation_timer.isActive()

    overlay._beat_strength = 0.005
    overlay._animate()
    assert overlay._beat_strength == 0.0
    assert not overlay._animation_timer.isActive()
    overlay.close()
