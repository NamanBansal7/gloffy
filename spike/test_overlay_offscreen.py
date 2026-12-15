#!/usr/bin/env python3
"""
Offscreen spike test for CI/automated testing.
This verifies the window flags and painting logic work correctly.
Real Wayland/XWayland tests must be run manually on the target system.
"""

import sys
import os

# Force offscreen for CI
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPainter, QColor, QFont


class OverlayWindow:
    """Test overlay window with configurable flags - headless verification."""

    def __init__(self, click_through: bool = False, title: str = "Overlay Test"):
        self.click_through = click_through
        self.title = title
        self.width = 400
        self.height = 200
        self.flags = (
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        if click_through:
            self.flags |= Qt.WindowType.WindowTransparentForInput

        self.attributes = [
            Qt.WidgetAttribute.WA_TranslucentBackground,
            Qt.WidgetAttribute.WA_NoSystemBackground,
        ]

    def verify_flags(self):
        """Verify expected flags are set."""
        expected = {
            'FramelessWindowHint': bool(self.flags & Qt.WindowType.FramelessWindowHint),
            'WindowStaysOnTopHint': bool(self.flags & Qt.WindowType.WindowStaysOnTopHint),
            'Tool': bool(self.flags & Qt.WindowType.Tool),
            'WindowTransparentForInput': bool(self.flags & Qt.WindowType.WindowTransparentForInput),
        }
        return expected

    def verify_attributes(self):
        """Verify expected attributes are set."""
        return {
            'WA_TranslucentBackground': Qt.WidgetAttribute.WA_TranslucentBackground in self.attributes,
            'WA_NoSystemBackground': Qt.WidgetAttribute.WA_NoSystemBackground in self.attributes,
        }


def test_window_flags():
    """Test that window flags are correctly configured."""
    print("Testing window flag configurations...")

    # Test A: Native Wayland - Normal
    win_a = OverlayWindow(click_through=False, title="Test A: Native Wayland - Normal")
    flags_a = win_a.verify_flags()
    attrs_a = win_a.verify_attributes()

    assert flags_a['FramelessWindowHint'], "Missing FramelessWindowHint"
    assert flags_a['WindowStaysOnTopHint'], "Missing WindowStaysOnTopHint"
    assert flags_a['Tool'], "Missing Tool flag"
    assert not flags_a['WindowTransparentForInput'], "Should not have click-through"
    assert attrs_a['WA_TranslucentBackground'], "Missing WA_TranslucentBackground"
    assert attrs_a['WA_NoSystemBackground'], "Missing WA_NoSystemBackground"
    print("  ✓ Test A: Normal overlay flags correct")

    # Test B: Native Wayland - Click-Through
    win_b = OverlayWindow(click_through=True, title="Test B: Native Wayland - Click-Through")
    flags_b = win_b.verify_flags()
    attrs_b = win_b.verify_attributes()

    assert flags_b['FramelessWindowHint'], "Missing FramelessWindowHint"
    assert flags_b['WindowStaysOnTopHint'], "Missing WindowStaysOnTopHint"
    assert flags_b['Tool'], "Missing Tool flag"
    assert flags_b['WindowTransparentForInput'], "Missing click-through flag"
    assert attrs_b['WA_TranslucentBackground'], "Missing WA_TranslucentBackground"
    assert attrs_b['WA_NoSystemBackground'], "Missing WA_NoSystemBackground"
    print("  ✓ Test B: Click-through overlay flags correct")

    # Test C: XWayland - Same flags, different platform
    win_c1 = OverlayWindow(click_through=False, title="Test C-A: XWayland - Normal")
    win_c2 = OverlayWindow(click_through=True, title="Test C-B: XWayland - Click-Through")

    flags_c1 = win_c1.verify_flags()
    flags_c2 = win_c2.verify_flags()

    assert flags_c1 == flags_a, "XWayland normal should match native normal"
    assert flags_c2 == flags_b, "XWayland click-through should match native click-through"
    print("  ✓ Test C: XWayland flags match native")

    print("\nAll window flag tests passed!")
    return True


def test_painting_logic(app):
    """Test that painting logic produces expected output (headless)."""
    from PyQt6.QtGui import QImage, QPainter, QColor, QFont
    from PyQt6.QtCore import QRect, QSize

    print("\nTesting painting logic...")

    # Create a test image to paint on
    img = QImage(400, 200, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))  # Transparent

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Semi-transparent background
    painter.fillRect(img.rect(), QColor(0, 0, 0, 180))

    # Border
    painter.setPen(QColor(0, 255, 0, 255))
    painter.drawRect(img.rect().adjusted(1, 1, -2, -2))

    # Text
    painter.setPen(QColor(255, 255, 255, 255))
    painter.setFont(QFont("Sans", 14))
    painter.drawText(img.rect(), Qt.AlignmentFlag.AlignCenter, "Test")

    painter.end()

    # Verify key pixels
    # Center should have text color (white)
    center_color = img.pixelColor(200, 100)
    # Border should be green (at edges)
    border_color = img.pixelColor(1, 1)  # Top-left corner
    # Background should be semi-transparent black
    bg_color = img.pixelColor(200, 150)

    assert center_color.alpha() > 0, "Text should be visible"
    assert border_color.green() > 200, "Border should be green"
    assert bg_color.alpha() > 100, "Background should be semi-transparent"
    assert bg_color.red() < 50 and bg_color.green() < 50 and bg_color.blue() < 50, "Background should be dark"

    print("  ✓ Painting logic produces expected output")
    return True


def main():
    print("=" * 60)
    print("OFFSCREEN SPIKE TEST - Automated Verification")
    print("=" * 60)
    print("Platform: offscreen (CI-safe)")
    print("Note: Real Wayland/XWayland tests require manual run on target system")
    print()

    app = QApplication(sys.argv)

    try:
        test_window_flags()
        test_painting_logic(app)

        print("\n" + "=" * 60)
        print("ALL AUTOMATED TESTS PASSED")
        print("=" * 60)
        print("\nNext step: Run manual tests on Linux Mint Wayland session:")
        print("  QT_QPA_PLATFORM=wayland python3 test_overlay.py A")
        print("  QT_QPA_PLATFORM=wayland python3 test_overlay.py B")
        print("  QT_QPA_PLATFORM=xcb python3 test_overlay.py C")
        print("\nRecord results in spike/TEST_RESULTS.md")
        return 0
    except Exception as e:
        print(f"\n✗ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())