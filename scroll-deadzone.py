#!/usr/bin/env python3
"""
Scroll Dead Zone Filter for Logitech M325 Mouse
================================================
Filters small accidental scroll events using a dead zone threshold.

This script:
1. Grabs exclusive access to the real Logitech M325 mouse
2. Creates a virtual mouse device that applications will use
3. Passes through all events EXCEPT scroll, which gets filtered
4. Only emits scroll events when accumulated movement exceeds threshold

The real device is blocked from libinput/X11 via udev rules, so this
virtual device becomes the ONLY mouse input source.

Author: Generated for Ubuntu 22.04 / X11
Device: Logitech M325 via USB Receiver
"""

import os
import sys
import time
import signal
import threading
import argparse
from pathlib import Path

try:
    import evdev
    from evdev import UInput, ecodes, InputDevice
except ImportError:
    print("ERROR: python3-evdev not installed.")
    print("Install with: sudo apt install python3-evdev")
    sys.exit(1)


# =============================================================================
# CONFIGURATION - Adjust these values as needed
# =============================================================================

# Dead zone threshold in hi-res scroll units
# Logitech M325 reports: 30 (small nudge) and 60 (normal click) hi-res units
# 
# Recommended values:
#   60  = Block tiny 30-unit nudges, pass normal 60-unit clicks
#   90  = Require 1.5 normal clicks worth of movement
#   120 = Require 2 normal clicks (very aggressive filtering)
#
DEFAULT_THRESHOLD = 90

# Accumulator timeout in seconds
# If no scroll within this time, discard accumulated movement
# Lower = more responsive but might pass through accidental multi-nudges
# Higher = better filtering but might feel laggy
DEFAULT_TIMEOUT = 0.3

# Device identification
DEVICE_BY_ID = "/dev/input/by-id/usb-Logitech_USB_Receiver-if01-event-mouse"
DEVICE_NAME_MATCH = "Logitech M325"

# Virtual device name (what applications will see)
VIRTUAL_DEVICE_NAME = "Scroll Deadzone Virtual Mouse"

# PID file for service management
PID_FILE = "/run/scroll-deadzone.pid"

# Config file location
CONFIG_FILE = "/etc/scroll-deadzone.conf"


# =============================================================================
# CONFIGURATION LOADER
# =============================================================================

def load_config():
    """Load configuration from file if it exists."""
    config = {
        'threshold': DEFAULT_THRESHOLD,
        'timeout': DEFAULT_TIMEOUT,
        'verbose': False,
    }
    
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if '=' in line:
                        key, value = line.split('=', 1)
                        key = key.strip().lower()
                        value = value.strip()
                        if key == 'threshold':
                            config['threshold'] = int(value)
                        elif key == 'timeout':
                            config['timeout'] = float(value)
                        elif key == 'verbose':
                            config['verbose'] = value.lower() in ('true', '1', 'yes')
        except Exception as e:
            print(f"Warning: Could not load config file: {e}")
    
    return config


# =============================================================================
# SCROLL FILTER CLASS
# =============================================================================

