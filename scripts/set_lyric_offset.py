#!/usr/bin/env python3
"""Save a manual, per-track lyric timing correction in the LRCLIB cache."""

import argparse
import json
import os
import tempfile
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artist", required=True)
    parser.add_argument("--track", required=True)
    parser.add_argument(
        "--offset-ms",
        required=True,
        type=float,
        help="Correction to add to all lyric timestamps; positive delays highlighting.",
    )
    parser.add_argument(
        "--cache-dir",
        default="~/.cache/lyric-glow-overlay/lrclib",
        help="LRCLIB cache directory (default: %(default)s)",
    )
    args = parser.parse_args()
    track_key = f"{args.artist.lower().strip()} - {args.track.lower().strip()}"
    cache_dir = Path(args.cache_dir).expanduser()
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "word_sync_overrides.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"version": 1, "tracks": {}}
    except (OSError, json.JSONDecodeError) as error:
        parser.error(f"cannot read {path}: {error}")
    data.setdefault("version", 1)
    data.setdefault("tracks", {})[track_key] = {"offset_ms": args.offset_ms}
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=cache_dir, delete=False
    ) as temp_file:
        json.dump(data, temp_file, indent=2, ensure_ascii=False)
        temp_file.write("\n")
        temp_path = Path(temp_file.name)
    os.replace(temp_path, path)
    print(f"Saved {args.offset_ms:+.0f} ms for {track_key!r} in {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
