#!/usr/bin/env python3
"""Goes to a star, tracks it, stops slews half way and parks. Prints what it measured.

usage: mount.py [--wire FILE] [--stops N]
"""
import argparse
import asyncio
import math
import statistics
import time

from indigo import Indigo
from setup import SITE, setup

M = "Mount Agent"
STARS = {  # J2000, hours and degrees
    "Capella": (5.27815, 45.99799),
    "Vega": (18.61565, 38.78369),
    "Arcturus": (14.26102, 19.18241),
    "Deneb": (20.69053, 45.28034),
    "Regulus": (10.13953, 11.96721),
}


def altitude(ra, dec, lst, lat):
    ha = math.radians((lst - ra) * 15)
    dec, lat = math.radians(dec), math.radians(lat)
    return math.degrees(math.asin(math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(ha)))


class Track:
    """Every position that arrives, with its time."""

    def __init__(self, i):
        self.points = []
        self.i = i
        i.listeners.append(self.see)

    def see(self, now, kind, body):
        if body.get("device") == M and body.get("name") == "MOUNT_EQUATORIAL_COORDINATES":
            items = self.i.get(M, "MOUNT_EQUATORIAL_COORDINATES")["items"]
            self.points.append((now, items["RA"]["value"], items["DEC"]["value"], body.get("state")))


async def goto(i, ra, dec):
    """As INDIGO's own page does: first the target, then the order."""
    await i.change(M, "AGENT_MOUNT_EQUATORIAL_COORDINATES", {"RA": ra, "DEC": dec})
    return await i.change(M, "AGENT_START_PROCESS", {"SLEW": True})


async def far(i):
    """A goto that lasts, to a place that the keeper allows at every hour: between 85 degrees and the equator, three hours from the south, on the
    side where the Sun is not."""
    morning = (time.time() / 3600 + SITE["LONGITUDE"] / 15) % 24 < 12
    ra = i.get(M, "MOUNT_LST_TIME", "TIME") + (-3 if morning else 3)
    return await goto(i, ra % 24, 0.0 if i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC") > 42 else 85.0)


async def slew_to(i, ra, dec):
    start = await goto(i, ra, dec)
    await i.until(lambda: i.state(M, "AGENT_START_PROCESS") == "Busy", 5, "the slew to start")
    end = await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 120, "the slew to end")
    return end - start, i.state(M, "AGENT_START_PROCESS")


async def stop_test(i, track, ra, dec, name, items):
    """Starts a slew, sends one stop half way, says when the mount stood still."""
    await goto(i, ra, dec)
    await i.until(lambda: i.state(M, "MOUNT_EQUATORIAL_COORDINATES") == "Busy", 5, "the slew to start")
    await asyncio.sleep(2.0 + 0.037 * len(track.points) % 0.2)  # not always at the same point of the simulator's step
    before = track.points[-1]
    sent = await i.change(M, name, items)
    seen = await i.until(lambda: i.state(M, "MOUNT_EQUATORIAL_COORDINATES") != "Busy", 15, "the stop")
    await asyncio.sleep(3)
    after = [p for p in track.points if p[0] >= sent]
    still = after[-1]
    moved = [p for p in after if abs(p[1] - still[1]) > 1e-6 or abs(p[2] - still[2]) > 1e-6]
    last_move = moved[-1][0] if moved else sent
    return {
        "answer": seen - sent,
        "still": max(0.0, last_move - sent),
        "extra": abs(still[2] - before[2]),
        "short": abs(still[1] - ra) + abs(still[2] - dec) > 0.01,
        "state": i.state(M, "MOUNT_EQUATORIAL_COORDINATES"),
        "process": i.state(M, "AGENT_START_PROCESS"),
        "tracking": i.get(M, "MOUNT_TRACKING", "ON"),
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wire")
    ap.add_argument("--stops", type=int, default=5)
    args = ap.parse_args()
    log = []
    async with Indigo("mount", log=log) as i:
        await setup(i)
        track = Track(i)

        lst, lat = i.get(M, "MOUNT_LST_TIME", "TIME"), i.get(M, "MOUNT_GEOGRAPHIC_COORDINATES", "LATITUDE")
        up = {n: altitude(*p, lst, lat) for n, p in STARS.items()}
        name = max(up, key=up.get)
        ra, dec = STARS[name]
        print(f"site {lat} N, sidereal time {lst:.3f} h, star {name}, altitude by our own sum {up[name]:.2f}")

        first = len(track.points)
        took, state = await slew_to(i, ra, dec)
        at = i.get(M, "MOUNT_EQUATORIAL_COORDINATES")["items"]
        n = len(track.points) - first
        print(f"goto {name}: {took:.1f} s, {state}, {n} positions seen, off by RA {at['RA']['value'] - ra:+.6f} h DEC {at['DEC']['value'] - dec:+.6f}")
        print(f"altitude by INDIGO {i.get(M, 'MOUNT_HORIZONTAL_COORDINATES', 'ALT'):.2f}, tracking {i.get(M, 'MOUNT_TRACKING', 'ON')}")

        a = (at["RA"]["value"], i.get(M, "MOUNT_HORIZONTAL_COORDINATES", "ALT"), i.get(M, "MOUNT_LST_TIME", "TIME"))
        await asyncio.sleep(20)
        at = i.get(M, "MOUNT_EQUATORIAL_COORDINATES")["items"]
        b = (at["RA"]["value"], i.get(M, "MOUNT_HORIZONTAL_COORDINATES", "ALT"), i.get(M, "MOUNT_LST_TIME", "TIME"))
        print(f"tracking for 20 s: RA moved {b[0] - a[0]:+.6f} h, altitude {b[1] - a[1]:+.4f} deg, sidereal time {(b[2] - a[2]) * 3600:.1f} s")

        for prop, items in (("AGENT_ABORT_PROCESS", {"ABORT": True}), ("MOUNT_ABORT_MOTION", {"ABORT_MOTION": True})):
            results = []
            for k in range(args.stops):
                away = (ra, -10.0) if k % 2 == 0 else (ra, 80.0)
                results.append(await stop_test(i, track, *away, prop, items))
            r = results[-1]
            print(f"STOP by {prop}, {args.stops} times: answer after "
                  f"{', '.join('%.0f' % (x['answer'] * 1000) for x in results)} ms, "
                  f"last movement seen after {', '.join('%.0f' % (x['still'] * 1000) for x in results)} ms, "
                  f"extra declination at most {max(x['extra'] for x in results):.2f} deg, "
                  f"all short of the target: {all(x['short'] for x in results)}; "
                  f"then coordinates {r['state']}, process {r['process']}, tracking {r['tracking']}")
            print(f"  median answer {statistics.median(x['answer'] for x in results) * 1000:.0f} ms")

        start = await i.change(M, "AGENT_START_PROCESS", {"PARK": True})
        await i.until(lambda: i.get(M, "MOUNT_PARK", "PARKED") and i.state(M, "MOUNT_PARK") == "Ok", 120, "the park")
        print(f"park: {time.monotonic() - start:.1f} s, tracking {i.get(M, 'MOUNT_TRACKING', 'ON')}, "
              f"lights {({k: v['value'] for k, v in i.get(M, 'AGENT_MOUNT_STATE')['items'].items()})}")
        for _, device, prop, state, text in i.messages:
            print(f"message: {device} {prop or ''}: {state}: {text}")
    if args.wire:
        with open(args.wire, "w") as f:
            for t, d, text in log:
                f.write(f"{t - log[0][0]:9.3f} {d} {text}\n")


if __name__ == "__main__":
    asyncio.run(main())