class ScrollDeadzoneFilter:
    def __init__(self, threshold, timeout, verbose=False):
        self.threshold = threshold
        self.timeout = timeout
        self.verbose = verbose
        
        self.device = None
        self.uinput = None
        self.running = False
        
        # Accumulator state (hi-res only - we ignore standard wheel events)
        self.accumulator_hi_res = 0
        self.lock = threading.Lock()
        
        # Timer for accumulator reset
        self.reset_timer = None
        
    def log(self, message):
        """Print message if verbose mode is enabled."""
        if self.verbose:
            print(message, flush=True)
        
    def find_device(self):
        """Find the Logitech M325 mouse device."""
        # First try by-id path (most stable)
        if os.path.exists(DEVICE_BY_ID):
            try:
                device = InputDevice(DEVICE_BY_ID)
                print(f"Found device via by-id: {device.name}")
                return device
            except Exception as e:
                print(f"Warning: Could not open {DEVICE_BY_ID}: {e}")
        
        # Fallback: search by name
        for path in evdev.list_devices():
            try:
                device = InputDevice(path)
                if DEVICE_NAME_MATCH in device.name:
                    print(f"Found device via name search: {device.name} at {path}")
                    return device
            except Exception:
                continue
        
        return None
    
    def create_virtual_device(self):
        """Create a virtual mouse device that mirrors the real one."""
        if not self.device:
            raise RuntimeError("No input device found")
        
        # Get capabilities from real device
        caps = self.device.capabilities(verbose=False)
        
        # Remove EV_SYN as UInput adds it automatically
        if ecodes.EV_SYN in caps:
            del caps[ecodes.EV_SYN]
        
        # Create virtual device
        self.uinput = UInput(
            events=caps,
            name=VIRTUAL_DEVICE_NAME,
            vendor=self.device.info.vendor,
            product=self.device.info.product,
        )
        print(f"Created virtual device: {VIRTUAL_DEVICE_NAME}")
        print(f"Virtual device path: {self.uinput.device.path}")
    
    def reset_accumulator(self):
        """Reset the scroll accumulator after timeout."""
        with self.lock:
            if self.accumulator_hi_res != 0:
                self.log(f"  [Timeout] Discarding: {self.accumulator_hi_res} hi-res units")
            self.accumulator_hi_res = 0
    
    def schedule_reset(self):
        """Schedule accumulator reset after timeout."""
        if self.reset_timer:
            self.reset_timer.cancel()
        self.reset_timer = threading.Timer(self.timeout, self.reset_accumulator)
        self.reset_timer.daemon = True
        self.reset_timer.start()
    
    def process_scroll_event(self, event):
        """
        Process a scroll wheel event with dead zone filtering.
        
        Returns: (should_emit, hi_res_value, wheel_value)
        - should_emit: True if we should emit scroll events
        - hi_res_value: The hi-res scroll value to emit (or 0)
        - wheel_value: The standard wheel value to emit (or 0)
        """
        is_wheel = event.code == ecodes.REL_WHEEL
        is_wheel_hi_res = event.code == ecodes.REL_WHEEL_HI_RES
        
        if not (is_wheel or is_wheel_hi_res):
            return False, 0, 0
        
        with self.lock:
            if is_wheel:
                # COMPLETELY IGNORE standard wheel events
                # We'll generate our own when hi-res threshold is met
                # This prevents the "double event" problem
                return False, 0, 0
            
            elif is_wheel_hi_res:
                # Accumulate hi-res scroll
                self.accumulator_hi_res += event.value
                abs_accumulated = abs(self.accumulator_hi_res)
                
                if abs_accumulated >= self.threshold:
                    # Threshold exceeded - emit scroll
                    hi_res_value = self.accumulator_hi_res
                    # Calculate equivalent standard wheel clicks
                    # Standard: 1 click = 120 hi-res units
                    wheel_value = hi_res_value // 120
                    if wheel_value == 0:
                        wheel_value = 1 if hi_res_value > 0 else -1
                    
                    self.log(f"  [PASS] {abs_accumulated} >= {self.threshold}, emit hi-res={hi_res_value} wheel={wheel_value}")
                    
                    self.accumulator_hi_res = 0
                    self.schedule_reset()
                    return True, hi_res_value, wheel_value
                else:
                    # Below threshold - accumulate and block
                    self.log(f"  [BLOCK] {event.value}, total={self.accumulator_hi_res} (need {self.threshold})")
                    self.schedule_reset()
                    return False, 0, 0
        
        return False, 0, 0
    
    def run(self):
        """Main event loop."""
        print("=" * 60)
        print("Scroll Dead Zone Filter")
        print("=" * 60)
        print(f"Threshold: {self.threshold} hi-res units")
        print(f"Timeout: {self.timeout}s")
        print(f"Verbose: {self.verbose}")
        print()
        
        # Find device
        self.device = self.find_device()
        if not self.device:
            print("ERROR: Could not find Logitech M325 mouse!")
            print("Make sure the mouse is connected.")
            print()
            print("Available devices:")
            for path in evdev.list_devices():
                try:
                    d = InputDevice(path)
                    print(f"  {path}: {d.name}")
                except:
                    pass
            sys.exit(1)
        
        # Create virtual device
        self.create_virtual_device()
        
        # Grab the real device (exclusive access)
        try:
            self.device.grab()
            print(f"Grabbed exclusive access to: {self.device.name}")
        except Exception as e:
            print(f"ERROR: Could not grab device: {e}")
            print("Make sure you're running as root and no other process has the device.")
            sys.exit(1)
        
        # Write PID file
        try:
            with open(PID_FILE, 'w') as f:
                f.write(str(os.getpid()))
        except Exception as e:
            print(f"Warning: Could not write PID file: {e}")
        
        print()
        print("Filter active. Scroll events will be filtered.")
        print("-" * 60)
        
        self.running = True
        
        try:
            for event in self.device.read_loop():
                if not self.running:
                    break
                
                # Check if this is a scroll event
                if event.type == ecodes.EV_REL and event.code in (ecodes.REL_WHEEL, ecodes.REL_WHEEL_HI_RES):
                    should_emit, hi_res_value, wheel_value = self.process_scroll_event(event)
                    if should_emit:
                        # Emit hi-res scroll
                        self.uinput.write(ecodes.EV_REL, ecodes.REL_WHEEL_HI_RES, hi_res_value)
                        # Emit standard wheel click
                        self.uinput.write(ecodes.EV_REL, ecodes.REL_WHEEL, wheel_value)
                        self.uinput.syn()
                else:
                    # Pass through all non-scroll events unchanged
                    self.uinput.write(event.type, event.code, event.value)
                    if event.type != ecodes.EV_SYN:
                        self.uinput.syn()
                        
        except KeyboardInterrupt:
            print("\nReceived interrupt signal.")
        except IOError as e:
            if e.errno == 19:  # No such device
                print("\nDevice disconnected.")
            else:
                print(f"\nIO Error: {e}")
        except Exception as e:
            print(f"\nError in event loop: {e}")
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Clean up resources."""
        print("\nCleaning up...")
        self.running = False
        
        if self.reset_timer:
            self.reset_timer.cancel()
        
        if self.device:
            try:
                self.device.ungrab()
                print("Released device grab.")
            except Exception:
                pass
        
        if self.uinput:
            try:
                self.uinput.close()
                print("Closed virtual device.")
            except Exception:
                pass
        
        # Remove PID file
        try:
            if os.path.exists(PID_FILE):
                os.remove(PID_FILE)
        except Exception:
            pass
        
        print("Cleanup complete.")
    
    def stop(self):
        """Signal the filter to stop."""
        self.running = False


# Global filter instance for signal handling
_filter_instance = None

def signal_handler(signum, frame):
    """Handle termination signals."""
    global _filter_instance
    print(f"\nReceived signal {signum}")
    if _filter_instance:
        _filter_instance.stop()
    sys.exit(0)


def main():
    global _filter_instance
    
    parser = argparse.ArgumentParser(
        description='Scroll Dead Zone Filter for Logitech M325 Mouse',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  sudo scroll-deadzone                    # Run with defaults
  sudo scroll-deadzone -t 120             # Higher threshold (more filtering)
  sudo scroll-deadzone -t 60 --timeout 0.5  # Lower threshold, longer timeout
  sudo scroll-deadzone -v                 # Verbose output for debugging

Configuration file (/etc/scroll-deadzone.conf):
  threshold=90
  timeout=0.3
  verbose=false
"""
    )
    parser.add_argument('-t', '--threshold', type=int, 
                        help=f'Dead zone threshold in hi-res units (default: {DEFAULT_THRESHOLD})')
    parser.add_argument('--timeout', type=float,
                        help=f'Accumulator timeout in seconds (default: {DEFAULT_TIMEOUT})')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Enable verbose output')
    
    args = parser.parse_args()
    
    # Load config file first, then override with command line args
    config = load_config()
    
    if args.threshold is not None:
        config['threshold'] = args.threshold
    if args.timeout is not None:
        config['timeout'] = args.timeout
    if args.verbose:
        config['verbose'] = True
    
    # Set up signal handlers
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    # Check for root
    if os.geteuid() != 0:
        print("ERROR: This script must be run as root.")
        print("Use: sudo scroll-deadzone")
        sys.exit(1)
    
    # Create and run filter
    _filter_instance = ScrollDeadzoneFilter(
        threshold=config['threshold'],
        timeout=config['timeout'],
        verbose=config['verbose']
    )
    _filter_instance.run()


if __name__ == "__main__":
    main()

