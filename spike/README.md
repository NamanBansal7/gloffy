# Wayland/XWayland Overlay Spike Test

This spike determines which windowing mode works for transparent, always-on-top overlays on Linux Mint Cinnamon (Wayland session).

## Test Modes

| Mode | Platform | Window Type | Click-Through |
|------|----------|-------------|---------------|
| A | Native Wayland | Normal overlay | No |
| B | Native Wayland | Click-through overlay | Yes |
| C | XWayland (QT_QPA_PLATFORM=xcb) | Both A and B | Both |

## How to Run

### Prerequisites
```bash
pip install PyQt6
```

### Run Individual Tests
```bash
# Test A: Native Wayland - normal overlay
python3 test_overlay.py A

# Test B: Native Wayland - click-through overlay
python3 test_overlay.py B

# Test C: XWayland - both normal and click-through
python3 test_overlay.py C

# Run all sequentially
python3 test_overlay.py ALL
```

### What to Observe

For each test window that appears:

1. **Always-on-top**: Open a browser (Firefox/Chrome) and maximize it. The test window should stay **above** the browser.
2. **Transparency**: You should see a semi-transparent dark green box with white text.
3. **Click-through (Test B and C-B only)**: Click on the test window. The click should **pass through** to whatever is underneath (e.g., the browser). The window should NOT receive focus.
4. **Normal (Test A and C-A)**: Click on the test window. It should receive focus (window decoration may appear briefly).

## Manual Checklist

Record your results for each test:

### Test A: Native Wayland - Normal
- [ ] Window appears
- [ ] Window stays above maximized browser
- [ ] Window is semi-transparent (can see content behind)
- [ ] Click on window → window receives focus
- [ ] No visual artifacts/flickering

### Test B: Native Wayland - Click-Through
- [ ] Window appears
- [ ] Window stays above maximized browser
- [ ] Window is semi-transparent
- [ ] Click on window → click passes through to browser underneath
- [ ] Window does NOT receive focus
- [ ] No visual artifacts/flickering

### Test C-A: XWayland - Normal
- [ ] Window appears
- [ ] Window stays above maximized browser
- [ ] Window is semi-transparent
- [ ] Click on window → window receives focus
- [ ] No visual artifacts/flickering

### Test C-B: XWayland - Click-Through
- [ ] Window appears
- [ ] Window stays above maximized browser
- [ ] Window is semi-transparent
- [ ] Click on window → click passes through to browser underneath
- [ ] Window does NOT receive focus
- [ ] No visual artifacts/flickering

## Reporting Results

Please run all four tests and paste the results in this format:

```
Test A: Native Wayland - Normal
  Window appears: YES/NO
  Stays on top: YES/NO
  Transparent: YES/NO
  Click behavior: FOCUS / PASSTHROUGH
  Artifacts: NONE / FLICKERING / OTHER

Test B: Native Wayland - Click-Through
  Window appears: YES/NO
  Stays on top: YES/NO
  Transparent: YES/NO
  Click behavior: FOCUS / PASSTHROUGH
  Artifacts: NONE / FLICKERING / OTHER

Test C-A: XWayland - Normal
  Window appears: YES/NO
  Stays on top: YES/NO
  Transparent: YES/NO
  Click behavior: FOCUS / PASSTHROUGH
  Artifacts: NONE / FLICKERING / OTHER

Test C-B: XWayland - Click-Through
  Window appears: YES/NO
  Stays on top: YES/NO
  Transparent: YES/NO
  Click behavior: FOCUS / PASSTHROUGH
  Artifacts: NONE / FLICKERING / OTHER
```

## Decision Matrix (ADR-001)

Based on results, we'll decide:

| Scenario | Decision |
|----------|----------|
| Native Wayland (A+B) works fully | Use native Wayland |
| Only XWayland (C) works fully | Use XWayland (QT_QPA_PLATFORM=xcb) |
| Native normal works, click-through fails | Use native + document limitation |
| XWayland normal works, click-through fails | Use XWayland + document limitation |
| Neither works | STOP - report to user, offer fallbacks |

## Fallback Options (if neither works)
1. Run overlay in X11 session (log out, select "Cinnamon (X11)" at login)
2. Glow-only mode (no click-through needed, just visual)
3. Use a different compositor/wayland protocol (layer-shell, foreign-toplevel)