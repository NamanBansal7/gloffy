"""Tests for MPRIS player selection and property polling."""

from types import SimpleNamespace

from mpris2.player import Player

from app.contracts import NowPlaying
from app.now_playing import NowPlayingMonitor


def test_monitor_uses_mpris_player_interface_for_playback_properties():
    assert hasattr(Player, "Metadata")
    assert hasattr(Player, "Position")
    assert hasattr(Player, "PlaybackStatus")


def test_poll_emits_track_data_and_spotify_source():
    received = []
    monitor = NowPlayingMonitor(received.append)
    monitor._player_uri = "org.mpris.MediaPlayer2.spotify"
    monitor._player = SimpleNamespace(
        Metadata={
            "xesam:title": "Track",
            "xesam:artist": ["Artist"],
            "xesam:album": "Album",
            "mpris:length": 180_000_000,
            "mpris:artUrl": "file:///tmp/cover.jpg",
        },
        Position=12_000_000,
        PlaybackStatus="Playing",
    )

    monitor._poll()

    assert len(received) == 1
    assert received[0].track == "Track"
    assert received[0].artist == "Artist"
    assert received[0].album == "Album"
    assert received[0].duration_s == 180
    assert received[0].position_s == 12
    assert received[0].playing is True
    assert received[0].source == "spotify"
    assert received[0].cover_url == "file:///tmp/cover.jpg"


def test_poll_ignores_empty_metadata_until_track_is_loaded():
    received = []
    monitor = NowPlayingMonitor(received.append)
    monitor._player = SimpleNamespace(
        Metadata={"xesam:title": "", "xesam:artist": []},
        Position=0,
        PlaybackStatus="Stopped",
    )

    monitor._poll()

    assert received == []
    assert monitor._last_metadata == {}


def test_poll_uses_artist_fallback_when_artist_metadata_is_empty():
    received = []
    monitor = NowPlayingMonitor(received.append)
    monitor._player_uri = "org.mpris.MediaPlayer2.spotify"
    monitor._player = SimpleNamespace(
        Metadata={"xesam:title": "Track", "xesam:artist": []},
        Position=0,
        PlaybackStatus="Playing",
    )

    monitor._poll()

    assert len(received) == 1
    assert received[0].artist == "Unknown Artist"


def test_poll_emits_position_changes_quickly_enough_for_word_highlighting():
    received = []
    metadata = {
        "xesam:title": "Track",
        "xesam:artist": ["Artist"],
        "mpris:length": 180_000_000,
    }
    monitor = NowPlayingMonitor(received.append, poll_interval_s=0.05)
    monitor._player_uri = "org.mpris.MediaPlayer2.spotify"
    monitor._last_metadata = metadata
    monitor._last_position_s = 12.0
    monitor._player = SimpleNamespace(
        Metadata=metadata,
        Position=12_020_000,
        PlaybackStatus="Playing",
    )

    monitor._poll()

    assert len(received) == 1
    assert received[0].position_s == 12.02


def test_position_estimate_compensates_for_dispatch_time_only_while_playing():
    playing = NowPlaying(
        track="Track",
        artist="Artist",
        album="Album",
        duration_s=180.0,
        position_s=12.0,
        playing=True,
        source="spotify",
        timestamp_monotonic=50.0,
    )
    paused = NowPlaying(
        track="Track",
        artist="Artist",
        album="Album",
        duration_s=180.0,
        position_s=12.0,
        playing=False,
        source="spotify",
        timestamp_monotonic=50.0,
    )

    assert abs(playing.position_at(50.08) - 12.08) < 1e-6
    assert paused.position_at(50.08) == 12.0
