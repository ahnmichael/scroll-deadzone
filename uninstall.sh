#!/bin/bash
#
# Scroll Dead Zone Filter - Uninstall Script
# ==========================================
# Completely removes the scroll dead zone filter and restores
# normal mouse operation.
#
# Run with: sudo bash uninstall.sh
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${YELLOW}======================================${NC}"
echo -e "${YELLOW}Scroll Dead Zone Filter - Uninstaller${NC}"
echo -e "${YELLOW}======================================${NC}"
echo

# Check for root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}ERROR: This script must be run as root.${NC}"
    echo "Use: sudo bash uninstall.sh"
    exit 1
fi

echo -e "${YELLOW}Step 1: Stopping and disabling service...${NC}"
systemctl stop scroll-deadzone 2>/dev/null || true
systemctl disable scroll-deadzone 2>/dev/null || true
echo "  Service stopped and disabled."

echo
echo -e "${YELLOW}Step 2: Removing systemd service file...${NC}"
rm -f /etc/systemd/system/scroll-deadzone.service
systemctl daemon-reload
echo "  Removed: /etc/systemd/system/scroll-deadzone.service"

echo
echo -e "${YELLOW}Step 3: Removing udev rules...${NC}"
rm -f /etc/udev/rules.d/99-logitech-m325-block.rules
udevadm control --reload-rules
udevadm trigger
echo "  Removed: /etc/udev/rules.d/99-logitech-m325-block.rules"
echo "  udev rules reloaded."

echo
echo -e "${YELLOW}Step 4: Removing scripts...${NC}"
rm -f /usr/local/bin/scroll-deadzone
echo "  Removed: /usr/local/bin/scroll-deadzone"

echo
echo -e "${YELLOW}Step 5: Removing documentation...${NC}"
rm -rf /usr/local/share/doc/scroll-deadzone
echo "  Removed: /usr/local/share/doc/scroll-deadzone/"

echo
echo -e "${YELLOW}Step 6: Removing PID file (if exists)...${NC}"
rm -f /run/scroll-deadzone.pid
echo "  Removed: /run/scroll-deadzone.pid"

echo
echo -e "${YELLOW}Note: Configuration file preserved...${NC}"
if [ -f /etc/scroll-deadzone.conf ]; then
    echo "  Kept: /etc/scroll-deadzone.conf"
    echo "  (Delete manually if not needed: sudo rm /etc/scroll-deadzone.conf)"
fi

echo
echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}Uninstallation Complete!${NC}"
echo -e "${GREEN}======================================${NC}"
echo
echo "The scroll dead zone filter has been removed."
echo
echo -e "${YELLOW}IMPORTANT: You need to log out and log back in${NC}"
echo -e "${YELLOW}for the mouse to work normally again.${NC}"
echo
echo "The udev rules that blocked the real mouse have been removed."
echo "After re-login, X11/libinput will see the real Logitech M325 again."
echo
echo "Note: python3-evdev package was NOT removed."
echo "To remove it manually (if not needed):"
echo "  sudo apt remove python3-evdev"
echo




