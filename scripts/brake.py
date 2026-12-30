#!/usr/bin/env python3
"""The brake inside INDIGO, alone: the keeper is stopped, so the gate connects us straight to INDIGO. Every case says what it measured.

usage: brake.py [CASE ...]
"""
import asyncio
import sys
import time

import aiohttp

from indigo import URL, Indigo
from mount import M, STARS, Track, altitude, goto
from setup import setup

HTTP = URL.replace("ws", "http", 1)
B = "Brake"
RUN = f"-{time.time():.0f}"  # in the name of each STOP: one that the brake has heard before is the twin of an old one
count = lambda i: i.get(B, "STOPS", "COUNT")
why = lambda i: i.get(B, "STOP", "WHY")
busy = lambda i: i.state(M, "AGENT_START_PROCESS") == "Busy"
follows = lambda i: i.get(M, "MOUNT_TRACKING", "ON")


async def post(name):
    async with aiohttp.ClientSession() as http, http.post(HTTP + "stop", headers={"X-Stop": name}) as r:
        return r.status, int(await r.text())


def still(track, since):
    """Seconds from `since` to the last change of place, faster than the sky."""
    moved = [b[0] for a, b in zip(track.points, track.points[1:]) if b[0] > since and (abs(a[1] - b[1]) > 1e-3 or abs(a[2] - b[2]) > 1e-3)]
    return max(0, moved[-1] - since) if moved else 0


async def high(i):
    """The star that is highest, and one far from it that is up too."""
    lst, lat = i.get(M, "MOUNT_LST_TIME", "TIME"), 45
    return sorted(STARS.values(), key=lambda s: -altitude(*s, lst, lat))[:2]


async def watch(i, seconds, follow=None, stops=None):
    items = {"MOVES": seconds, "STOPS": count(i) if stops is None else stops}
    if follow is not None:
        items["FOLLOWS"] = follow
    await i.change(B, "WATCH", items)


async def arrive(i, star):
    await i.change(B, "KNOWS", {"STOPS": count(i)})
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await watch(i, 5, 0)
    await goto(i, *star)
    await i.until(lambda: busy(i), 3, "the goto")
    while busy(i):
        await watch(i, 5)
        await asyncio.sleep(0.3)
    assert i.state(M, "AGENT_START_PROCESS") == "Ok", i.state(M, "AGENT_START_PROCESS")


async def unwatched(i, track, star, other):
    """A goto that nobody looks at."""
    await watch(i, 0, 0)
    n = count(i)
    began = await goto(i, *other)
    await i.until(lambda: count(i) == n + 1, 3, "the brake")
    await asyncio.sleep(2)
    print(f"  stopped {still(track, began):.2f} s after the order: {why(i)}, follows {follows(i)}")
    assert why(i) == "unwatched" and not busy(i) and not follows(i)


async def forsaken(i, track, star, other):
    """Whoever looked is gone in the middle of a goto: 3 s are left."""
    await i.change(B, "KNOWS", {"STOPS": count(i)})
    await watch(i, 3)
    await goto(i, *other)
    await i.until(lambda: busy(i), 3, "the goto")
    await asyncio.sleep(0.5)
    await watch(i, 3)
    last = time.monotonic()
    await i.until(lambda: not busy(i), 6, "the brake")
    await asyncio.sleep(2)
    print(f"  stood still {still(track, last):.2f} s after the last word: {why(i)}")
    assert why(i) == "unwatched" and 2.5 < still(track, last) < 3.6 and not follows(i)


async def park(i, track, star, other):
    """A park that nobody looks at, also past the agent's own process."""
    for name, items in (("AGENT_START_PROCESS", {"PARK": True}), ("MOUNT_PARK", {"PARKED": True})):
        await arrive(i, star)
        await watch(i, 0, 0)
        n = count(i)
        began = await i.change(M, name, items)
        await i.until(lambda: count(i) > n, 3, "the brake")
        await asyncio.sleep(2)
        print(f"  {name}: stopped {still(track, began):.2f} s after the order, parked {i.get(M, 'MOUNT_PARK', 'PARKED')}")
        assert not i.get(M, "MOUNT_PARK", "PARKED")


async def sinks(i, track, star, other):
    """What follows a star is stopped when it is time, also with nobody there."""
    await arrive(i, star)
    n = count(i)
    began = time.monotonic()
    await watch(i, 0, 4)
    await i.until(lambda: count(i) > n and why(i) == "sinks", 6, "the brake")
    took = time.monotonic() - began
    await i.until(lambda: not follows(i), 2, "the tracking to end")
    print(f"  stopped after {took:.2f} of 4 s")
    assert 3.9 < took < 4.3
    await watch(i, 0, 1)
    await asyncio.sleep(1.5)
    assert count(i) == n + 1, "a mount that stands still is not stopped"


async def hand(i, track, star, other):
    """By hand: held, let go, and an order that nobody holds."""
    await arrive(i, star)
    await i.change(M, "MOUNT_SLEW_RATE", {"MAX": True})
    turns = lambda: i.get(M, "MOUNT_MOTION_DEC", "SOUTH")
    await i.change(B, "BRAKE", {"SECONDS": 0.8, "STOPS": count(i)})
    began = await i.change(M, "MOUNT_MOTION_DEC", {"SOUTH": True})
    await i.until(turns, 1, "the movement")
    await i.until(lambda: not turns(), 2, "the brake")
    print(f"  held for 0.8 s: released after {time.monotonic() - began:.2f} s, follows {follows(i)}")
    assert follows(i)
    began = await i.change(M, "MOUNT_MOTION_DEC", {"SOUTH": True})
    await asyncio.sleep(1.5)
    print(f"  held by nobody: moved for {still(track, began):.2f} s")
    assert not turns() and still(track, began) < 0.6


