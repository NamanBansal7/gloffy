"""
Overlay surface abstraction - provides platform-independent window creation.
Supports both native Wayland and XWayland (QT_QPA_PLATFORM=xcb) modes.
"""
import os
import random
import time
from dataclasses import dataclass

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter
from PyQt6.QtWidgets import QWidget


class OverlaySurface:
    """
    Factory and base class for overlay windows.
    Handles platform-specific window flag configuration.
    """

    _platform_configured: bool = False

    @classmethod
    def configure_platform(cls):
        """Auto-configure Qt platform based on session type.

        Call this once at application startup before creating any QWidgets.
        """
        if cls._platform_configured:
            return

        # Respect explicit user choice
        if os.environ.get('QT_QPA_PLATFORM'):
            print(f"[OverlaySurface] Using user-specified QT_QPA_PLATFORM={os.environ['QT_QPA_PLATFORM']}")
            cls._platform_configured = True
            return

        # Auto-detect
        if os.environ.get('WAYLAND_DISPLAY'):
            os.environ['QT_QPA_PLATFORM'] = 'xcb'
            print("[OverlaySurface] Wayland session detected - using XWayland (QT_QPA_PLATFORM=xcb)")
        elif os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY'):
            print("[OverlaySurface] X11 session detected - using native X11")
        else:
            print("[OverlaySurface] Session type unknown - letting Qt choose platform")

        cls._platform_configured = True

    @classmethod
    def get_platform(cls) -> str:
        return os.environ.get('QT_QPA_PLATFORM', 'auto')

    @classmethod
    def is_xwayland(cls) -> bool:
        return cls.get_platform() == 'xcb'

    @classmethod
    def is_x11(cls) -> bool:
        return cls.get_platform() == 'xcb' and 'DISPLAY' in os.environ


