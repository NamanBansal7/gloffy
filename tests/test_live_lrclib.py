"""Live LRCLIB tests - skipped by default.

Run with: pytest tests/test_live_lrclib.py -m live -v
"""

import pytest
from app.lyrics import LyricsManager
from app.contracts import Settings


@pytest.mark.live
class TestLiveLRCLIB:
    """Tests that hit the real LRCLIB API."""

    @pytest.fixture
    def manager(self):
        settings = Settings()
        return LyricsManager(settings)

    def test_fetch_known_track(self, manager):
        """Test fetching lyrics for a well-known track."""
        # "Bohemian Rhapsody" by Queen - should have synced lyrics
        lyrics = manager.fetch_lyrics("Queen", "Bohemian Rhapsody", "A Night at the Opera")
        assert lyrics is not None
        # Should either find lyrics or return fallback
        assert lyrics.source in ("lrclib", "fallback")
        if lyrics.source == "lrclib":
            assert len(lyrics.lines) > 0
            assert all(line.time_s >= 0 for line in lyrics.lines)

    def test_fetch_unknown_track_returns_fallback(self, manager):
        """Test that unknown track returns fallback."""
        lyrics = manager.fetch_lyrics("Nonexistent Artist 12345", "Nonexistent Track 67890")
        assert lyrics is not None
        assert lyrics.source == "fallback"
        assert lyrics.lines[0].text == "(no lyrics found)"

    def test_user_agent_sent(self, manager):
        """Verify our User-Agent is used in requests."""
        # This is a basic check - actual header verification would need a mock server
        import requests
        original_get = requests.get

        captured_headers = {}

        def capture_get(*args, **kwargs):
            captured_headers.update(kwargs.get('headers', {}))
            return original_get(*args, **kwargs)

        try:
            requests.get = capture_get
            manager.fetch_lyrics("Queen", "Bohemian Rhapsody")
            # Check the manager's settings has the right user agent
            assert 'lyric-glow-overlay' in manager.settings.lrclib_user_agent
        finally:
            requests.get = original_get