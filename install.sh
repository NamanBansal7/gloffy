#!/bin/bash
# Install script for lyric-glow-overlay
# Run as user (not root)

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="${HOME}/.config/lyric-glow-overlay"
CACHE_DIR="${HOME}/.cache/lyric-glow-overlay"
SYSTEMD_DIR="${HOME}/.config/systemd/user"

echo "Installing lyric-glow-overlay..."

# Check system Python has required packages
echo "Checking system Python dependencies..."
/usr/bin/python3 -c "import PyQt6, mpris2, numpy, sounddevice, requests, PIL, dbus, yaml" 2>/dev/null || {
    echo "Installing missing system packages..."
    /usr/bin/python3 -m pip install --break-system-packages PyQt6 mpris2 numpy sounddevice requests Pillow PyYAML 2>/dev/null || true
}

# Create config directory
mkdir -p "${CONFIG_DIR}"
mkdir -p "${CACHE_DIR}/lrclib"

# Copy default config if not exists
if [ ! -f "${CONFIG_DIR}/config.toml" ]; then
    echo "Creating default config..."
    cp "${PROJECT_DIR}/config.toml" "${CONFIG_DIR}/config.toml"
fi

# Install systemd user service
mkdir -p "${SYSTEMD_DIR}"
cp "${PROJECT_DIR}/lyric-glow-overlay.service" "${SYSTEMD_DIR}/"

# Reload systemd
systemctl --user daemon-reload

echo ""
echo "Installation complete!"
echo ""
echo "To enable auto-start on login:"
echo "  systemctl --user enable --now lyric-glow-overlay.service"
echo ""
echo "To run manually:"
echo "  /usr/bin/python3 -m app.main"
echo ""
echo "Config file: ${CONFIG_DIR}/config.toml"
echo "Cache directory: ${CACHE_DIR}"
echo ""
echo "Note: For Wayland session, the app auto-detects and uses XWayland (QT_QPA_PLATFORM=xcb)"
