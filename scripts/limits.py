#!/usr/bin/env python3
"""What INDIGO refuses by itself: below the horizon, near the Sun, hour angle, time.
"""
import asyncio
import datetime
import math

from indigo import Indigo, Timeout
from mount import M, STARS, slew_to
from setup import setup


def sun():
    """RA in hours and declination of the Sun, good to 0.01 degrees (Astronomical Almanac)."""
    n = datetime.datetime.now(datetime.timezone.utc).timestamp() / 86400 + 2440587.5 - 2451545.0
    g = math.radians(357.528 + 0.9856003 * n)
    lon = math.radians(280.460 + 0.9856474 * n + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    e = math.radians(23.439 - 0.0000004 * n)
    return math.degrees(math.atan2(math.cos(e) * math.sin(lon), math.cos(lon))) / 15 % 24, math.degrees(math.asin(math.sin(e) * math.sin(lon)))


def said(i, since):
    return [f"{m[1]}: {m[3]}: {m[4]}" for m in i.messages[since:]]


async def attempt(i, what, ra, dec):
    since = len(i.messages)
    try:
        took, state = await slew_to(i, ra, dec)
    except Timeout as e:
        print(f"{what}: no answer ({e}); said {said(i, since)}")
        return
    print(f"{what}: asked RA {ra:.3f} DEC {dec:.2f}: {state} in {took:.1f} s, now DEC {i.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC'):.2f}, "
          f"altitude {i.get(M, 'MOUNT_HORIZONTAL_COORDINATES', 'ALT'):.1f}, tracking {i.get(M, 'MOUNT_TRACKING', 'ON')}; said {said(i, since)}")


def limits(i):
    return {k: (round(v["value"], 4), round(v["target"], 4)) for k, v in i.get(M, "AGENT_LIMITS")["items"].items()}


async def parks(i, seconds):
    """Waits for the mount to park by itself."""
    try:
        t = await i.until(lambda: i.get(M, "MOUNT_PARK", "PARKED") and i.state(M, "MOUNT_PARK") == "Ok", seconds, "a park")
        return t
    except Timeout:
        return None


async def main():
    async with Indigo("limits") as i:
        await setup(i)
        await i.until(lambda: i.get(M, "AGENT_PROCESS_FEATURES"), 5, "the mount features")
        try:
            print("defaults:", {k: v["value"] for k, v in i.get(M, "AGENT_PROCESS_FEATURES")["items"].items()}, limits(i))
            print("mount properties with LIMIT or HORIZON in the name:", sorted(n for d, n in i.props if "LIMIT" in n or "HORIZON" in n))
            lst = i.get(M, "MOUNT_LST_TIME", "TIME")
            await attempt(i, "never rises from 45 N", lst, -60.0)
            await attempt(i, "under the horizon, north", (lst + 12) % 24, 20.0)
            ra, dec = sun()
            await attempt(i, "the Sun itself", ra, dec)

            print("--- hour angle")
            await attempt(i, "a star one hour past the meridian", (lst - 1) % 24, 40.0)
            await i.quiet(1, 2)
            print("AGENT_LIMITS (value, target):", limits(i))
            since = len(i.messages)
            t0 = await i.change(M, "AGENT_LIMITS", {"HA_TRACKING": 0.9})
            await i.change(M, "AGENT_PROCESS_FEATURES", {"ENABLE_HA_LIMIT": True})
            t = await parks(i, 30)
            print("limit set at 0.9 h with the mount at 1.0 h:", f"parked by itself after {t - t0:.1f} s" if t else "nothing happened", said(i, since))
            await asyncio.sleep(2)
            lst = i.get(M, "MOUNT_LST_TIME", "TIME")
            await attempt(i, "goto beyond the limit, two hours past the meridian", (lst - 2) % 24, 40.0)
            since = len(i.messages)
            t = await parks(i, 30)
            print("  then:", "parked by itself again" if t else "stays there and tracks", said(i, since))
            await attempt(i, "goto before the limit, one hour before the meridian", (lst + 1) % 24, 40.0)
            await asyncio.sleep(5)
            print("  then parked:", i.get(M, "MOUNT_PARK", "PARKED"))
            await i.change(M, "AGENT_PROCESS_FEATURES", {"ENABLE_HA_LIMIT": False})
            await i.change(M, "AGENT_LIMITS", {"HA_TRACKING": 24.0})

            print("--- time")
            await attempt(i, "a star for the time limit", (lst + 1) % 24, 40.0)
            await i.quiet(1, 2)
            now = i.get(M, "AGENT_LIMITS", "LOCAL_TIME")
            since = len(i.messages)
            await i.change(M, "AGENT_LIMITS", {"LOCAL_TIME": (now + 15 / 3600) % 24})
            t0 = await i.change(M, "AGENT_PROCESS_FEATURES", {"ENABLE_TIME_LIMIT": True})
            t = await parks(i, 60)
            print(f"it is {now:.4f} h for INDIGO, limit 15 s later:", f"parked by itself after {t - t0:.1f} s" if t else "nothing happened", said(i, since))
        finally:
            await i.change(M, "AGENT_PROCESS_FEATURES", {"ENABLE_TIME_LIMIT": False, "ENABLE_HA_LIMIT": False})
            await i.change(M, "AGENT_LIMITS", {"LOCAL_TIME": 12.0, "HA_TRACKING": 24.0})
            await i.quiet()


if __name__ == "__main__":
    asyncio.run(main())
