"""Tests for palette extraction (app/palette.py)"""

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.palette import (
    extract_palette_from_image,
    extract_palette_from_cover_url,
    get_fallback_palette,
    _kmeans_colors,
    _color_brightness,
)
from app.contracts import Palette
from app.contracts import Settings


class TestPaletteExtraction:
    def test_upgrades_cached_three_color_palette(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            cover = root / "cover.png"
            Image.new("RGB", (32, 32), color=(40, 120, 220)).save(cover)
            cache = root / "cache"
            cache.mkdir()
            cache_key = hashlib.sha256(cover.as_uri().encode()).hexdigest()[:16]
            (cache / f"{cache_key}.jpg").write_bytes(cover.read_bytes())
            (cache / f"{cache_key}_palette.json").write_text(
                json.dumps({"colors": ["#ff0000", "#00ff00", "#0000ff"]})
            )

            palette = extract_palette_from_cover_url(cover.as_uri(), Settings(), cache)

            assert palette is not None
            assert len(palette.colors) == 5

    def test_extracts_palette_from_local_file_cover_url(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            cover = root / "cover.png"
            Image.new("RGB", (32, 32), color=(40, 120, 220)).save(cover)

            palette = extract_palette_from_cover_url(
                cover.as_uri(), Settings(), root / "cache"
            )

            assert palette is not None
            assert len(palette.colors) == 5

    def test_fallback_palette(self):
        palette = get_fallback_palette()
        assert isinstance(palette, Palette)
        assert len(palette.colors) == 5
        assert all(c.startswith('#') for c in palette.colors)

    def test_extract_from_solid_color_image(self):
        """Test extraction from single-color image."""
        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = Path(tmpdir) / "red.png"
            # Create solid red image
            img = Image.new('RGB', (100, 100), color='red')
            img.save(img_path)

            palette = extract_palette_from_image(img_path, num_colors=2)
            assert len(palette.colors) == 2
            # Should be shades of red
            assert palette.colors[0].startswith('#ff')

    def test_extract_from_gradient_image(self):
        """Test extraction from multi-color image."""
        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = Path(tmpdir) / "gradient.png"
            # Create horizontal gradient
            img = Image.new('RGB', (200, 100))
            pixels = []
            for x in range(200):
                r = int(255 * x / 200)
                g = 128
                b = int(255 * (1 - x / 200))
                for y in range(100):
                    pixels.append((r, g, b))
            img.putdata(pixels)
            img.save(img_path)

            palette = extract_palette_from_image(img_path, num_colors=3)
            assert len(palette.colors) == 3

    def test_palette_colors_sorted_by_brightness(self):
        """Test that palette colors are sorted by brightness (descending)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = Path(tmpdir) / "test.png"
            # Create image with known colors: bright yellow, medium green, dark blue
            img = Image.new('RGB', (300, 100))
            pixels = []
            for x in range(300):
                if x < 100:
                    color = (255, 255, 0)  # Yellow - brightest
                elif x < 200:
                    color = (0, 128, 0)    # Green - medium
                else:
                    color = (0, 0, 128)    # Blue - darkest
                for y in range(100):
                    pixels.append(color)
            img.putdata(pixels)
            img.save(img_path)

            palette = extract_palette_from_image(img_path, num_colors=3)
            assert len(palette.colors) == 3

            # Convert to brightness values
            brightnesses = []
            for c in palette.colors:
                r = int(c[1:3], 16)
                g = int(c[3:5], 16)
                b = int(c[5:7], 16)
                brightnesses.append(_color_brightness((r, g, b)))

            # Should be sorted descending
            assert brightnesses == sorted(brightnesses, reverse=True)

    def test_kmeans_colors_basic(self):
        """Test k-means clustering on synthetic data."""
        # Create 3 distinct color clusters
        np.random.seed(42)
        cluster1 = np.random.normal([255, 0, 0], 5, (100, 3))
        cluster2 = np.random.normal([0, 255, 0], 5, (100, 3))
        cluster3 = np.random.normal([0, 0, 255], 5, (100, 3))
        pixels = np.vstack([cluster1, cluster2, cluster3]).astype(np.float32)

        colors = _kmeans_colors(pixels, 3)
        assert len(colors) == 3

        # Each color should be close to one of the original clusters
        found_red = found_green = found_blue = False
        for r, g, b in colors:
            if r > 200 and g < 50 and b < 50:
                found_red = True
            elif r < 50 and g > 200 and b < 50:
                found_green = True
            elif r < 50 and g < 50 and b > 200:
                found_blue = True

        assert found_red and found_green and found_blue

    def test_num_colors_validation(self):
        """Test that palette extraction supports two through five colors."""
        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = Path(tmpdir) / "test.png"
            Image.new('RGB', (100, 100), color='red').save(img_path)

            # Should work with 2, 3, and 5
            p2 = extract_palette_from_image(img_path, num_colors=2)
            assert len(p2.colors) == 2

            p3 = extract_palette_from_image(img_path, num_colors=3)
            assert len(p3.colors) == 3

            p5 = extract_palette_from_image(img_path, num_colors=5)
            assert len(p5.colors) == 5

            with pytest.raises(ValueError, match="num_colors must be between 2 and 5"):
                extract_palette_from_image(img_path, num_colors=6)

    def test_color_brightness(self):
        """Test brightness calculation."""
        # White should be brightest
        assert _color_brightness((255, 255, 255)) > _color_brightness((128, 128, 128))
        # Black should be darkest
        assert _color_brightness((0, 0, 0)) < _color_brightness((128, 128, 128))
        # Yellow brighter than blue
        assert _color_brightness((255, 255, 0)) > _color_brightness((0, 0, 255))
