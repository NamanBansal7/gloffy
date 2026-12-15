# Skills Used in This Project

## Built-in Skills
- **find-skills**: Used to discover available skills in the session (listed at start)
- **graphify**: Referenced for knowledge graph capabilities (not actively used yet)
- **code-review**: Will be used for review phase
- **tdd**: Test-driven development methodology followed throughout

## External Dependencies Installed
| Package | Version | Purpose |
|---------|---------|---------|
| PyQt6 | 6.12.1 | GUI framework for overlay windows |
| pytest | 9.2.0 | Test framework |
| pytest-qt | 4.5.0 | Qt integration for pytest |
| mpris2 | 1.0.2 | MPRIS2 client for Spotify metadata |
| requests | (pending) | HTTP client for LRCLIB API |

## System Packages (installed by user)
- libxcb-cursor0 - Required for Qt XCB platform plugin

## Manual Testing
- Spike tests for Wayland/XWayland overlay compatibility
- Results recorded in `spike/TEST_RESULTS.md`
- ADR-001 documents the overlay mode decision

## Project Structure Created
- `spike/` - Platform compatibility tests
- `app/` - Core application logic (contracts, config, lrc parser, now_playing, lyrics, audio, palette)
- `overlay/` - GUI overlay windows (surface, lyrics_window, glow_window)
- `tests/` - Unit tests with fixtures
- `docs/` - Architecture decision records
- `scripts/` - Manual verification scripts