async def twins(i, track, star, other):
    """The same STOP on two ways, and what comes between them."""
    await arrive(i, star)
    # The second one comes after the next order: it does nothing.
    status, n = await post("a1" + RUN)
    assert status == 200
    await i.until(lambda: count(i) == n and i.get(B, "STOP", "ID") == "a1" + RUN, 2, "the news of the STOP")
    await i.change(B, "KNOWS", {"STOPS": n})
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await watch(i, 5)
    await goto(i, *other)
    await i.until(lambda: busy(i), 3, "the goto")
    assert await post("a1" + RUN) == (200, n)
    await i.change(B, "STOP", {"ID": "a1" + RUN})
    await asyncio.sleep(0.5)
    assert busy(i), "a late STOP has ended the order that came after it"
    print("  a late twin, twice: the next goto goes on")
    # Another name stops it, of course.
    sent = time.monotonic()
    assert await post("a2" + RUN) == (200, n + 1)
    print(f"  the next STOP: answer after {(time.monotonic() - sent) * 1000:.0f} ms, ", end="")
    await asyncio.sleep(1.5)
    print(f"still after {still(track, sent):.2f} s")
    assert not busy(i) and not follows(i)
    # The goto was given before the STOP, and arrives after it: its giver knows of one less. No lease, so it ends at once.
    began = time.monotonic()
    await i.change(B, "KNOWS", {"STOPS": n})
    await watch(i, 5, stops=n)
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await goto(i, *star)
    await i.change(B, "STOP", {"ID": "a2" + RUN})  # the twin, in its place behind it
    await asyncio.sleep(2)
    print(f"  an order from before the STOP, and then the twin: moved for {still(track, began):.2f} s, follows {follows(i)}")
    assert not busy(i) and not follows(i) and still(track, began) < 1
    # The same by hand.
    await post("a3" + RUN)
    began = time.monotonic()
    await i.change(B, "BRAKE", {"SECONDS": 0.8, "STOPS": n})
    await i.change(M, "MOUNT_MOTION_DEC", {"SOUTH": True})
    await i.change(B, "STOP", {"ID": "a3" + RUN})
    await asyncio.sleep(1.5)
    print(f"  the same by hand: moved for {still(track, began):.2f} s")
    assert not i.get(M, "MOUNT_MOTION_DEC", "SOUTH") and still(track, began) < 1


async def races(i, track, star, other):
    """STOP some milliseconds after an order: INDIGO's agent says that it works before it has told the mount (its own abort comes too early then)."""
    lost, late = [], 0
    stands = lambda: not follows(i) and i.state(M, "MOUNT_EQUATORIAL_COORDINATES") != "Busy"
    for name, orders in (("goto", [("AGENT_MOUNT_EQUATORIAL_COORDINATES", dict(zip(("RA", "DEC"), other))), ("AGENT_START_PROCESS", {"SLEW": True})]), ("park", [("AGENT_START_PROCESS", {"PARK": True})])):
        for n in range(20):
            if n % 10 == 0 or i.get(M, "MOUNT_PARK", "PARKED"):
                await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
                await asyncio.sleep(0.5)
                await arrive(i, star)
            await i.change(B, "KNOWS", {"STOPS": count(i)})
            await watch(i, 5)
            await i.change(M, "MOUNT_TRACKING", {"ON": True})
            for order in orders:
                await i.change(M, *order)
            await asyncio.sleep(n * 0.0003)
            sent = await i.change(B, "STOP", {"ID": f"{name}{n}{RUN}"})
            # A mount that has not heard the abort is stopped at its next look: one each second at rest, five while it goes.
            end = sent
            while time.monotonic() < sent + 2:
                await asyncio.sleep(0.02)
                if not stands():
                    end = time.monotonic()
            late = max(late, end - sent)
            # The simulated mount says once in 100 times that it is parked, when it has only been stopped at once.
            if end - sent > 1.5 or still(track, sent) > 1.5:
                lost.append(f"{name} after {n * 0.3:.1f} ms: moved {still(track, sent):.2f} s, follows {follows(i)}, parked {i.get(M, 'MOUNT_PARK', 'PARKED')} {i.state(M, 'MOUNT_PARK')}, at dec {i.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC'):.1f}")
                await i.change(B, "STOP", {"ID": f"{name}{n}{RUN} again"})
                await asyncio.sleep(1)
    print(f"  40 times, 0 to 6 ms after the order; it went on: {lost or 'never'}; at the latest it stood still after {late:.2f} s")
    assert not lost


CASES = [unwatched, forsaken, park, sinks, hand, twins, races]


async def main():
    async with Indigo("brake") as i:
        await i.quiet()
        assert not i.state("Keeper", "LIMITS"), "the keeper is there: stop it first"
        await setup(i)
        await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
        track = Track(i)
        star, other = await high(i)
        await arrive(i, star)
        for case in [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]:
            print(f"{case.__name__}: {case.__doc__}")
            await case(i, track, star, other)
        await post("end" + RUN)
    print("all right")


if __name__ == "__main__":
    asyncio.run(main())
