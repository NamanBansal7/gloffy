"""
MPRIS player wrapper for Spotify metadata and position polling.
Uses mpris2 library to communicate with MPRIS-compatible players.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from mpris2 import get_players_uri
from mpris2.mediaplayer2 import MediaPlayer2
from mpris2.player import Player

from app.contracts import NowPlaying

POSITION_UPDATE_THRESHOLD_S = 0.01


@dataclass
class PlayerInfo:
    """Information about an MPRIS player."""
    uri: str
    name: str
    identity: str


class NowPlayingMonitor:
    """
    Monitors MPRIS players for Spotify playback.
    Polls position and metadata, emits NowPlaying updates via callback.
    """

    def __init__(
        self,
        on_now_playing: Callable[[NowPlaying], None],
        poll_interval_s: float = 0.5,
        preferred_player: str = "spotify",
    ):
        self.on_now_playing = on_now_playing
        self.poll_interval_s = poll_interval_s
        self.preferred_player = preferred_player

        self._running = False
        self._thread: threading.Thread | None = None
        self._player: Player | None = None
        self._player_uri: str | None = None
        self._last_metadata: dict = {}
        self._last_position_s: float = 0.0

    def start(self):
        """Start monitoring in background thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop monitoring."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run(self):
        """Main monitoring loop."""
        while self._running:
            try:
                self._ensure_player()
                if self._player:
                    self._poll()
            except Exception as e:
                print(f"[NowPlayingMonitor] Error: {e}")
                self._player = None  # Force re-detection

            time.sleep(self.poll_interval_s)

    def _ensure_player(self):
        """Find and connect to the preferred player (Spotify)."""
        if self._player is not None:
            # Check if player is still valid
            try:
                _ = self._player.PlaybackStatus
                return
            except Exception:
                self._player = None
                self._player_uri = None

        # Scan for players
        for uri in get_players_uri():
            try:
                player = Player(dbus_interface_info={'dbus_uri': uri})

                # Prefer Spotify
                if self.preferred_player.lower() in uri.lower():
                    self._player = player
                    self._player_uri = uri
                    print(f"[NowPlayingMonitor] Connected to {uri}")
                    return
            except Exception:
                continue

        # Fallback: first available player
        for uri in get_players_uri():
            try:
                player = Player(dbus_interface_info={'dbus_uri': uri})
                self._player = player
                self._player_uri = uri
                print(f"[NowPlayingMonitor] Connected to fallback {uri}")
                return
            except Exception:
                continue

    def _poll(self):
        """Poll player for metadata and position."""
        if not self._player:
            return

        try:
            # Access D-Bus properties via Get() method or direct attribute access
            # mpris2 uses property proxies that need to be accessed properly
            metadata = self._player.Metadata
            if hasattr(metadata, 'value'):
                metadata = metadata.value
            elif not isinstance(metadata, dict):
                metadata = dict(metadata) if metadata else {}

            position_us = self._player.Position
            if hasattr(position_us, 'value'):
                position_us = position_us.value

            playback_status = self._player.PlaybackStatus
            if hasattr(playback_status, 'value'):
                playback_status = playback_status.value

            # Spotify can expose an empty metadata map while starting or when
            # no track is loaded. Keep polling, but do not emit a blank track.
            if not str(metadata.get('xesam:title') or '').strip():
                return

            # Check if metadata changed (new track)
            if metadata != self._last_metadata:
                self._last_metadata = metadata
                self._last_position_s = position_us / 1_000_000.0
                self._emit_now_playing(metadata, position_us, playback_status)
            else:
                # Position update
                position_s = position_us / 1_000_000.0
                if abs(position_s - self._last_position_s) >= POSITION_UPDATE_THRESHOLD_S:
                    self._last_position_s = position_s
                    self._emit_now_playing(metadata, position_us, playback_status)

        except Exception as e:
            print(f"[NowPlayingMonitor] Poll error: {e}")
            self._player = None
            self._player_uri = None

    def _emit_now_playing(self, metadata: dict, position_us: int, playback_status: str):
        """Create and emit NowPlaying dataclass."""
        track = str(metadata.get('xesam:title') or '').strip()
        if not track:
            return

        raw_artists = metadata.get('xesam:artist') or []
        if isinstance(raw_artists, str):
            artists = [raw_artists.strip()] if raw_artists.strip() else []
        else:
            artists = [str(value).strip() for value in raw_artists if str(value).strip()]
        artist = ', '.join(artists) or 'Unknown Artist'
        album = str(metadata.get('xesam:album', '')).strip() or 'Unknown Album'
        duration_us = metadata.get('mpris:length', 0)
        duration_s = duration_us / 1_000_000.0 if duration_us else 0.0
        position_s = position_us / 1_000_000.0
        playing = playback_status == 'Playing'

        # Determine source
        source = "spotify" if self._player_uri and "spotify" in self._player_uri.lower() else "other"
        cover_url = str(metadata.get('mpris:artUrl') or '').strip()

        now_playing = NowPlaying(
            track=track,
            artist=artist,
            album=album,
            duration_s=duration_s,
            position_s=position_s,
            playing=playing,
            source=source,
            cover_url=cover_url,
        )

        self.on_now_playing(now_playing)


def get_available_players() -> list[PlayerInfo]:
    """List all available MPRIS players."""
    players = []
    for uri in get_players_uri():
        try:
            player = MediaPlayer2(dbus_interface_info={'dbus_uri': uri})
            players.append(PlayerInfo(
                uri=uri,
                name=getattr(player, 'DesktopEntry', 'unknown'),
                identity=getattr(player, 'Identity', 'unknown'),
            ))
        except Exception:
            continue
    return players
