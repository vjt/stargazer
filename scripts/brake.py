#!/usr/bin/env python3
"""The brake inside INDIGO, alone: the keeper is stopped, and we go past the gate (compose.straight.yaml). Every case says what it measured.

usage: INDIGO_URL=ws://127.0.0.1:17625/ brake.py [CASE ...]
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
what = lambda i: i.get(B, "STOP", "WHAT").strip()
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


async def watch(i, seconds, stops=None):
    await i.change(B, "WATCH", {"SECONDS": seconds, "STOPS": count(i) if stops is None else stops})


async def arrive(i, star):
    """To a star, and after it: who watches says so again and again, and goes on with that until the case says something else."""
    await i.change(B, "KNOWS", {"STOPS": count(i)})
    await watch(i, 5)
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await goto(i, *star)
    await i.until(lambda: busy(i), 3, "the goto")
    while busy(i):
        await watch(i, 5)
        await asyncio.sleep(0.3)
    assert i.state(M, "AGENT_START_PROCESS") == "Ok", i.state(M, "AGENT_START_PROCESS")
    await i.until(lambda: follows(i), 2, "the tracking")
    await watch(i, 60)


async def rest(i, star):
    """At a star, and still: nobody watches it, nobody has to."""
    await arrive(i, star)
    await i.change(M, "MOUNT_TRACKING", {"OFF": True})
    await i.until(lambda: not follows(i) and i.state(M, "MOUNT_TRACKING") == "Ok", 2, "the tracking to end")  # INDIGO drops the next order while it is Busy
    await watch(i, 0)


async def unwatched(i, track, star, other):
    """A goto that nobody looks at."""
    await rest(i, star)
    n = count(i)
    began = await goto(i, *other)
    await i.until(lambda: count(i) == n + 1 and why(i) == "unwatched", 3, "the brake")
    await asyncio.sleep(2)
    print(f"  stopped {still(track, began):.2f} s after the order: {why(i)}, {what(i)}; follows {follows(i)}")
    assert what(i) == "go" and not busy(i) and not follows(i)


async def forsaken(i, track, star, other):
    """Whoever looked is gone in the middle of a goto: 3 s are left."""
    await rest(i, star)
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
        await rest(i, star)
        n = count(i)
        began = await i.change(M, name, items)
        await i.until(lambda: count(i) > n and what(i) == "park", 3, "the brake")
        await asyncio.sleep(2)
        print(f"  {name}: stopped {still(track, began):.2f} s after the order, parked {i.get(M, 'MOUNT_PARK', 'PARKED')}")
        assert not i.get(M, "MOUNT_PARK", "PARKED")


async def alone(i, track, star, other):
    """What follows a star is stopped when nobody watches any more, and only then; with the guiding and the pictures."""
    await arrive(i, star)
    n = count(i)
    for _ in range(3):  # a keeper that says it again keeps it going
        await watch(i, 2)
        await asyncio.sleep(1)
    assert count(i) == n and follows(i)
    await i.change("Imager Agent", "AGENT_IMAGER_BATCH", {"EXPOSURE": 20.0, "COUNT": 1})
    await i.change("Imager Agent", "AGENT_START_PROCESS", {"EXPOSURE": True})
    await i.until(lambda: i.state("Imager Agent", "AGENT_START_PROCESS") == "Busy", 3, "the picture")
    began = time.monotonic()
    await watch(i, 2)
    await i.until(lambda: count(i) > n and why(i) == "unwatched", 4, "the brake")
    took = time.monotonic() - began
    await i.until(lambda: not follows(i) and i.state("Imager Agent", "AGENT_START_PROCESS") != "Busy", 3, "the end of both")
    print(f"  stopped after {took:.2f} of 2 s: {what(i)}")
    assert 1.9 < took < 2.3 and what(i) == "follow pictures"
    # A picture of a mount that stands still is a dark: nobody has to watch it.
    await i.change("Imager Agent", "AGENT_IMAGER_BATCH", {"EXPOSURE": 2.0, "COUNT": 1})
    await i.change("Imager Agent", "AGENT_START_PROCESS", {"EXPOSURE": True})
    await watch(i, 0.5)
    await asyncio.sleep(1.5)
    assert count(i) == n + 1 and i.state("Imager Agent", "AGENT_START_PROCESS") == "Busy", "a mount that stands still is not stopped"
    await i.until(lambda: i.state("Imager Agent", "AGENT_START_PROCESS") == "Ok", 5, "the dark")


async def stray(i, track, star, other):
    """It begins to follow the stars by itself, as some do when they are switched on: nobody has asked, and it is no STOP."""
    await rest(i, star)
    n = count(i)
    on = []  # it is on for some milliseconds: both words can be there before anybody looks
    i.listeners.append(lambda *_: on.append(follows(i)))
    began = await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await i.until(lambda: True in on and not follows(i), 3, "it to follow, and the brake to end that")
    i.listeners.pop()
    print(f"  it followed for {time.monotonic() - began:.2f} s, STOPs {count(i) - n}")
    assert count(i) == n
    # Out of the park, where it also begins by itself, a moment after the parking: who watched that one has not asked for this.
    await arrive(i, star)
    await i.change(M, "AGENT_START_PROCESS", {"PARK": True})
    parked = lambda: i.get(M, "MOUNT_PARK", "PARKED") and i.state(M, "MOUNT_PARK") == "Ok" and not busy(i)
    while not parked():
        await watch(i, 3)
        await asyncio.sleep(0.1)
    on.clear()
    i.listeners.append(lambda *_: on.append(follows(i)))
    await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
    await asyncio.sleep(4)
    i.listeners.pop()
    print(f"  out of the park at once: it followed {True in on}, follows {follows(i)}, STOPs {count(i) - n}")
    assert True in on and not follows(i) and count(i) == n


async def hand(i, track, star, other):
    """By hand: held, let go, an order that nobody holds, one that nobody watches, and a keeper that goes away under the finger."""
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
    await rest(i, star)
    n = count(i)
    await i.change(M, "MOUNT_SLEW_RATE", {"MAX": True})
    await i.change(B, "BRAKE", {"SECONDS": 2, "STOPS": count(i)})
    began = await i.change(M, "MOUNT_MOTION_DEC", {"SOUTH": True})
    await asyncio.sleep(1.5)
    print(f"  held, and watched by nobody: moved for {still(track, began):.2f} s")
    assert not turns() and still(track, began) < 0.6 and count(i) == n
    await i.change(B, "BRAKE", {"SECONDS": 2, "STOPS": count(i)})
    await watch(i, 1)
    began = await i.change(M, "MOUNT_MOTION_DEC", {"SOUTH": True})
    await asyncio.sleep(1.8)
    print(f"  watched for 1 s, held longer: moved for {still(track, began):.2f} s: {why(i)}, {what(i)}")
    assert not turns() and still(track, began) < 1.6 and count(i) == n + 1 and what(i) == "hand"


async def twins(i, track, star, other):
    """The same STOP on two ways, and what comes between them."""
    await arrive(i, star)
    # The second one comes after the next order: it does nothing.
    status, n = await post("a1" + RUN)
    assert status == 200
    await i.until(lambda: count(i) == n and i.get(B, "STOP", "ID") == "a1" + RUN, 2, "the news of the STOP")
    await i.change(B, "KNOWS", {"STOPS": n})
    await watch(i, 5)
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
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


CASES = [unwatched, forsaken, park, alone, stray, hand, twins, races]


async def main():
    async with Indigo("brake") as i:
        await i.quiet()
        assert not i.state("Keeper", "LIMITS"), "the keeper is there: stop it first"
        await setup(i)
        await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
        track = Track(i)
        star, other = await high(i)
        for case in [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]:
            print(f"{case.__name__}: {case.__doc__}")
            await case(i, track, star, other)
        await post("end" + RUN)
    print("all right")


if __name__ == "__main__":
    asyncio.run(main())
