#!/bin/bash
#
# Scroll Dead Zone Filter - Install Script (Option D: Kernel-Level Blocking)
# ===========================================================================
# This installer:
# 1. Installs udev rules to block the real device from libinput/X11
# 2. Installs the scroll filter service that creates a virtual device
# 3. The virtual device becomes the ONLY mouse input source
#
# Run with: sudo bash install.sh
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo -e "${CYAN}======================================${NC}"
echo -e "${CYAN}Scroll Dead Zone Filter - Installer${NC}"
echo -e "${CYAN}(Option D: Kernel-Level Blocking)${NC}"
echo -e "${CYAN}======================================${NC}"
echo

# Check for root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}ERROR: This script must be run as root.${NC}"
    echo "Use: sudo bash install.sh"
    exit 1
fi

# Check for required dependencies
echo -e "${YELLOW}Step 1: Checking dependencies...${NC}"
if ! dpkg -l | grep -q python3-evdev; then
    echo "  Installing python3-evdev..."
    apt-get update -qq
    apt-get install -y python3-evdev
else
    echo "  python3-evdev is already installed."
fi

# Verify the mouse exists
echo
echo -e "${YELLOW}Step 2: Verifying Logitech M325 mouse...${NC}"
MOUSE_PATH="/dev/input/by-id/usb-Logitech_USB_Receiver-if01-event-mouse"
if [ -e "$MOUSE_PATH" ]; then
    echo -e "  ${GREEN}Found:${NC} $MOUSE_PATH"
else
    echo -e "  ${RED}WARNING: Mouse not found at expected path!${NC}"
    echo "  The script will search by name as fallback."
    echo "  Make sure your Logitech M325 is connected."
fi

# Install udev rules
echo
echo -e "${YELLOW}Step 3: Installing udev rules...${NC}"
cp "$SCRIPT_DIR/99-logitech-m325-block.rules" /etc/udev/rules.d/
echo "  Installed: /etc/udev/rules.d/99-logitech-m325-block.rules"
echo "  This tells libinput/X11 to IGNORE the real mouse device."

# Install the main script
echo
echo -e "${YELLOW}Step 4: Installing scroll-deadzone script...${NC}"
cp "$SCRIPT_DIR/scroll-deadzone.py" /usr/local/bin/scroll-deadzone
chmod +x /usr/local/bin/scroll-deadzone
echo "  Installed: /usr/local/bin/scroll-deadzone"

# Install default config
echo
echo -e "${YELLOW}Step 5: Installing default configuration...${NC}"
if [ ! -f /etc/scroll-deadzone.conf ]; then
    cat > /etc/scroll-deadzone.conf << 'EOF'
# Scroll Dead Zone Filter Configuration
# ======================================
# 
# threshold: Dead zone in hi-res scroll units
#   - Logitech M325 sends 30 (tiny nudge) or 60 (normal click)
#   - Set to 60 to block nudges, pass clicks
#   - Set to 90 for moderate filtering (recommended)
#   - Set to 120 for aggressive filtering
#
# timeout: Seconds before discarding accumulated scroll
#   - Lower = more responsive, might pass accidental multi-nudges
#   - Higher = better filtering, might feel laggy
#
# verbose: Enable debug logging (true/false)

threshold=90
timeout=0.3
verbose=false
EOF
    echo "  Installed: /etc/scroll-deadzone.conf"
else
    echo "  Config already exists, not overwriting."
fi

# Install systemd service
echo
echo -e "${YELLOW}Step 6: Installing systemd service...${NC}"
cp "$SCRIPT_DIR/scroll-deadzone.service" /etc/systemd/system/
systemctl daemon-reload
echo "  Installed: /etc/systemd/system/scroll-deadzone.service"

# Install documentation
echo
echo -e "${YELLOW}Step 7: Installing documentation...${NC}"
mkdir -p /usr/local/share/doc/scroll-deadzone
cp "$SCRIPT_DIR/README.md" /usr/local/share/doc/scroll-deadzone/
echo "  Installed: /usr/local/share/doc/scroll-deadzone/README.md"

# Reload udev rules
echo
echo -e "${YELLOW}Step 8: Reloading udev rules...${NC}"
udevadm control --reload-rules
udevadm trigger
echo "  udev rules reloaded."

# Enable and start service
echo
echo -e "${YELLOW}Step 9: Enabling and starting service...${NC}"
systemctl enable scroll-deadzone
systemctl start scroll-deadzone
echo "  Service enabled and started."

# Verify service is running
echo
echo -e "${YELLOW}Step 10: Verifying installation...${NC}"
sleep 2
if systemctl is-active --quiet scroll-deadzone; then
    echo -e "  ${GREEN}Service is running!${NC}"
else
    echo -e "  ${RED}WARNING: Service failed to start.${NC}"
    echo "  Check logs with: journalctl -u scroll-deadzone -n 50"
fi

echo
echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}Installation Complete!${NC}"
echo -e "${GREEN}======================================${NC}"
echo
echo -e "${CYAN}IMPORTANT: You need to log out and log back in${NC}"
echo -e "${CYAN}for the udev rules to take full effect.${NC}"
echo
echo "After re-login, only the virtual device will be active."
echo "The real Logitech M325 will be ignored by X11/libinput."
echo
echo "Configuration: /etc/scroll-deadzone.conf"
echo "  - threshold=90  (adjust 60-150 as needed)"
echo "  - timeout=0.3"
echo "  - verbose=false (set to true for debugging)"
echo
echo "Commands:"
echo "  sudo systemctl status scroll-deadzone   - Check status"
echo "  sudo systemctl restart scroll-deadzone  - Restart after config change"
echo "  sudo journalctl -u scroll-deadzone -f   - Watch logs"
echo
echo "To uninstall:"
echo "  sudo bash $SCRIPT_DIR/uninstall.sh"
echo