class OverlayWindow(QWidget):
    """Base overlay window with proper flags for always-on-top, frameless, transparent."""

    def __init__(self, click_through: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.click_through = click_through
        self._setup_window_flags()
        self._setup_attributes()

    def _setup_window_flags(self):
        flags = (
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        if self.click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)

    def _setup_attributes(self):
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def paintEvent(self, event):
        super().paintEvent(event)

    def sizeHint(self):
        from PyQt6.QtCore import QSize
        return QSize(800, 100)


@dataclass
class GlowParticle:
    """A particle that floats around the glow area with fading color."""
    x: float = 0.5
    y: float = 0.5
    vx: float = 0.0
    vy: float = 0.0
    life: float = 1.0
    max_life: float = 3.0
    color_start: tuple = ('#ff6600',)
    color_end: tuple = ('#ff3300',)
    size: float = 8.0
    decay: float = 0.5
    hue_animate: bool = True

    def is_alive(self) -> bool:
        return self.life > 0.01

    def update(self, dt: float, width: int, height: int):
        self.x += self.vx * dt * self.speed
        self.y += self.vy * dt * self.speed
        self.x = self.x % 1.0
        self.y = self.y % 1.0
        self.life -= dt * self.decay
        if random.random() < 0.01:
            self.vx += random.uniform(-0.5, 0.5)
            self.vy += random.uniform(-0.5, 0.5)


class LyricsOverlay(OverlayWindow):
    def __init__(self, font_family: str = "Sans", font_size: int = 24,
                 font_color: str = "#ffffff", shadow: bool = True,
                 position: str = "bottom", parent: QWidget | None = None):
        super().__init__(click_through=True, parent=parent)
        self.font_family = font_family
        self.font_size = font_size
        self.font_color = QColor(font_color)
        self.shadow = shadow
        self.position = position
        self._current_text = ""
        self._previous_text = ""
        self._next_text = ""
        self._text_anim_progress = 0.0
        self._text_anim_target = ""
        self._text_anim_type = "cascade"
        self._text_anim_duration = 0.72
        self._text_anim_start = 0.0
        self._transition_index = 0
        self._text_anim_timer = QTimer(self)
        self._text_anim_timer.setInterval(16)
        self._text_anim_timer.timeout.connect(self._animate_text)

    def _animate_text(self):
        current_time = time.monotonic()
        elapsed = current_time - self._text_anim_start
        if elapsed < self._text_anim_duration:
            self._text_anim_progress = min(1.0, elapsed / self._text_anim_duration)
            self.update()
        else:
            self._text_anim_progress = 1.0
            self._previous_text = ""
            self._text_anim_target = ""
            self._text_anim_start = 0.0
            self._text_anim_timer.stop()

    def set_text(self, current: str, next_text: str = ""):
        self._next_text = next_text
        if current != self._current_text:
            self._previous_text = self._current_text
            self._current_text = current
            self._text_anim_target = current
            self._text_anim_progress = 0.0
            self._text_anim_start = time.monotonic()
            self._transition_index += 1
            self._text_anim_type = ("cascade", "ripple", "split")[self._transition_index % 3]
            word_count = max(1, len(current.split()))
            self._text_anim_duration = min(1.25, 0.52 + word_count * 0.045)
            self._text_anim_timer.start()
            self.update()
        else:
            self._current_text = current
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 120))
        if self._previous_text and self._text_anim_target:
            progress = self._ease_out(self._text_anim_progress)
            painter.save()
            painter.setOpacity(max(0.0, 1.0 - progress))
            old_color = QColor(self.font_color)
            old_color.setAlpha(150)
            self._draw_text_line(
                painter,
                self._previous_text,
                old_color,
                is_current=True,
                y_offset=-18.0 * progress,
            )
            painter.restore()
        if self._current_text:
            if self._text_anim_target:
                self._draw_current_transition(painter)
            else:
                self._draw_text_line(painter, self._current_text, self.font_color, True)
        if self._next_text:
            next_color = QColor(self.font_color)
            next_color.setAlpha(50)
            painter.setOpacity(0.5)
            self._draw_text_line(painter, self._next_text, next_color, is_current=False)
            painter.setOpacity(1.0)

    @staticmethod
    def _ease_out(progress: float) -> float:
        return 1.0 - (1.0 - progress) ** 3

    def _line_baseline(self, metrics: QFontMetricsF, is_current: bool) -> float:
        line_height = metrics.height()
        if self.position == "top":
            return 20.0 + metrics.ascent() + (line_height + 7.0 if not is_current else 0.0)
        if self.position == "bottom":
            return float(self.height()) - 2 * line_height - 12.0 + (
                line_height + 7.0 if not is_current else 0.0
            )
        center = self.height() / 2.0
        return center - line_height / 2.0 + (-line_height / 2.0 if is_current else line_height / 2.0 + 7.0)

    def _draw_current_transition(self, painter: QPainter):
        words = self._current_text.split()
        if not words:
            return

        font = QFont(self.font_family, self.font_size)
        metrics = QFontMetricsF(font)
        word_widths = [metrics.horizontalAdvance(word) for word in words]
        space_width = metrics.horizontalAdvance(" ")
        total_width = sum(word_widths) + space_width * (len(words) - 1)
        start_x = (self.width() - total_width) / 2.0
        baseline = self._line_baseline(metrics, is_current=True)
        stagger = min(0.18, 0.48 / max(1, len(words)))

        painter.save()
        painter.setFont(font)
        x = start_x
        for index, (word, word_width) in enumerate(zip(words, word_widths, strict=True)):
            local = min(1.0, max(0.0, (self._text_anim_progress - index * stagger) / 0.58))
            eased = self._ease_out(local)
            if local <= 0.0:
                x += word_width + space_width
                continue

            if self._text_anim_type == "ripple":
                y_offset = (1.0 - eased) * (14.0 + (index % 2) * 9.0)
            elif self._text_anim_type == "split":
                midpoint = (len(words) - 1) / 2.0
                direction = -1.0 if index < midpoint else 1.0
                x += direction * (1.0 - eased) * 34.0
                y_offset = (1.0 - eased) * 7.0
            else:
                y_offset = (1.0 - eased) * 24.0

            painter.save()
            painter.setOpacity(eased)
            if self.shadow:
                painter.setPen(QColor(0, 0, 0, int(150 * eased)))
                painter.drawText(QPointF(x + 2, baseline + y_offset + 2), word)
            painter.setPen(self.font_color)
            painter.drawText(QPointF(x, baseline + y_offset), word)
            painter.restore()
            x += word_width + space_width
        painter.restore()

        sweep = min(1.0, max(0.0, self._text_anim_progress / 0.68))
        if sweep > 0.0:
            line_y = baseline + 8.0
            line_width = total_width * sweep
            gradient = QLinearGradient(start_x, line_y, start_x + max(1.0, total_width), line_y)
            gradient.setColorAt(0.0, QColor(91, 212, 255, 180))
            gradient.setColorAt(0.72, QColor(117, 194, 255, 220))
            gradient.setColorAt(1.0, QColor(197, 105, 255, 0))
            painter.fillRect(QRectF(start_x, line_y, line_width, 2.0), gradient)

    def _draw_text_line(
        self,
        painter: QPainter,
        text: str,
        color: QColor,
        is_current: bool,
        y_offset: float = 0.0,
    ):
        font = QFont(self.font_family, self.font_size if is_current else max(1, self.font_size - 2))
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        text_width = metrics.horizontalAdvance(text)
        x = (self.width() - text_width) / 2.0
        baseline = self._line_baseline(metrics, is_current) + y_offset
        if self.shadow:
            painter.setPen(QColor(0, 0, 0, 180))
            painter.drawText(QPointF(x + 2, baseline + 2), text)
        painter.setPen(color)
        painter.drawText(QPointF(x, baseline), text)


