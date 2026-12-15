"""Tests for LyricsManager (app/lyrics.py)

Tests use mocked LRCLIB responses and fake cache.
No real network calls in automated tests.
"""

import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from app.lyrics import LyricsManager
from app.contracts import Settings, Lyrics, LyricLine
from tests.fixtures.lrc_samples import LRCLIB_RESPONSE, SIMPLE_LRC


class TestLyricsManager:
    # Fixtures are provided by conftest.py: temp_cache_dir, settings, manager
    pass

    def test_make_track_key_normalization(self, manager):
        key = manager._make_track_key("  Test Artist  ", "  Test Track  ")
        assert key == "test artist - test track"

    def test_cache_path_deterministic(self, manager):
        path1 = manager._cache_path("artist - track")
        path2 = manager._cache_path("artist - track")
        assert path1 == path2

    def test_fetch_lyrics_returns_placeholder_when_not_found(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_get.return_value.status_code = 404
            lyrics = manager.fetch_lyrics("Unknown", "Track")
            assert lyrics is not None
            assert lyrics.source == "fallback"
            assert lyrics.lines[0].text == "(no lyrics found)"

    def test_fetch_lyrics_from_lrclib_success(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            lyrics = manager.fetch_lyrics("Test Artist", "Test Track", "Test Album")
            assert lyrics is not None
            assert lyrics.source == "lrclib"
            assert len(lyrics.lines) == 3
            assert lyrics.lines[0].text == "First line"
            assert lyrics.lines[0].time_s == 0.0

    def test_cache_hit_on_second_call(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            # First call - fetches from LRCLIB
            lyrics1 = manager.fetch_lyrics("Test Artist", "Test Track")
            assert mock_get.call_count == 1

            # Second call - should use cache
            lyrics2 = manager.fetch_lyrics("Test Artist", "Test Track")
            assert mock_get.call_count == 1  # Not called again
            assert lyrics1.track_key == lyrics2.track_key

    def test_cache_persists_across_instances(self, temp_cache_dir):
        settings = Settings(lrclib_cache_dir=str(temp_cache_dir))

        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            # First manager fetches and caches
            manager1 = LyricsManager(settings)
            lyrics1 = manager1.fetch_lyrics("Test Artist", "Test Track")
            assert mock_get.call_count == 1

            # Second manager should load from cache
            manager2 = LyricsManager(settings)
            lyrics2 = manager2.fetch_lyrics("Test Artist", "Test Track")
            assert mock_get.call_count == 1  # Not called again
            assert lyrics1.lines == lyrics2.lines

    def test_get_current_line_before_first(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")
            line = manager.get_current_line(-1.0)
            assert line is None

    def test_get_current_line_at_timestamp(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")
            line = manager.get_current_line(10.0)
            assert line is not None
            assert line.text == "Second line"

    def test_get_current_line_between_timestamps(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")
            line = manager.get_current_line(15.0)
            assert line is not None
            assert line.text == "Second line"  # Still second line until 20.0

    def test_get_current_line_after_last(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")
            line = manager.get_current_line(30.0)
            assert line is not None
            assert line.text == "Third line"

    def test_get_next_line(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")
            line = manager.get_next_line(0.0)
            assert line is not None
            assert line.text == "Second line"

    def test_get_next_line_after_last(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")
            line = manager.get_next_line(30.0)
            assert line is None

    def test_clear_current(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")
            assert manager._current_lyrics is not None

            manager.clear_current()
            assert manager._current_lyrics is None
            assert manager._current_track_key is None

    def test_lrclib_timeout_handled(self, manager):
        import requests
        with patch('app.lyrics.requests.get', side_effect=requests.Timeout()):
            lyrics = manager.fetch_lyrics("Test Artist", "Test Track")
            assert lyrics is not None
            assert lyrics.source == "fallback"

    def test_lrclib_network_error_handled(self, manager):
        import requests
        with patch('app.lyrics.requests.get', side_effect=requests.ConnectionError()):
            lyrics = manager.fetch_lyrics("Test Artist", "Test Track")
            assert lyrics is not None
            assert lyrics.source == "fallback"

    def test_invalid_lrclib_response_handled(self, manager):
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"syncedLyrics": None}
            mock_get.return_value = mock_response

            lyrics = manager.fetch_lyrics("Test Artist", "Test Track")
            assert lyrics is not None
            assert lyrics.source == "fallback"


class TestLyricsManagerWithRealCache:
    """Tests that verify actual cache file I/O."""

    def test_cache_file_format(self, temp_cache_dir, settings):
        manager = LyricsManager(settings)

        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            manager.fetch_lyrics("Test Artist", "Test Track")

            # Check cache file exists and is valid JSON
            cache_files = list(temp_cache_dir.glob("*.json"))
            assert len(cache_files) == 1

            with open(cache_files[0]) as f:
                data = json.load(f)

            assert data['track_key'] == "test artist - test track"
            assert data['source'] == "lrclib"
            assert len(data['lines']) == 3
            assert data['lines'][0]['text'] == "First line"
            assert 'cached_at' in data

    def test_cache_invalid_track_key_rejected(self, temp_cache_dir, settings):
        manager = LyricsManager(settings)

        # Create a cache file with wrong track key
        import hashlib
        key_hash = hashlib.sha256(b"wrong - key").hexdigest()[:16]
        cache_file = temp_cache_dir / f"{key_hash}.json"
        cache_file.write_text(json.dumps({
            'track_key': "wrong - key",
            'lines': [{'time_s': 0.0, 'text': 'Cached'}],
            'source': 'lrclib',
        }))

        # Should not load this cache for different track
        with patch('app.lyrics.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = LRCLIB_RESPONSE
            mock_get.return_value = mock_response

            lyrics = manager.fetch_lyrics("Test Artist", "Test Track")
            assert lyrics.source == "lrclib"  # Fetched fresh, not from cache