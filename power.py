"""Battery readout and display backlight of the Cardputer Zero."""
import glob

BACKLIGHT = "/sys/class/backlight/backlight/brightness"
BATTERY_GLOB = "/sys/class/power_supply/bq27*"
DIM_SECONDS = 10


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def read_battery():
    """Returns (percent, charging), or None without a battery, e.g. on a PC."""
    for path in glob.glob(BATTERY_GLOB):
        percent = _read(f"{path}/capacity")
        if percent.isdigit():
            return int(percent), _read(f"{path}/status") in ("Charging", "Full")
    return None


class Backlight:
    """Dims the display when no key is pressed and turns it off shortly after.

    The system's battery saver enters its deep idle state once the backlight is off.
    """

    def __init__(self, now, enabled=True):
        self.enabled = enabled and _read(BACKLIGHT).isdigit()
        self.timeout = 0
        self.last_activity = now
        self.state = "on"
        self.saved = None

    def _write(self, value):
        try:
            with open(BACKLIGHT, "w") as f:
                f.write(str(value))
        except OSError as e:
            print(f"Cannot control the backlight: {e}")
            self.enabled = False

    def set_timeout(self, seconds):
        """Seconds until the display turns off, 0 = never."""
        self.timeout = int(seconds) if str(seconds).isdigit() else 60

    def activity(self, now):
        """Registers a key press. Returns True if it only woke up the display."""
        was_off = self.state == "off"
        self.last_activity = now
        self.restore()
        return was_off

    def restore(self):
        if self.state != "on":
            self.state = "on"
            if self.saved:
                self._write(self.saved)

    def _deadline(self):
        """Time of the next change, None if there is none."""
        if not self.enabled or not self.timeout or self.state == "off":
            return None
        off_at = self.last_activity + self.timeout
        return off_at if self.state == "dim" else off_at - DIM_SECONDS

    def seconds_left(self, now):
        deadline = self._deadline()
        return None if deadline is None else max(0.0, deadline - now)

    def update(self, now):
        deadline = self._deadline()
        if deadline is None or now < deadline:
            return
        if self.state == "on":
            level = _read(BACKLIGHT)
            self.saved = int(level) if level.isdigit() else 0
            self.state = "dim"
            if self.saved:
                self._write(max(1, self.saved // 3))
        else:
            self.state = "off"
            self._write(0)
