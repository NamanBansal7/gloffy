"""Shared pytest fixtures."""

import tempfile
from pathlib import Path
import pytest

from app.audio_beat import AudioConfig
from app.contracts import Settings


@pytest.fixture
def temp_cache_dir():
    """Temporary directory for cache testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def settings(temp_cache_dir):
    """Settings with temporary cache dir."""
    return Settings(lrclib_cache_dir=str(temp_cache_dir))


@pytest.fixture
def manager(settings):
    """LyricsManager with temporary cache."""
    from app.lyrics import LyricsManager
    return LyricsManager(settings)


@pytest.fixture
def config():
    """AudioConfig for beat detection tests."""
    return AudioConfig(
        sample_rate=44100,
        fft_size=1024,
        hop_size=512,
    )