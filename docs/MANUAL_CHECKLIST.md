# Manual Verification Checklist

This document lists manual tests that must be performed on a real Linux Mint system with a graphical session. These tests cannot be automated in CI.

## Prerequisites

- Linux Mint Cinnamon (tested on both Wayland and X11 sessions)
- Spotify running and playing music
- Project installed via `./install.sh` or running from venv

## Test 1: Overlay Window Basics

Run the spike test to verify platform compatibility:

```bash
# On X11 session (default)
python3 spike/test_overlay.py ALL

# On Wayland session
QT_QPA_PLATFORM=wayland python3 spike/test_overlay.py A
QT_QPA_PLATFORM=wayland python3 spike/test_overlay.py B
QT_QPA_PLATFORM=xcb python3 spike/test_overlay.py C
```

### Checklist

- [ ] Test A: Native Wayland - Normal overlay appears, stays on top, semi-transparent, receives clicks
- [ ] Test B: Native Wayland - Click-through overlay appears, stays on top, semi-transparent, clicks pass through
- [ ] Test C-A: XWayland - Normal overlay works
- [ ] Test C-B: XWayland - Click-through overlay works

**Record results in `spike/TEST_RESULTS.md`**

## Test 2: Main Application Startup

```bash
# From project directory
source venv/bin/activate
python3 -m app.main
```

### Checklist

- [ ] Application starts without errors
- [ ] Lyrics overlay window appears (semi-transparent bar at bottom/top/center)
- [ ] Glow overlay window appears (full-screen, click-through)
- [ ] No immediate crash or segfault
- [ ] Log output shows "[LyricGlowApp] Started" and "[LyricGlowApp] Overlays created"

## Test 3: Spotify Integration

With Spotify playing a track:

### Checklist

- [ ] Lyrics overlay shows current track lyrics (or "(no lyrics found)")
- [ ] Lyrics update as track progresses
- [ ] Next lyric line shown faded below/above current
- [ ] Track change detected - lyrics update for new track
- [ ] Pause/play detected - lyrics freeze/resume
- [ ] Console shows "[LyricGlowApp] NowPlaying: ..." updates

## Test 4: Beat Detection & Glow

Play a track with clear beats (electronic, pop, rock):

### Checklist

- [ ] Glow appears on screen edges (left, right, or both per config)
- [ ] Glow pulses in sync with audible beats
- [ ] Glow intensity matches beat strength
- [ ] Glow colors match config (or fallback warm orange/red)
- [ ] Glow decays smoothly between beats
- [ ] No glow during silence/pauses
- [ ] CPU usage reasonable (< 10% on modern CPU, check with `top`)

## Test 5: Click-Through Behavior

With glow overlay active:

### Checklist

- [ ] Click on glow area - click passes to window underneath (browser, terminal, etc.)
- [ ] Click on lyrics area - click passes through (lyrics window has click_through=False)
- [ ] No window focus stealing when clicking overlays
- [ ] Can interact with maximized browser while overlays visible

## Test 6: Configuration

Edit `~/.config/lyric-glow-overlay/config.toml`:

### Checklist

- [ ] Change `lyric_position` to "top" - lyrics move to top
- [ ] Change `lyric_font_size` - text size changes
- [ ] Change `glow_enabled` to false - glow disappears
- [ ] Change `glow_position` to "left" - only left edge glows
- [ ] Change `beat_threshold` - sensitivity changes
- [ ] Restart app - config changes take effect

## Test 7: Systemd Service

```bash
systemctl --user enable --now lyric-glow-overlay.service
systemctl --user status lyric-glow-overlay.service
journalctl --user -u lyric-glow-overlay.service -f
```

### Checklist

- [ ] Service starts successfully
- [ ] Logs show startup messages
- [ ] Overlays appear after login (if enabled)
- [ ] Service restarts on crash (test with `pkill -f app.main`)

## Test 8: Wayland Session (if available)

Log out, select "Cinnamon (Wayland)" at login, log in:

### Checklist

- [ ] Run spike tests on Wayland (see Test 1)
- [ ] Run main app with `QT_QPA_PLATFORM=xcb` (XWayland)
- [ ] Verify all functionality works on Wayland via XWayland
- [ ] Record any differences from X11 session

## Test 9: Edge Cases

### Checklist

- [ ] Spotify not running - app handles gracefully (shows placeholder)
- [ ] Track with no lyrics on LRCLIB - shows "(no lyrics found)"
- [ ] Very long track (> 10 min) - lyrics still sync
- [ ] Track with multiple timestamps per line - all displayed
- [ ] Rapid track skipping - no crashes or lyric flickering
- [ ] Network disconnect - cached lyrics still work
- [ ] High DPI display - overlays scale correctly

## Test 10: Performance

### Checklist

- [ ] Memory usage stable over 30 minutes (check with `ps aux`)
- [ ] No memory leaks (monitor with `valgrind` or `heaptrack` if available)
- [ ] Frame rate smooth (no visible stutter in glow animation)
- [ ] Battery impact minimal on laptop

## Reporting Results

For each test section, record:
- **PASS/FAIL** status
- **Observations** (any issues, visual artifacts, timing problems)
- **Environment** (X11/Wayland, kernel version, driver)

Example:
```
Test 3: Spotify Integration - PASS
  - Lyrics sync correctly
  - Track change detected within 1 second
  - Environment: Linux Mint 21.3, X11, NVIDIA 535 driver
```

## Known Issues / Limitations

1. **Wayland native**: Not tested; XWayland (`QT_QPA_PLATFORM=xcb`) recommended
2. **MPRIS cover art**: Album art URL fetching not implemented; uses fallback palette
3. **Multi-monitor**: Glow only on primary screen; lyrics span all screens
4. **Non-Spotify players**: May work if MPRIS-compatible; untested
5. **High DPI**: Scaling depends on Qt auto-detection

## Sign-off

| Test | Status | Tester | Date |
|------|--------|--------|------|
| 1. Overlay Window Basics |  |  |  |
| 2. Main Application Startup |  |  |  |
| 3. Spotify Integration |  |  |  |
| 4. Beat Detection & Glow |  |  |  |
| 5. Click-Through Behavior |  |  |  |
| 6. Configuration |  |  |  |
| 7. Systemd Service |  |  |  |
| 8. Wayland Session |  |  |  |
| 9. Edge Cases |  |  |  |
| 10. Performance |  |  |  |

**Overall**: READY FOR USE / NEEDS FIXES