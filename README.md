# Lyric Glow Overlay

Synced lyrics and music-reactive screen-edge glow for Spotify on Linux Mint (Cinnamon, Wayland/X11).

## Features

- **Synced Lyrics**: Fetches LRC-format lyrics from LRCLIB, displays current and next line
- **Karaoke Word Highlighting**: Advances an album-colored highlight through the current lyric line
- **Music-Reactive Glow**: Screen-edge glow that pulses on detected beats
- **Click-Through Overlay**: Glow window passes clicks to underlying windows
- **Automatic Track Detection**: Uses MPRIS to detect Spotify playback
- **Cached Lyrics**: Local cache avoids repeated network requests
- **Color Palette**: Extracts colors from album art for glow (fallback to warm theme)

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   Spotify   │────▶│ MPRIS Monitor │────▶│ NowPlaying  │
│   (MPRIS)   │     │  (now_playing)│     │  (dataclass)│
└─────────────┘     └──────────────┘     └──────┬──────┘
                                                 │
                    ┌──────────────┐             │
                    │ LRCLIB Client │◀───────────┘
                    │  (lyrics)    │
                    └──────┬───────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
        ┌───────────┐ ┌───────────┐ ┌───────────┐
        │  Lyrics   │ │   Beat    │ │  Palette  │
        │  Manager  │ │ Detector  │ │  (colors) │
        └─────┬─────┘ └─────┬─────┘ └─────┬─────┘
              │             │             │
              ▼             ▼             ▼
        ┌─────────────────────────────────┐
        │         Event Bus (Qt Signals)   │
        └──────────────┬──────────────────┘
                       │
        ┌──────────────┼──────────────┐
        ▼              ▼              ▼
   ┌──────────┐  ┌──────────┐  ┌──────────┐
   │Lyrics    │  │  Glow    │  │  Config  │
   │Overlay   │  │ Overlay  │  │  (TOML)  │
   └──────────┘  └──────────┘  └──────────┘
```

## Requirements

- Linux Mint Cinnamon (tested on Wayland and X11 sessions)
- Python 3.10+
- Spotify (or any MPRIS-compatible player)
- PipeWire (for audio capture)

## Installation

```bash
# Clone/download the project
cd lyric-glow-overlay

# Run installer
chmod +x install.sh
./install.sh

# Enable auto-start
systemctl --user enable --now lyric-glow-overlay.service
```

## Configuration

Config file: `~/.config/lyric-glow-overlay/config.toml`

The app reads `LYRIC_GLOW_CONFIG` first, then the XDG user config path above,
then the project `config.toml` as a fallback. Restart the app after editing.

```toml
[overlay]
lyric_position = "center"      # "bottom", "top", "center"
lyric_font_size = 36
lyric_font_family = "Sans"
lyric_color = "#ffffff"
lyric_shadow = true
lyric_transition = "cascade"  # "cascade", "wall", "blur", "fisheye"

[glow]
enabled = true
position = "both"              # "left", "right", "both"
width_px = 18
intensity = 0.65
colors = ["#ff6600", "#ff3300"]
beat_threshold = 0.3

[audio]
device = "auto"                # Find a monitor, or set an input device name/index
fft_size = 1024
sample_rate = 44100

[lrclib]
user_agent = "lyric-glow-overlay/0.1.0 ..."
cache_dir = "~/.cache/lyric-glow-overlay/lrclib"
timeout_s = 10.0

[general]
update_interval_ms = 50
log_level = "INFO"
```

`lyric_transition` selects how each new lyric line arrives: `cascade` brings
words in one after another, `wall` slides and tilts the line, `blur` softly
replaces it, and `fisheye` uses a scale-pop. Restart the app after changing
this setting; configuration is read at startup.

## Wayland vs X11

The overlay works on both Wayland and X11 sessions:

| Session | Platform | Notes |
|---------|----------|-------|
| X11 (Cinnamon) | Native X11 | ✅ Fully tested, click-through works |
| Wayland | XWayland (`QT_QPA_PLATFORM=xcb`) | Recommended for Wayland |
| Wayland | Native Wayland | Not tested, may need layer-shell protocol |

For Wayland sessions, the systemd service uses `QT_QPA_PLATFORM=xcb` to run via XWayland.

## Testing

```bash
# Run all tests
python3 -m pytest tests/ -v

