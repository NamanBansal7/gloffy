"""
Color palette extraction from album cover art.
Uses k-means clustering on dominant colors.
"""

import colorsys
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

import numpy as np
from PIL import Image

from app.contracts import Palette, Settings


def extract_palette_from_image(
    image_path: Path,
    num_colors: int = 5,
    resize_max: int = 200,
) -> Palette:
    """
    Extract dominant colors from an image using k-means clustering.

    Args:
        image_path: Path to image file
        num_colors: Number of colors to extract (2 to 5)
        resize_max: Max dimension for processing (speed)

    Returns:
        Palette with hex color strings
    """
    if not 2 <= num_colors <= 5:
        raise ValueError("num_colors must be between 2 and 5")

    # Load and resize image
    img = Image.open(image_path).convert('RGB')
    if max(img.size) > resize_max:
        img.thumbnail((resize_max, resize_max), Image.Resampling.LANCZOS)

    # Convert to numpy array
    pixels = np.array(img).reshape(-1, 3).astype(np.float32)

    # Simple k-means clustering
    colors = _kmeans_colors(pixels, num_colors)

    # Sort by brightness (luminance) - most vibrant first
    colors.sort(key=_color_brightness, reverse=True)

    # Convert to hex
    hex_colors = tuple(f"#{int(r):02x}{int(g):02x}{int(b):02x}" for r, g, b in colors)

    return Palette(colors=hex_colors)


def _kmeans_colors(pixels: np.ndarray, k: int, max_iter: int = 20) -> list[tuple[float, float, float]]:
    """Simple k-means clustering on RGB pixels."""
    # Initialize centroids using k-means++
    centroids = _kmeans_plus_plus_init(pixels, k)

    for _ in range(max_iter):
        # Assign each pixel to nearest centroid
        distances = np.sum((pixels[:, np.newaxis] - centroids) ** 2, axis=2)
        labels = np.argmin(distances, axis=1)

        # Update centroids
        new_centroids = np.zeros_like(centroids)
        counts = np.zeros(k)

        for i in range(len(pixels)):
            cluster = labels[i]
            new_centroids[cluster] += pixels[i]
            counts[cluster] += 1

        # Avoid division by zero
        for j in range(k):
            if counts[j] > 0:
                new_centroids[j] /= counts[j]
            else:
                # Reinitialize empty cluster
                new_centroids[j] = pixels[np.random.randint(len(pixels))]

        # Check convergence
        if np.allclose(centroids, new_centroids):
            break

        centroids = new_centroids

    return [tuple(c) for c in centroids]


def _kmeans_plus_plus_init(pixels: np.ndarray, k: int) -> np.ndarray:
    """K-means++ initialization for better centroid starting positions."""
    n = len(pixels)
    centroids = np.zeros((k, 3))

    # First centroid: random pixel
    centroids[0] = pixels[np.random.randint(n)]

    for i in range(1, k):
        # Compute distances to nearest existing centroid
        distances = np.min(np.sum((pixels[:, np.newaxis] - centroids[:i]) ** 2, axis=2), axis=1)

        # Handle case where all distances are 0 (all pixels identical)
        total_dist = np.sum(distances)
        if total_dist == 0:
            # All pixels are the same - just pick random
            centroids[i] = pixels[np.random.randint(n)]
        else:
            # Probability proportional to distance squared
            probs = distances / total_dist
            centroids[i] = pixels[np.random.choice(n, p=probs)]

    return centroids


def _color_brightness(rgb: tuple[float, float, float]) -> float:
    """Calculate perceived brightness (luminance) of RGB color."""
    r, g, b = [c / 255.0 for c in rgb]
    # Standard luminance formula
    return 0.299 * r + 0.587 * g + 0.114 * b


def extract_palette_from_cover_url(
    cover_url: str,
    settings: Settings,
    cache_dir: Path,
) -> Optional[Palette]:
    """
    Download cover art and extract palette.
    Caches downloaded images and extracted palettes.
    """
    import hashlib
    import requests

    # Create cache key from URL
    url_hash = hashlib.sha256(cover_url.encode()).hexdigest()[:16]
    image_path = cache_dir / f"{url_hash}.jpg"
    palette_path = cache_dir / f"{url_hash}_palette.json"
    cache_dir.mkdir(parents=True, exist_ok=True)

    # Upgrade old cached palettes so existing cover art also gets the full range.
    if palette_path.exists():
        import json
        try:
            with open(palette_path) as f:
                data = json.load(f)
            colors = tuple(data['colors'])
            if len(colors) >= 5:
                return Palette(colors=colors)
        except Exception:
            pass

    # Download image if not cached
    if not image_path.exists():
        try:
            parsed_url = urlparse(cover_url)
            if parsed_url.scheme == "file":
                source_path = Path(unquote(parsed_url.path))
                image_path.write_bytes(source_path.read_bytes())
            elif not parsed_url.scheme:
                image_path.write_bytes(Path(cover_url).expanduser().read_bytes())
            else:
                response = requests.get(cover_url, timeout=10)
                response.raise_for_status()
                image_path.write_bytes(response.content)
        except Exception as e:
            print(f"[Palette] Failed to download cover: {e}")
            return None

    # Extract palette
    try:
        palette = extract_palette_from_image(image_path)
        # Cache palette
        import json
        with open(palette_path, 'w') as f:
            json.dump({'colors': list(palette.colors)}, f)
        return palette
    except Exception as e:
        print(f"[Palette] Failed to extract palette: {e}")
        return None


def get_fallback_palette() -> Palette:
    """Default fallback palette (warm orange/red)."""
    return Palette(colors=("#ffcf40", "#ff6600", "#d93636", "#b83280", "#471f87"))
