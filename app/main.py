"""
Main application entry point.
Integrates all components: now-playing, lyrics, audio, palette, overlays.
"""

import sys
import signal
import threading
from typing import Optional

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer, QObject, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor

from app.config import load_config, write_default_config, get_config_paths
from app.contracts import (
    NowPlaying, LyricLine, BeatEvent, Palette, Settings, Signals
)
from app.now_playing import NowPlayingMonitor
from app.lyrics import LyricsManager
from app.lrc import get_active_word_index
from app.audio_beat import BeatDetector, AudioConfig
from app.palette import extract_palette_from_cover_url, get_fallback_palette
from app.rune_overlay import RuneOverlayBridge
from overlay.surface import LyricsOverlay, GlowOverlay, OverlaySurface


class EventBus(QObject):
    """Qt signal-based event bus for thread-safe communication."""

    nowPlayingChanged = pyqtSignal(object)  # NowPlaying
    lyricLineChanged = pyqtSignal(object, object, int)  # current, next, active word index
    beatDetected = pyqtSignal(object)  # BeatEvent
    paletteChanged = pyqtSignal(object)  # Palette
    errorOccurred = pyqtSignal(str)  # error message


class LyricGlowApp:
    """Main application controller."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.running = False

        # Event bus
        self.bus = EventBus()

        # Components
        self.now_playing_monitor: Optional[NowPlayingMonitor] = None
        self.lyrics_manager: Optional[LyricsManager] = None
        self.beat_detector: Optional[BeatDetector] = None

        # Overlays
        self.lyrics_overlay: Optional[LyricsOverlay] = None
        self.glow_overlay: Optional[GlowOverlay] = None
        self.rune_bridge: Optional[RuneOverlayBridge] = None
        self._rune_active = False

        # State
        self._current_track_key: Optional[str] = None
        self._cover_art_url: Optional[str] = None
        self._last_rune_lyric_payload = None

        # Connect signals
        self._connect_signals()

    def _connect_signals(self):
        """Connect event bus signals to handlers."""
        self.bus.nowPlayingChanged.connect(self._on_now_playing)
        self.bus.lyricLineChanged.connect(self._on_lyric_changed)
        self.bus.beatDetected.connect(self._on_beat)
        self.bus.paletteChanged.connect(self._on_palette_changed)
        self.bus.errorOccurred.connect(self._on_error)

    def start(self):
        """Start all components."""
        if self.running:
            return

        self.running = True

        # Initialize components
        self.lyrics_manager = LyricsManager(self.settings)

        # Now playing monitor
        self.now_playing_monitor = NowPlayingMonitor(
            on_now_playing=self.bus.nowPlayingChanged.emit,
            poll_interval_s=self.settings.update_interval_ms / 1000.0,
        )
        self.now_playing_monitor.start()

        # Beat detector
        audio_config = AudioConfig(
            device=self.settings.audio_device,
            sample_rate=self.settings.sample_rate,
            fft_size=self.settings.fft_size,
        )
        self.beat_detector = BeatDetector(
            on_beat=self.bus.beatDetected.emit,
            config=audio_config,
            threshold=self.settings.beat_threshold,
        )
        self.beat_detector.start()

        # Use Rune when its prototype binary has been built; retain Qt as a fallback.
        self.rune_bridge = RuneOverlayBridge()
        self.rune_bridge.finished.connect(self._on_rune_finished)
        self._rune_active = self.rune_bridge.start()

        # Create overlays
        self._create_overlays()

        print("[LyricGlowApp] Started")

    def stop(self):
        """Stop all components."""
        if not self.running:
            return

        self.running = False

        if self.now_playing_monitor:
            self.now_playing_monitor.stop()
        if self.beat_detector:
            self.beat_detector.stop()

        if self.rune_bridge:
            self.rune_bridge.stop()
        self._rune_active = False

        # Close overlays
        if self.lyrics_overlay:
            self.lyrics_overlay.close()
        if self.glow_overlay:
            self.glow_overlay.close()

        print("[LyricGlowApp] Stopped")

    def _create_overlays(self):
        """Create and show overlay windows."""
        if self._rune_active:
            self.rune_bridge.send(
                "settings",
                position=self.settings.glow_position,
                width_px=self.settings.glow_width_px,
                intensity=self.settings.glow_intensity,
                colors=list(self.settings.glow_colors),
                enabled=self.settings.glow_enabled,
                style=self.settings.glow_style,
                lyric_position=self.settings.lyric_position,
                lyric_font_size=self.settings.lyric_font_size,
                lyric_color=self.settings.lyric_color,
                lyric_transition=self.settings.lyric_transition,
            )
            print("[LyricGlowApp] Using Rune overlay sidecar")
            return

        screen = QApplication.primaryScreen()
        if not screen:
            print("[LyricGlowApp] No screen available")
            return

        screen_geo = screen.geometry()
        screen_width = screen_geo.width()
        screen_height = screen_geo.height()

        # Lyrics overlay - full width, bottom area
        self.lyrics_overlay = LyricsOverlay(
            font_family=self.settings.lyric_font_family,
            font_size=self.settings.lyric_font_size,
            font_color=self.settings.lyric_color,
            shadow=self.settings.lyric_shadow,
            position=self.settings.lyric_position,
        )
        self.lyrics_overlay.setGeometry(0, 0, screen_width, 150)
        self.lyrics_overlay.show()

        # Glow overlay - full screen, click-through
        if self.settings.glow_enabled:
            self.glow_overlay = GlowOverlay(
                position=self.settings.glow_position,
                width_px=self.settings.glow_width_px,
                intensity=self.settings.glow_intensity,
                colors=self.settings.glow_colors,
            )
            self.glow_overlay.setGeometry(0, 0, screen_width, screen_height)
            self.glow_overlay.show()

        print(f"[LyricGlowApp] Overlays created on {screen_width}x{screen_height}")

    # Event handlers (no pyqtSlot decorators to avoid signature issues)
    def _on_now_playing(self, now_playing):
        """Handle now playing update."""
        if not self.running:
            return

        if self._rune_active:
            self.rune_bridge.send(
                "track",
                track=now_playing.track,
                artist=now_playing.artist,
                album=now_playing.album,
                duration=now_playing.duration_s,
                position=now_playing.position_s,
                playing=now_playing.playing,
            )

        track_key = f"{now_playing.artist} - {now_playing.track}".lower()

        # Check for track change
        if track_key != self._current_track_key:
            self._current_track_key = track_key
            self._last_rune_lyric_payload = None
            self.lyrics_manager.clear_current()

            # Fetch lyrics
            self.lyrics_manager.fetch_lyrics(
                now_playing.artist,
                now_playing.track,
                now_playing.album,
                now_playing.duration_s,
            )

            palette = None
            if now_playing.cover_url:
                palette = extract_palette_from_cover_url(
                    now_playing.cover_url,
                    self.settings,
                    self.lyrics_manager.cache_dir,
                )
            if palette is None:
                palette = get_fallback_palette()
            self.bus.paletteChanged.emit(palette)

        # Update position for lyrics
        position_s = now_playing.position_at()
        current_line = self.lyrics_manager.get_current_line(position_s)
        next_line = self.lyrics_manager.get_next_line(position_s)

        current_text = current_line.text if current_line else ""
        next_text = next_line.text if next_line else ""
        active_word = 0
        if current_line and current_text != "(no lyrics found)":
            line_end_s = (
                next_line.time_s
                if next_line
                else max(now_playing.duration_s, current_line.time_s + 2.0)
            )
            active_word = get_active_word_index(
                current_text,
                self.lyrics_manager.corrected_position(position_s),
                current_line.time_s,
                line_end_s,
                self.lyrics_manager.get_word_timings(current_line),
            )

        self.bus.lyricLineChanged.emit(current_text, next_text, active_word)

    def _on_lyric_changed(self, current, next_text, active_word):
        """Update lyrics overlay."""
        if self._rune_active:
            payload = (current, next_text, active_word)
            if payload != self._last_rune_lyric_payload:
                self.rune_bridge.send(
                    "lyric",
                    current=current,
                    next=next_text,
                    active_word=active_word,
                )
                self._last_rune_lyric_payload = payload
        if self.lyrics_overlay:
            self.lyrics_overlay.set_text(current, next_text)

    def _on_beat(self, beat):
        """Trigger glow on beat."""
        print(f"[LyricGlowApp] Beat detected strength={beat.strength:.2f}")
        if self._rune_active:
            self.rune_bridge.send("beat", strength=beat.strength, time=beat.time_s)
        if self.glow_overlay:
            self.glow_overlay.trigger_beat(beat.strength)

    def _on_palette_changed(self, palette):
        """Update glow colors from palette."""
        if self._rune_active:
            self.rune_bridge.send("palette", colors=list(palette.colors))
        if self.glow_overlay and palette.colors:
            self.glow_overlay.colors = [QColor(c) for c in palette.colors]

    def _on_rune_finished(self, exit_code):
        """Restore the existing Qt overlay if the optional Rune process exits."""
        if not self.running or not self._rune_active:
            return
        self._rune_active = False
        print(f"[LyricGlowApp] Rune sidecar exited ({exit_code}); restoring Qt overlays")
        self._create_overlays()

    def _on_error(self, error):
        """Handle errors."""
        print(f"[LyricGlowApp] Error: {error}")


def main():
    """Main entry point."""
    # Load configuration
    settings = load_config()

    # Create Qt application
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # Keep running when overlays hidden

    # Create and start main app
    lyric_app = LyricGlowApp(settings)

    # Handle shutdown signals
    def signal_handler(signum, frame):
        print(f"[LyricGlowApp] Received signal {signum}, shutting down...")
        lyric_app.stop()
        app.quit()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Timer to keep event loop responsive
    timer = QTimer()
    timer.timeout.connect(lambda: None)  # No-op to process events
    timer.start(100)

    try:
        lyric_app.start()
        return app.exec()
    except KeyboardInterrupt:
        pass
    finally:
        lyric_app.stop()


if __name__ == "__main__":
    sys.exit(main())
