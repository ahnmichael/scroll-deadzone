# Scroll Dead Zone Filter for Logitech M325

A Linux utility that filters accidental scroll wheel movements on the Logitech M325 mouse. Uses kernel-level device blocking to ensure reliable filtering.

## The Problem

The Logitech M325's scroll wheel is very sensitive. Tiny accidental touches or vibrations can trigger unwanted scroll events, causing:
- Pages jumping unexpectedly while reading
- Accidentally scrolling past content
- Frustrating user experience

## The Solution

This filter:
1. **Blocks the real mouse from X11/libinput** using udev rules
2. **Creates a virtual mouse device** that applications use instead
3. **Filters scroll events** through a dead zone threshold
4. **Only emits scroll** when accumulated movement exceeds the threshold

Small accidental scrolls are accumulated and discarded after a timeout. Intentional scrolls pass through normally.

## Requirements

- Ubuntu 22.04 (or similar Linux with systemd)
- X11 or Wayland
- Logitech M325 mouse (via Unifying Receiver)
- Python 3 with `python3-evdev` package

## Installation

```bash
cd scroll-deadzone
sudo bash install.sh
```

**Important:** Log out and log back in after installation for the udev rules to take full effect.

## Uninstallation

```bash
sudo bash uninstall.sh
```

Then log out and log back in.

## Configuration

Edit `/etc/scroll-deadzone.conf`:

```ini
# Dead zone threshold in hi-res scroll units
# Logitech M325 sends: 30 (tiny nudge), 60 (normal click)
#
# Recommended values:
#   60  = Block nudges, pass normal clicks
#   90  = Moderate filtering (default)
#   120 = Aggressive filtering
threshold=90

# Timeout in seconds before discarding accumulated scroll
# Lower = more responsive
# Higher = better filtering
timeout=0.3

# Enable debug logging
verbose=false
```

After changing configuration:
```bash
sudo systemctl restart scroll-deadzone
```

## How It Works

### Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────┐
│ Logitech M325   │────▶│ scroll-deadzone  │────▶│ Virtual     │────▶ Applications
│ (blocked from   │     │ filter           │     │ Mouse       │
│  X11/libinput)  │     │                  │     │             │
└─────────────────┘     └──────────────────┘     └─────────────┘
        │                        │
        │                        ▼
        │               ┌──────────────────┐
        │               │ Accumulator      │
        │               │ - Tracks scroll  │
        │               │ - Applies dead   │
        │               │   zone threshold │
        │               │ - Timeout resets │
        │               └──────────────────┘
        │
        ▼
  udev rules set:
  LIBINPUT_IGNORE_DEVICE=1
```

### Filtering Logic

1. **Accumulate**: Small scroll events (30 hi-res units) are accumulated
2. **Threshold**: When accumulated value reaches threshold (default: 90), emit scroll
3. **Timeout**: If no scroll within timeout (default: 0.3s), discard accumulated value
4. **Direction**: Opposite direction scrolls cancel each other out

Example with threshold=90:
- Tiny nudge (+30) → accumulated: 30 → blocked
- Another nudge (+30) → accumulated: 60 → blocked
- Timeout expires → accumulated: 0 → discarded
- Intentional scroll (+60, +30) → accumulated: 90 → EMIT!

## Commands

```bash
# Check service status
sudo systemctl status scroll-deadzone

# View logs
sudo journalctl -u scroll-deadzone -f

# Restart after config change
sudo systemctl restart scroll-deadzone

# Stop filtering temporarily
sudo systemctl stop scroll-deadzone

# Start filtering
sudo systemctl start scroll-deadzone
```

## Troubleshooting

### Mouse not working after install

1. Make sure the service is running:
   ```bash
   sudo systemctl status scroll-deadzone
   ```

2. Check for errors:
   ```bash
   sudo journalctl -u scroll-deadzone -n 50
   ```

3. If the service can't find the mouse, check if it's connected:
   ```bash
   ls -la /dev/input/by-id/ | grep -i logitech
   ```

4. Emergency recovery (if mouse completely stops):
   - Switch to a TTY: `Ctrl+Alt+F3`
   - Login with keyboard
   - Stop the service: `sudo systemctl stop scroll-deadzone`
   - Remove udev rules: `sudo rm /etc/udev/rules.d/99-logitech-m325-block.rules`
   - Reload udev: `sudo udevadm control --reload-rules && sudo udevadm trigger`
   - Return to desktop: `Ctrl+Alt+F1` (or F2, F7 depending on your system)

### Filter not working (still getting tiny scrolls)

1. Check that only the virtual device is active in X11:
   ```bash
   xinput list | grep -i "logitech\|scroll"
   ```
   
   You should see:
   - `Scroll Deadzone Virtual Mouse` as active pointer
   - `Logitech M325` should NOT appear (or be "floating slave")

2. If the real device is still active, log out and log back in

3. Enable verbose logging to see what's happening:
   ```bash
   sudo sed -i 's/verbose=false/verbose=true/' /etc/scroll-deadzone.conf
   sudo systemctl restart scroll-deadzone
   sudo journalctl -u scroll-deadzone -f
   ```

### Adjusting sensitivity

If filtering is too aggressive (hard to scroll):
- Lower the threshold: `threshold=60`

If filtering isn't enough (still getting accidental scrolls):
- Raise the threshold: `threshold=120` or `threshold=150`

## Files

| Path | Description |
|------|-------------|
| `/usr/local/bin/scroll-deadzone` | Main filter script |
| `/etc/scroll-deadzone.conf` | Configuration file |
| `/etc/systemd/system/scroll-deadzone.service` | Systemd service |
| `/etc/udev/rules.d/99-logitech-m325-block.rules` | udev rules to block real device |
| `/run/scroll-deadzone.pid` | PID file (runtime) |

## License

MIT License - feel free to modify and distribute.

## Credits

Created to solve the Logitech M325 scroll sensitivity issue on Linux.




