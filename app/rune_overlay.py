"""Optional line protocol adapter for the Rune overlay prototype."""

import json
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, Qt, QThread, pyqtSignal, pyqtSlot


def configure_rune_environment(
    environment: QProcessEnvironment, platform_name: str | None = None
) -> bool:
    """Match Rune's Linux window backend to an explicit Qt XCB selection."""
    environment.remove("LC_ALL")
    environment.insert("LC_CTYPE", "C.UTF-8")

    # QT_QPA_PLATFORM only selects Qt's backend. Rune uses winit, which prefers
    # Wayland whenever WAYLAND_DISPLAY is set; winit currently ignores AlwaysOnTop
    # there. Match an explicit XCB choice so the full-screen overlay is stacked above
    # other windows by X11/XWayland as requested by WindowOptions::overlay.
    qt_platform = environment.value("QT_QPA_PLATFORM").split(":", 1)[0]
    system = platform_name or sys.platform
    use_x11 = system.startswith("linux") and qt_platform == "xcb"
    if use_x11:
        environment.remove("WAYLAND_DISPLAY")
        environment.remove("WAYLAND_SOCKET")
    return use_x11


class RuneOverlayBridge(QObject):
    """Owns the Rune sidecar process and sends it compact NDJSON state updates."""

    finished = pyqtSignal(int)
    _queued_write = pyqtSignal(bytes)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
        self.process.finished.connect(lambda code, _status: self.finished.emit(code))
        self._queued_write.connect(self._write_message, Qt.ConnectionType.QueuedConnection)

    @staticmethod
    def executable() -> Path:
        return Path(__file__).resolve().parent.parent / "spike" / "rune-glow-prototype" / "target" / "release" / "rune-glow-prototype"

    def start(self) -> bool:
        binary = self.executable()
        if not binary.is_file():
            print(f"[RuneOverlayBridge] Sidecar not built: {binary}")
            return False

        environment = QProcessEnvironment.systemEnvironment()
        if configure_rune_environment(environment):
            print("[RuneOverlayBridge] Using X11 for Rune overlay (QT_QPA_PLATFORM=xcb)")
        self.process.setProcessEnvironment(environment)
        self.process.start(str(binary), [])
        if not self.process.waitForStarted(2000):
            print(f"[RuneOverlayBridge] Could not start sidecar: {self.process.errorString()}")
            return False
        print("[RuneOverlayBridge] Rune overlay started")
        return True

    @property
    def is_running(self) -> bool:
        return self.process.state() == QProcess.ProcessState.Running

    def send(self, kind: str, **payload) -> None:
        message = {"type": kind, **payload}
        encoded = (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if QThread.currentThread() == self.thread():
            self._write_message(encoded)
        else:
            self._queued_write.emit(encoded)

    @pyqtSlot(bytes)
    def _write_message(self, message: bytes) -> None:
        if self.is_running:
            self.process.write(message)

    def stop(self) -> None:
        if self.is_running:
            self.send("quit")
            if not self.process.waitForFinished(600):
                self.process.terminate()
                if not self.process.waitForFinished(600):
                    self.process.kill()
