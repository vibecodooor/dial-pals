"""The day around him: sun, season, holidays, and whether anyone is at the computer."""

import ctypes
import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from words import tell

QUIET, ADVENT, CHRISTMAS, NEW_YEAR = 1, 2, 4, 8
AWAY = 900


def sun(day, place):
    """Sunrise and sunset in local minutes, good to a few minutes."""
    latitude, longitude = max(-65, min(65, place[0])), place[1]
    turn = 2 * math.pi * (day.timetuple().tm_yday - 81) / 365
    tilt = math.radians(23.44) * math.sin(turn)
    drift = 9.87 * math.sin(2 * turn) - 7.53 * math.cos(turn) - 1.5 * math.sin(turn)
    low = math.sin(math.radians(-0.83)) - math.sin(math.radians(latitude)) * math.sin(tilt)
    half = math.degrees(math.acos(low / (math.cos(math.radians(latitude)) * math.cos(tilt)))) * 4
    zone = datetime.combine(day, time(12)).astimezone().utcoffset()
    noon = 720 - 4 * longitude - drift + zone.total_seconds() / 60
    rise = max(1, min(1437, round(noon - half)))
    return rise, max(rise + 1, min(1438, round(noon + half)))


def flags(now, quiet):
    month, day = now.month, now.day
    return (
        QUIET * quiet
        | ADVENT * (month == 12 and day <= 26)
        | CHRISTMAS * (month == 12 and 24 <= day <= 26)
        | NEW_YEAR * ((month, day) in ((12, 31), (1, 1)))
    )


def describe(now, here, helpers, place, quiet):
    rise, down = sun(now.date(), place)
    season = (now.month + (0 if place[0] >= 0 else 6)) % 12 // 3  # Winter, spring, summer, autumn.
    minute = now.hour * 60 + now.minute
    return f"DAY {minute} {rise} {down} {season} {flags(now, quiet)} {int(here)} {min(helpers, 3)}"


@dataclass(frozen=True)
class Moment:
    text: str
    act: str


def holiday(now):
    return {
        (12, 24): "christmas",
        (12, 25): "christmas",
        (12, 26): "christmas",
        (12, 31): "eve",
        (1, 1): "new year",
    }.get((now.month, now.day))


class Presence:
    """Notices when you arrive, come back, or stay up too long."""

    def __init__(self):
        self.here = True
        self.left = None
        self.morning = self.late = None

    def update(self, idle, now):
        was, self.here = self.here, idle < AWAY
        if was and not self.here:
            self.left = now - timedelta(seconds=idle)
        if not self.here:
            return None
        today = now.date()
        back = not was
        if self.morning != today and now.hour >= 5:
            self.morning = today
            greeting = "morning" if now.hour < 11 else "day" if now.hour < 18 else "evening"
            return Moment(tell(holiday(now) or greeting), "arrive")
        if back:
            lunch = 11 <= now.hour < 14
            return Moment(tell("lunch" if lunch else "back"), "arrive")
        if 30 <= now.hour * 60 + now.minute < 300 and self.late != today and idle < 60:
            self.late = today
            return Moment(tell("late"), "yawn")
        return None


def recap(sessions, left):
    """What happened while nobody was there, short enough for the dial."""
    done = sum(left.timestamp() <= s.ended for s in sessions if s.ended)
    asks = sum(s.mood == "ask" for s in sessions)
    parts = [tell("finished", n=done)] if done else []
    if asks:
        parts.append(tell("question") if asks == 1 else tell("questions", n=asks))
    return ", ".join(parts)


try:
    _graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    _since = _graphics.CGEventSourceSecondsSinceLastEventType
    _since.argtypes, _since.restype = (ctypes.c_int32, ctypes.c_uint32), ctypes.c_double
except (OSError, AttributeError):
    _since = None


def idle_seconds():
    """Seconds since the last key, click or pointer move. No content is read. Only macOS tells."""
    return _since(0, 0xFFFFFFFF) if _since else 0.0

