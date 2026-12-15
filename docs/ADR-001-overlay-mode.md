# ADR-001: Overlay Windowing Mode Decision

**Date:** 2026-11-27
**Status:** DECIDED - XWayland on Wayland, X11 Native on X11
**Deciders:** Naman (based on automated + manual X11 + XWayland tests)

---

## Context

We need to display transparent, frameless, always-on-top overlay windows for lyrics and glow effects on Linux Mint Cinnamon. The session may be Wayland or X11. We must determine which Qt platform plugin works reliably:

- **Native Wayland** (`QT_QPA_PLATFORM=wayland` or default on Wayland session)
- **XWayland** (`QT_QPA_PLATFORM=xcb` on Wayland session)
- **X11 Native** (default on X11 session)

Key requirements:
1. Window stays above all other windows (including maximized browser)
2. Transparency works (semi-transparent background)
3. Click-through mode works (`WindowTransparentForInput`) for glow overlay
4. No visual artifacts or flickering

---

## Spike Test Results

### Automated Offscreen Tests (CI-safe)
- ✓ Window flag configurations correct for all three modes
- ✓ Painting logic produces expected output

### Manual Tests

**Test A: X11 Native - Normal Overlay** ✓ PASS
- Window appears, stays on top, transparent, click focus, no artifacts

**Test B: X11 Native - Click-Through Overlay** ✓ PASS
- Window appears, stays on top, transparent, click passthrough, no artifacts

**Test C-A: XWayland - Normal Overlay** ✓ PASS
- Window appears, stays on top, transparent, click focus, no artifacts

**Test C-B: XWayland - Click-Through Overlay** ✓ PASS
- Window appears, stays on top, transparent, click passthrough, no artifacts

**Native Wayland Tests** ✗ FAIL
- Segfault: `Failed to create wl_display (No such file or directory)`

Full results in `spike/TEST_RESULTS.md`.

---

## Decision Matrix

| Scenario | Decision | Rationale |
|----------|----------|-----------|
| Native Wayland (A+B) works fully | Use native Wayland | Best performance, native integration |
| **Only XWayland (C) works fully** | **Use XWayland (`QT_QPA_PLATFORM=xcb`)** | **Verified working on Wayland session** |
| Native normal works, click-through fails | Use native + document limitation | Lyrics work, glow is click-through only |
| XWayland normal works, click-through fails | Use XWayland + document limitation | Same as above |
| Neither works | STOP - offer fallbacks | See Fallback Options below |
| **X11 Native works fully (tested)** | **Use X11 Native** | **Verified working on X11 session** |

---

## Fallback Options

1. **XWayland on Wayland (RECOMMENDED)** - `QT_QPA_PLATFORM=xcb` ✓ VERIFIED
2. **X11 Native on X11** - Run in X11 session (select "Cinnamon (X11)" at login) ✓ VERIFIED
3. **Glow-only Mode** - Skip click-through requirement; glow is purely visual.
4. **Layer Shell Protocol** - Use `wlroots` layer-shell (requires compositor support).
5. **Foreign Toplevel Management** - Track Spotify window and position overlay relative to it.

---

## Decision

**Selected Mode:** 
- **On Wayland session:** XWayland (`QT_QPA_PLATFORM=xcb`)
- **On X11 session:** X11 Native (default)

**Rationale:** 
- XWayland works perfectly for both normal and click-through overlays on Wayland session
- X11 native works perfectly on X11 session
- Native Wayland fails (segfault - `wl_display` not accessible)
- Auto-detect session type and apply appropriate platform

**Configuration:**
```python
# In overlay/surface.py
import os

def setup_platform():
    """Auto-configure Qt platform based on session type."""
    if os.environ.get('WAYLAND_DISPLAY') and not os.environ.get('QT_QPA_PLATFORM'):
        # On Wayland session, use XWayland for reliability
        os.environ['QT_QPA_PLATFORM'] = 'xcb'
        print("[Overlay] Wayland session detected - using XWayland (QT_QPA_PLATFORM=xcb)")
    elif os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY'):
        # On X11 session, use native X11 (default)
        print("[Overlay] X11 session detected - using native X11")
    # If QT_QPA_PLATFORM already set, respect user choice

setup_platform()
```

---

## Consequences

- **Positive**: Overlay works reliably on both Wayland (via XWayland) and X11 sessions
- **Negative**: Requires XWayland on Wayland (slight overhead vs native)
- **Risk**: None - both paths verified working

---

## Next Steps

1. Update `overlay/surface.py` with auto-detection logic
2. Document in README the platform selection
3. Phase 1 (Foundation) complete - proceed with integration