# Run specific test suites
python3 -m pytest tests/test_contracts.py -v
python3 -m pytest tests/test_lyrics.py -v
python3 -m pytest tests/test_audio_beat.py -v

# Live LRCLIB test (requires network)
python3 -m pytest tests/test_live_lrclib.py -m live -v
```

## Manual Testing Checklist

See `docs/MANUAL_CHECKLIST.md` for detailed manual verification steps.

## Project Structure

```
lyric-glow-overlay/
├── app/
│   ├── __init__.py
│   ├── main.py              # Entry point
│   ├── config.py            # Configuration loading
│   ├── contracts.py         # Frozen dataclasses (contracts)
│   ├── now_playing.py       # MPRIS monitor
│   ├── lyrics.py            # LRCLIB client + cache
│   ├── lrc.py               # LRC parser
│   ├── audio_beat.py        # Beat detection
│   └── palette.py           # Color extraction
├── overlay/
│   ├── __init__.py
│   └── surface.py           # Overlay window classes
├── tests/
│   ├── conftest.py
│   ├── test_contracts.py
│   ├── test_config.py
│   ├── test_lrc.py
│   ├── test_lyrics.py
│   ├── test_audio_beat.py
│   ├── test_palette.py
│   ├── test_live_lrclib.py
│   └── fixtures/
├── spike/
│   ├── test_overlay.py      # Platform compatibility test
│   ├── test_overlay_offscreen.py
│   └── TEST_RESULTS.md
├── docs/
│   ├── ADR-001-overlay-mode.md
│   └── MANUAL_CHECKLIST.md
├── scripts/
│   └── capture_check.py     # Manual audio capture test
├── config.toml              # Default configuration
├── pyproject.toml           # Project metadata
├── lyric-glow-overlay.service  # systemd user unit
├── install.sh               # Installer
└── README.md
```

## Development

### Adding a new component

1. Define contracts in `app/contracts.py`
2. Implement module in `app/`
3. Write tests in `tests/` using fixtures
4. Connect via EventBus in `app/main.py`

### Running in development

```bash
# With virtual environment
source venv/bin/activate
python3 -m app.main

# Or directly with system python (requires dependencies)
QT_QPA_PLATFORM=xcb python3 -m app.main
```

## Troubleshooting

### Overlay doesn't appear
- Check `QT_QPA_PLATFORM` environment variable
- Try `QT_QPA_PLATFORM=xcb` for Wayland sessions
- Verify compositor supports always-on-top windows

### No lyrics found
- Check LRCLIB cache: `~/.cache/lyric-glow-overlay/lrclib/`
- Verify network connectivity
- Check Spotify track metadata via `playerctl metadata`

### Word highlighting is slightly early or late
- LRCLIB word-synced Lyricsfile timestamps are used when the track has them; other tracks still use the line-timing estimate.
- Set a saved correction for one track (positive values delay the highlight):
  `/usr/bin/python3 scripts/set_lyric_offset.py --artist "Artist" --track "Track" --offset-ms 100`
- Corrections are stored in `~/.cache/lyric-glow-overlay/lrclib/word_sync_overrides.json`.

### No beat detection
- Run manual audio check: `python3 scripts/capture_check.py`
- Check the available capture inputs printed by the app. Set `[audio].device` to
  the monitor input's name or index if automatic selection cannot find it.
- Verify PipeWire monitor source: `pactl list sources | grep monitor`
- Adjust `beat_threshold` in config

### Click-through not working
- Ensure `WindowTransparentForInput` flag is set
- Check compositor supports it (most do on X11/XWayland)

## License

GNU General Public License v3.0 - see LICENSE file for details.

## Credits

- LRCLIB for lyrics API
- mpris2 for MPRIS interface
- PyQt6 for GUI framework
- sounddevice for audio capture
