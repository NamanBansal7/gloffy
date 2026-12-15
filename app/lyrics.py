"""
Lyrics manager: fetches from LRCLIB, caches locally, provides current line lookup.
"""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Optional

import requests
import yaml

from app.config import get_lrclib_cache_dir, load_config
from app.contracts import Lyrics, LyricLine, Settings
from app.lrc import parse_lrc, get_current_line, get_next_line
from app.word_sync import TimedWord, parse_word_synced_lyricsfile


class LyricsManager:
    """
    Manages lyrics fetching, caching, and current-line lookup.
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or load_config()
        self.cache_dir = get_lrclib_cache_dir(self.settings)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._current_lyrics: Optional[Lyrics] = None
        self._current_track_key: Optional[str] = None
        self._word_timings: dict[float, tuple[TimedWord, ...]] = {}
        self._track_offset_s = 0.0
        self._loaded_legacy_cache = False

    def _make_track_key(self, artist: str, track: str) -> str:
        """Normalize artist and track for cache key."""
        # Simple normalization
        artist_norm = artist.lower().strip()
        track_norm = track.lower().strip()
        return f"{artist_norm} - {track_norm}"

    def _cache_path(self, track_key: str) -> Path:
        """Get cache file path for track key."""
        # Hash the track key for filesystem-safe filename
        key_hash = hashlib.sha256(track_key.encode()).hexdigest()[:16]
        return self.cache_dir / f"{key_hash}.json"

    def _load_cached(self, track_key: str) -> Optional[Lyrics]:
        """Load lyrics from cache."""
        path = self._cache_path(track_key)
        if not path.exists():
            return None

        try:
            with open(path, 'r') as f:
                data = json.load(f)

            # Verify track key matches
            if data.get('track_key') != track_key:
                return None

            # Preserve line-only cache entries while attempting one upgrade. If
            # LRCLIB is offline, continue showing the cached lyrics.
            self._loaded_legacy_cache = data.get("cache_version") != 2

            # Reconstruct Lyrics object
            lines = tuple(LyricLine(**line) for line in data['lines'])
            self._word_timings = {
                float(line_start): tuple(TimedWord(**word) for word in words)
                for line_start, words in data.get("word_timings", {}).items()
            } if not self._loaded_legacy_cache else {}
            self._track_offset_s = self._load_track_offset(track_key)
            return Lyrics(
                track_key=data['track_key'],
                lines=lines,
                source=data['source'],
            )
        except Exception:
            return None

    def _save_cache(self, lyrics: Lyrics):
        """Save lyrics to cache."""
        path = self._cache_path(lyrics.track_key)
        try:
            data = {
                'track_key': lyrics.track_key,
                'cache_version': 2,
                'lines': [{'time_s': line.time_s, 'text': line.text} for line in lyrics.lines],
                'word_timings': {
                    str(line_start): [
                        {"text": word.text, "start_s": word.start_s, "end_s": word.end_s}
                        for word in words
                    ]
                    for line_start, words in self._word_timings.items()
                },
                'source': lyrics.source,
                'cached_at': time.time(),
            }
            with open(path, 'w') as f:
                json.dump(data, f)
        except Exception as e:
            print(f"[LyricsManager] Cache save failed: {e}")

    def fetch_lyrics(
        self, artist: str, track: str, album: str = "", duration_s: float = 0.0
    ) -> Optional[Lyrics]:
        """
        Fetch lyrics for a track. Checks cache first, then LRCLIB.
        Returns Lyrics object or None if not found.
        """
        track_key = self._make_track_key(artist, track)

        # Return cached if same track
        if track_key == self._current_track_key and self._current_lyrics:
            return self._current_lyrics

        self._word_timings = {}
        self._track_offset_s = self._load_track_offset(track_key)
        self._loaded_legacy_cache = False

        # Check cache
        cached = self._load_cached(track_key)
        if cached and not self._loaded_legacy_cache:
            self._current_lyrics = cached
            self._current_track_key = track_key
            return cached

        # Fetch from LRCLIB
        lyrics = self._fetch_from_lrclib(artist, track, album, track_key, duration_s)
        if lyrics:
            self._save_cache(lyrics)
            self._current_lyrics = lyrics
            self._current_track_key = track_key
            return lyrics

        if cached:
            self._current_lyrics = cached
            self._current_track_key = track_key
            return cached

        # No lyrics found - return placeholder
        placeholder = Lyrics(
            track_key=track_key,
            lines=(LyricLine(time_s=0.0, text="(no lyrics found)"),),
            source="fallback",
        )
        self._current_lyrics = placeholder
        self._current_track_key = track_key
        return placeholder

    def _fetch_from_lrclib(
        self, artist: str, track: str, album: str, track_key: str, duration_s: float
    ) -> Optional[Lyrics]:
        """Fetch lyrics from LRCLIB API."""
        url = "https://lrclib.net/api/get"
        params = {
            'artist_name': artist,
            'track_name': track,
        }
        if album:
            params['album_name'] = album
        if 1.0 <= duration_s <= 3600.0:
            params['duration'] = round(duration_s)

        headers = {
            'User-Agent': self.settings.lrclib_user_agent,
            'Accept': 'application/json',
        }

        try:
            response = requests.get(
                url,
                params=params,
                headers=headers,
                timeout=self.settings.lrclib_timeout_s,
            )

            if response.status_code == 404:
                if "duration" in params:
                    # Preserve the previous title/artist lookup for players with
                    # missing or inaccurate duration metadata.
                    params = {key: value for key, value in params.items() if key != "duration"}
                    response = requests.get(
                        url,
                        params=params,
                        headers=headers,
                        timeout=self.settings.lrclib_timeout_s,
                    )
                if response.status_code == 404:
                    return None
            response.raise_for_status()

            data = response.json()
            if data.get("hasWordSync") and data.get("lyricsfile"):
                try:
                    timed_lines, self._word_timings = parse_word_synced_lyricsfile(
                        data["lyricsfile"]
                    )
                    lyrics = Lyrics(
                        track_key=track_key,
                        lines=tuple(
                            LyricLine(time_s=start_s, text=text)
                            for start_s, text in timed_lines
                        ),
                        source="lrclib",
                    )
                    print(
                        f"[LyricsManager] LRCLIB word sync lines={len(lyrics.lines)} "
                        f"timed_words={sum(map(len, self._word_timings.values()))}"
                    )
                    return lyrics
                except (ValueError, TypeError, yaml.YAMLError) as e:
                    print(f"[LyricsManager] Word-synced Lyricsfile invalid; using LRC: {e}")
            synced_lyrics = data.get('syncedLyrics')
            if not synced_lyrics:
                return None  # No synced lyrics available

            return parse_lrc(synced_lyrics, track_key, source="lrclib")

        except requests.RequestException as e:
            print(f"[LyricsManager] LRCLIB request failed: {e}")
            return None
        except Exception as e:
            print(f"[LyricsManager] LRCLIB parse failed: {e}")
            return None

    def get_current_line(self, position_s: float) -> Optional[LyricLine]:
        """Get the lyric line for the current playback position."""
        if not self._current_lyrics:
            return None
        return get_current_line(self._current_lyrics, self.corrected_position(position_s))

    def get_next_line(self, position_s: float) -> Optional[LyricLine]:
        """Get the next upcoming lyric line."""
        if not self._current_lyrics:
            return None
        return get_next_line(self._current_lyrics, self.corrected_position(position_s))

    def corrected_position(self, position_s: float) -> float:
        """Apply the saved per-track timing offset to the player's position."""
        return position_s - self._track_offset_s

    def get_word_timings(self, line: LyricLine) -> tuple[TimedWord, ...]:
        """Return exact word timings for a line, if LRCLIB supplies them."""
        return self._word_timings.get(line.time_s, ())

    def _load_track_offset(self, track_key: str) -> float:
        """Load an optional manually tuned offset for one normalized track key."""
        path = self.cache_dir / "word_sync_overrides.json"
        try:
            overrides = json.loads(path.read_text(encoding="utf-8"))
            offset_ms = overrides.get("tracks", {}).get(track_key, {}).get("offset_ms", 0)
            return float(offset_ms) / 1000.0
        except (OSError, ValueError, TypeError, AttributeError):
            return 0.0

    def clear_current(self):
        """Clear current lyrics (e.g., on track change)."""
        self._current_lyrics = None
        self._current_track_key = None
