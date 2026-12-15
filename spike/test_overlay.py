#!/usr/bin/env python3
"""
Wayland/XWayland overlay spike test for Linux Mint Cinnamon.

Tests three window configurations:
A. Transparent, frameless, always-on-top (native Wayland)
B. Same with WindowTransparentForInput (click-through) (native Wayland)
C. Both A and B with QT_QPA_PLATFORM=xcb (XWayland)

Run with: python3 test_overlay.py [A|B|C|all]
"""

import sys
import os
from typing import Optional

from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPainter, QColor, QFont


class OverlayWindow(QWidget):
    """Test overlay window with configurable flags."""

    def __init__(self, click_through: bool = False, title: str = "Overlay Test"):
        super().__init__()
        self.click_through = click_through
        self.setWindowTitle(title)
        self.resize(400, 200)
        self.move(100, 100)

        # Core window flags for overlay
        flags = (
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )

        if click_through:
            flags |= Qt.WindowType.WindowTransparentForInput

        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        # Timer to auto-close for CI/testing
        self.close_timer = QTimer(self)
        self.close_timer.setSingleShot(True)
        self.close_timer.timeout.connect(self.close)
        self.close_timer.start(10000)  # 10 seconds

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Semi-transparent background
        painter.fillRect(self.rect(), QColor(0, 0, 0, 180))

        # Border
        painter.setPen(QColor(0, 255, 0, 255))
        painter.drawRect(self.rect().adjusted(1, 1, -2, -2))

        # Text
        painter.setPen(QColor(255, 255, 255, 255))
        painter.setFont(QFont("Sans", 14))

        mode = "CLICK-THROUGH" if self.click_through else "NORMAL"
        platform = os.environ.get("QT_QPA_PLATFORM", "wayland (native)")

        text = f"Overlay Test: {mode}\nPlatform: {platform}\n\nClick me - does it pass through?\nCloses in 10 seconds"
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, text)

    def mousePressEvent(self, event):
        print(f"[{self.windowTitle()}] Mouse press at {event.position()}")
        super().mousePressEvent(event)


def run_test(click_through: bool, title: str):
    """Run a single test window."""
    app = QApplication.instance() or QApplication(sys.argv)
    window = OverlayWindow(click_through=click_through, title=title)
    window.show()
    print(f"Showing: {title}")
    print(f"  Flags: Frameless | StaysOnTop | Tool {'| TransparentForInput' if click_through else ''}")
    print(f"  Platform: {os.environ.get('QT_QPA_PLATFORM', 'wayland (native)')}")
    return app.exec()


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 test_overlay.py [A|B|C|all]")
        print("  A: Native Wayland - normal overlay")
        print("  B: Native Wayland - click-through overlay")
        print("  C: XWayland (QT_QPA_PLATFORM=xcb) - both A and B")
        print("  all: Run all tests sequentially")
        sys.exit(1)

    test_mode = sys.argv[1].upper()

    if test_mode == "A":
        # Native Wayland - normal
        os.environ.pop("QT_QPA_PLATFORM", None)
        run_test(False, "Test A: Native Wayland - Normal")

    elif test_mode == "B":
        # Native Wayland - click-through
        os.environ.pop("QT_QPA_PLATFORM", None)
        run_test(True, "Test B: Native Wayland - Click-Through")

    elif test_mode == "C":
        # XWayland - both
        os.environ["QT_QPA_PLATFORM"] = "xcb"
        app = QApplication(sys.argv)

        win_a = OverlayWindow(False, "Test C-A: XWayland - Normal")
        win_b = OverlayWindow(True, "Test C-B: XWayland - Click-Through")
        win_a.show()
        win_b.move(100, 350)
        win_b.show()

        print("Showing both XWayland windows")
        print("  Platform: xcb (XWayland)")
        app.exec()

    elif test_mode == "ALL":
        print("=" * 60)
        print("RUNNING ALL TESTS SEQUENTIALLY")
        print("=" * 60)

        # Test A
        print("\n>>> TEST A: Native Wayland - Normal")
        os.environ.pop("QT_QPA_PLATFORM", None)
        run_test(False, "Test A: Native Wayland - Normal")

        # Test B
        print("\n>>> TEST B: Native Wayland - Click-Through")
        os.environ.pop("QT_QPA_PLATFORM", None)
        run_test(True, "Test B: Native Wayland - Click-Through")

        # Test C
        print("\n>>> TEST C: XWayland - Both")
        os.environ["QT_QPA_PLATFORM"] = "xcb"
        app = QApplication(sys.argv)
        win_a = OverlayWindow(False, "Test C-A: XWayland - Normal")
        win_b = OverlayWindow(True, "Test C-B: XWayland - Click-Through")
        win_a.show()
        win_b.move(100, 350)
        win_b.show()
        app.exec()

    else:
        print(f"Unknown test mode: {test_mode}")
        sys.exit(1)


if __name__ == "__main__":
    main()