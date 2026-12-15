from PyQt6.QtCore import QProcessEnvironment

from app.rune_overlay import configure_rune_environment


def test_xcb_selection_forces_rune_to_use_x11_for_overlay_stacking():
    environment = QProcessEnvironment()
    environment.insert("QT_QPA_PLATFORM", "xcb")
    environment.insert("WAYLAND_DISPLAY", "wayland-0")
    environment.insert("WAYLAND_SOCKET", "7")
    environment.insert("DISPLAY", ":0")
    environment.insert("LC_ALL", "C")

    assert configure_rune_environment(environment, "linux")
    assert not environment.contains("WAYLAND_DISPLAY")
    assert not environment.contains("WAYLAND_SOCKET")
    assert environment.value("DISPLAY") == ":0"
    assert environment.value("LC_CTYPE") == "C.UTF-8"
    assert not environment.contains("LC_ALL")


def test_wayland_selection_keeps_the_wayland_backend():
    environment = QProcessEnvironment()
    environment.insert("QT_QPA_PLATFORM", "wayland")
    environment.insert("WAYLAND_DISPLAY", "wayland-0")

    assert not configure_rune_environment(environment, "linux")
    assert environment.value("WAYLAND_DISPLAY") == "wayland-0"

