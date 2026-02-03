#!/bin/bash
#
# MintPad Uninstallation Script
# ==============================
# Removes MintPad from the system
#
# Usage: sudo ./uninstall.sh
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check for root privileges
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}Error: Please run as root (use sudo)${NC}"
    echo "Usage: sudo ./uninstall.sh"
    exit 1
fi

echo -e "${YELLOW}Uninstalling MintPad...${NC}"

# Installation paths
APP_DIR="/usr/local/lib/mintpad"
BIN_PATH="/usr/local/bin/mintpad"
DESKTOP_PATH="/usr/share/applications/mintpad.desktop"
ICON_PATH="/usr/share/icons/hicolor/scalable/apps/mintpad.svg"

# Remove files
if [ -d "$APP_DIR" ]; then
    echo "  Removing $APP_DIR"
    rm -rf "$APP_DIR"
fi

if [ -f "$BIN_PATH" ]; then
    echo "  Removing $BIN_PATH"
    rm -f "$BIN_PATH"
fi

if [ -f "$DESKTOP_PATH" ]; then
    echo "  Removing $DESKTOP_PATH"
    rm -f "$DESKTOP_PATH"
fi

if [ -f "$ICON_PATH" ]; then
    echo "  Removing $ICON_PATH"
    rm -f "$ICON_PATH"
fi

# Update icon cache
echo "  Updating icon cache..."
if command -v gtk-update-icon-cache &> /dev/null; then
    gtk-update-icon-cache -f /usr/share/icons/hicolor/ 2>/dev/null || true
fi

# Update desktop database
echo "  Updating desktop database..."
if command -v update-desktop-database &> /dev/null; then
    update-desktop-database /usr/share/applications/ 2>/dev/null || true
fi

echo ""
echo -e "${GREEN}✓ MintPad uninstalled successfully!${NC}"
echo ""
echo -e "${YELLOW}Note: User data was preserved in ~/.local/share/mintpad/${NC}"
echo "To remove user data as well, run:"
echo "  rm -rf ~/.local/share/mintpad"
