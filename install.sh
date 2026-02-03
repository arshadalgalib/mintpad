#!/bin/bash
#
# MintPad Installation Script
# ============================
# Installs MintPad system-wide on Linux Mint / Ubuntu / Debian
#
# Usage: sudo ./install.sh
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
    echo "Usage: sudo ./install.sh"
    exit 1
fi

echo -e "${GREEN}Installing MintPad...${NC}"

# Get the directory where the script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Installation paths
APP_DIR="/usr/local/lib/mintpad"
BIN_PATH="/usr/local/bin/mintpad"
DESKTOP_PATH="/usr/share/applications/mintpad.desktop"
ICON_PATH="/usr/share/icons/hicolor/256x256/apps/mintpad.png"

# Create directories
mkdir -p "$APP_DIR"
mkdir -p "$(dirname "$ICON_PATH")"

# Install all Python modules
echo "  Installing application to $APP_DIR"
cp "$SCRIPT_DIR/notepad.py" "$APP_DIR/"
cp "$SCRIPT_DIR/rich_text.py" "$APP_DIR/"
cp "$SCRIPT_DIR/clipboard_handler.py" "$APP_DIR/"
cp "$SCRIPT_DIR/pdf_export.py" "$APP_DIR/"
cp "$SCRIPT_DIR/dialogs.py" "$APP_DIR/"

# Create launcher script
echo "  Creating launcher at $BIN_PATH"
cat > "$BIN_PATH" << 'EOF'
#!/bin/bash
cd /usr/local/lib/mintpad
exec python3 notepad.py "$@"
EOF
chmod +x "$BIN_PATH"

# Install the desktop file
echo "  Installing desktop entry to $DESKTOP_PATH"
cp "$SCRIPT_DIR/mintpad.desktop" "$DESKTOP_PATH"

# Install the icon
echo "  Installing icon to $ICON_PATH"
cp "$SCRIPT_DIR/mintpad.png" "$ICON_PATH"
# Also copy to app directory for fallback
cp "$SCRIPT_DIR/mintpad.png" "$APP_DIR/"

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
echo -e "${GREEN}✓ MintPad installed successfully!${NC}"
echo ""
echo "You can now:"
echo "  • Launch from the application menu (search for 'MintPad')"
echo "  • Run from terminal: mintpad"
echo ""
echo -e "${YELLOW}Note: You may need to log out and back in for the menu icon to appear.${NC}"