class GlowOverlay(OverlayWindow):
    def __init__(self, position: str = "both", width_px: int = 8,
                 intensity: float = 0.6, colors: tuple[str, ...] = ("#ff6600", "#ff3300"),
                 parent: QWidget | None = None):
        super().__init__(click_through=True, parent=parent)
        self.glow_position = position
        self.glow_width = width_px
        self.intensity = intensity
        self.colors = [QColor(c) for c in colors]
        self._beat_strength = 0.0
        self._beat_time = 0.0
        self._beat_hue = 0.0
        self._last_anim_time = None
        self._last_beat_time = 0.0
        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(16)
        self._animation_timer.timeout.connect(self._animate)

    def trigger_beat(self, strength: float):
        self._beat_strength = min(1.0, strength)
        self._beat_time = 0.0
        self._last_beat_time = time.monotonic()
        if not self._animation_timer.isActive():
            self._animation_timer.start()
        self.update()

    def _animate(self):
        current_time = time.monotonic()
        if self._last_anim_time is not None:
            dt = current_time - self._last_anim_time
        else:
            dt = 0.016
        self._last_anim_time = current_time
        self._beat_hue = (self._beat_hue + dt * 30) % 360
        decay_factor = 0.95 ** (dt / 0.016)
        self._beat_strength *= decay_factor
        if self._beat_strength < 0.01:
            self._beat_strength = 0.0
            self._animation_timer.stop()
        self._beat_time += dt
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self._beat_strength <= 0:
            return
        rect = self.rect()
        alpha = int(255 * self.intensity * self._beat_strength)
        if self.glow_position in ("left", "both"):
            self._draw_edge_glow(painter, 0, rect.height(), alpha, is_left=True)
        if self.glow_position in ("right", "both"):
            self._draw_edge_glow(painter, rect.width() - self.glow_width, rect.height(), alpha, is_left=False)

    def _draw_edge_glow(self, painter: QPainter, x: int, height: int, alpha: int, is_left: bool):
        gradient = QLinearGradient()
        if is_left:
            gradient = QLinearGradient(QPointF(x, 0), QPointF(x + self.glow_width, 0))
        else:
            gradient = QLinearGradient(QPointF(x + self.glow_width, 0), QPointF(x, 0))
        color1 = QColor(self.colors[0])
        color2 = QColor(self.colors[1])
        if hasattr(self, '_beat_hue') and self._beat_strength > 0.1:
            hue_shift = self._beat_hue
            color1 = QColor.fromHsvF((color1.hsvHueF() + hue_shift / 360.0) % 1.0,
                                      color1.saturationF(), color1.valueF())
            color2 = QColor.fromHsvF((color2.hsvHueF() + hue_shift / 360.0) % 1.0,
                                      color2.saturationF(), color2.valueF())
        c1 = QColor(color1)
        c2 = QColor(color2)
        c1.setAlpha(alpha)
        c2.setAlpha(alpha // 3)
        gradient.setColorAt(0, c1)
        gradient.setColorAt(1, c2)
        trail_alpha = alpha // 2
        trail_width = self.glow_width * 2
        if is_left:
            trail_gradient = QLinearGradient(QPointF(x - self.glow_width, 0), QPointF(x + self.glow_width, 0))
        else:
            trail_gradient = QLinearGradient(QPointF(x + self.glow_width * 2, 0), QPointF(x - self.glow_width, 0))
        trail_c1 = QColor(color1)
        trail_c2 = QColor(color2)
        trail_c1.setAlpha(trail_alpha)
        trail_c2.setAlpha(trail_alpha // 3)
        trail_gradient.setColorAt(0, trail_c1)
        trail_gradient.setColorAt(1, trail_c2)
        painter.fillRect(x, 0, self.glow_width, height, gradient)
        painter.fillRect(x - self.glow_width, 0, trail_width, height, trail_gradient)
