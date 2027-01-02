#!/usr/bin/env python3
"""The keeper on the simulated mount: what can hurt the telescope, one case after the other, with times. Needs docker: it kills and
freezes the keeper and starts INDIGO again. Where it looks past the keeper it needs compose.straight.yaml.

usage: keeper.py [CASE ...]
"""
import asyncio
import json
import math
import subprocess
import sys
import time

import aiohttp

from brake import B, M, RUN, busy, count, follows, post, still
from indigo import URL, Indigo, Timeout, told
from mount import Track, altitude
from setup import SITE, setup

K = "Keeper"
STRAIGHT = told("STRAIGHT")
BOX = told("PROJECT") + "-{}-1"


def docker(*args):
    subprocess.run(["docker", *args[:-1], BOX.format(args[-1])], check=True, stdout=subprocess.DEVNULL)


def sun():
    """The Sun of now, J2000 near enough: degrees."""
    d = time.time() / 86400 + 2440587.5 - 2451545
    g, l = math.radians(357.529 + 0.98560028 * d), 280.459 + 0.98564736 * d
    l = math.radians(l + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    e = math.radians(23.44)
    return math.degrees(math.atan2(math.cos(e) * math.sin(l), math.cos(l))) % 360 / 15, math.degrees(math.asin(math.sin(e) * math.sin(l)))


class Phone(Indigo):
    """As the page: it has a name, and says before an order how many STOPs it knows of."""

    def __init__(self, name):
        super().__init__(name)

    async def __aenter__(self):
        await super().__aenter__()
        await self.quiet()
        await self.change(K, "PHONE", {"ID": self.name})
        return self

    async def give(self, name, items, device=M):
        await self.change(B, "KNOWS", {"STOPS": count(self)})
        return await self.change(device, name, items)

    async def goto(self, ra, dec):
        await self.give("AGENT_MOUNT_EQUATORIAL_COORDINATES", {"RA": ra % 24, "DEC": dec})
        return await self.give("AGENT_START_PROCESS", {"SLEW": True})

    def no(self, name="REFUSED"):
        said = self.get(K, name, "NO")
        return json.loads(said) if said else None

    async def refused(self, act):
        """The reason why an order did not go on."""
        n = [0]
        listen = lambda _, kind, body: body.get("name") == "REFUSED" and n.append(1)
        self.listeners.append(listen)
        await act
        await self.until(lambda: len(n) > 1, 2, "the refusal")
        self.listeners.remove(listen)
        return self.no()

    @property
    def lst(self):
        return self.get(M, "MOUNT_LST_TIME", "TIME")

    def height(self):
        return self.get(M, "MOUNT_HORIZONTAL_COORDINATES", "ALT")

    async def arrive(self, h, dec):
        """To an hour angle (hours, west positive) and a declination."""
        await self.goto(self.lst - h, dec)
        try:
            await self.until(lambda: busy(self), 3)
        except Timeout:
            raise AssertionError(f"the goto did not begin: {self.no()}") from None
        await self.until(lambda: not busy(self), 30, "the goto to end")
        assert self.state(M, "AGENT_START_PROCESS") == "Ok", self.no("STOPPED")
        await asyncio.sleep(0.5)

    async def hold(self, name, item, seconds):
        end = time.monotonic() + seconds
        await self.change(B, "BRAKE", {"SECONDS": 0.8, "STOPS": count(self)})
        await self.give("MOUNT_MOTION_" + name, {item: True})
        while time.monotonic() < end and not self.no("STOPPED"):
            await self.change(B, "BRAKE", {"SECONDS": 0.8, "STOPS": count(self)})
            await asyncio.sleep(0.2)


async def low(p, track):
    """Too low: the target, the way there, the hand on the arrow, the star that sinks."""
    await p.arrive(-1, 40)
    no = await p.refused(p.goto(p.lst, -40))
    print(f"  target under the horizon: {no}")
    assert no["why"] == "low" and not busy(p)
    await p.arrive(-6.6, 35)
    no = await p.refused(p.goto(p.lst + 0.7, -25))
    print(f"  a good target, and a way that dips: {no}")
    assert no["why"] == "low" and no["way"] and not busy(p)
    await p.arrive(0, 20)
    await p.give("MOUNT_SLEW_RATE", {"MAX": True})
    await p.hold("DEC", "SOUTH", 60)
    await asyncio.sleep(1.5)
    print(f"  the arrow to the south, held: {p.no('STOPPED')['why']}, stands at {p.height():.2f} degrees")
    assert 15 <= p.height() < 26.7 and not follows(p)  # a step of the simulator is 3.75 degrees: it stands two of them and 4.1 degrees before 15 at the earliest


async def sink(p, track):
    """A star that sinks while no phone is there: the lowest height is put just under it."""
    await p.arrive(3, 0)
    was = p.height()
    await p.give("LIMITS", {"LOWEST": was - 0.05}, K)
    began = time.monotonic()
    await p.until(lambda: p.get(K, "LIMITS", "LOWEST") < was, 1, "the lowest height")
    await p.cut()
    await asyncio.sleep(25)
    async with Phone("a") as q:
        print(f"  from {was:.3f} degrees, lowest {q.get(K, 'LIMITS', 'LOWEST'):.3f}: stands at {q.height():.3f}, {q.no('STOPPED')['why']}, follows {follows(q)}")
        assert not follows(q) and q.no("STOPPED")["why"] == "low"
        await q.give("LIMITS", {"LOWEST": 15}, K)
        await asyncio.sleep(0.2)


async def light(p, track):
    """The Sun, at a place where it is near its highest: to it, and past it."""
    ra, dec = sun()
    await p.arrive(-1, 88)  # up at both places
    lst0 = (p.lst - p.get(M, "GEOGRAPHIC_COORDINATES", "LONGITUDE") / 15) % 24
    lon = ((ra - lst0) * 15 + 540) % 360 - 180
    await p.give("GEOGRAPHIC_COORDINATES", {"LATITUDE": 20.0, "LONGITUDE": lon, "ELEVATION": 0})
    await p.until(lambda: abs((p.lst - ra + 12) % 24 - 12) < 0.1, 5, "the sidereal time")
    try:
        await p.arrive(-3, 88)
        await p.arrive(-3, dec)
        for what, target in (("to the Sun", (ra, dec)), ("past the Sun", (ra - 3, dec))):
            no = await p.refused(p.goto(*target))
            print(f"  {what}: {no}")
            assert no["why"] == "sun" and not busy(p) and bool(no.get("way")) == (what == "past the Sun")
        await p.arrive(-2.2, dec)
        await p.give("MOUNT_SLEW_RATE", {"MAX": True})
        await p.hold("RA", "WEST", 60)
        await asyncio.sleep(1.5)
        at = p.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA")
        print(f"  the arrow to it, held: {p.no('STOPPED')['why']}, stands {(at - ra) * 15 * math.cos(math.radians(dec)):.1f} degrees from it")
        assert p.no("STOPPED")["why"] == "sun" and abs(at - ra) * 15 * math.cos(math.radians(dec)) > 19.9
        await p.arrive(-3, 88)
    finally:
        await p.give("GEOGRAPHIC_COORDINATES", SITE)
        await asyncio.sleep(1.5)


async def during(p, track):
    """Another target while it goes: INDIGO would end there without a word."""
    await p.arrive(-1, 30)
    first = (p.lst + 1, 70)
    await p.goto(*first)
    await p.until(lambda: busy(p), 3, "the goto")
    no = await p.refused(p.goto(p.lst, -40))
    await p.until(lambda: not busy(p), 30, "the end")
    at = p.get(M, "MOUNT_EQUATORIAL_COORDINATES")["items"]
    print(f"  {no}; ends {abs(at['DEC']['value'] - first[1]):.3f} degrees from the first target")
    assert no["why"] == "moves" and abs(at["DEC"]["value"] - first[1]) < 0.01


async def far(p):
    """Begins a long goto."""
    await p.arrive(-1, 80)
    await p.goto(p.lst, 10)
    await p.until(lambda: busy(p), 3, "the goto")
    await asyncio.sleep(1)


async def reach(seconds=15):
    """Until a new connection has the whole state: what a phone waits for."""
    began = time.monotonic()
    while True:
        try:
            async with Indigo("again") as i:
                await i.until(lambda: i.state(M, "MOUNT_EQUATORIAL_COORDINATES") and i.state(K, "LIMITS"), 5)
                return time.monotonic() - began
        except Exception:
            assert time.monotonic() - began < seconds
            await asyncio.sleep(0.1)


async def shut():
    """What the gate answers to a phone while nobody judges its orders."""
    began = time.monotonic()
    try:
        async with Indigo("phone"):
            raise AssertionError("a phone got through to INDIGO")
    except aiohttp.WSServerHandshakeError as error:
        return error.status, time.monotonic() - began


async def eyes():
    """Looks at the mount past the gate and the keeper."""
    i = await Indigo("eyes", STRAIGHT).__aenter__()
    await i.until(lambda: i.state(M, "MOUNT_EQUATORIAL_COORDINATES") and i.state(B, "STOPS"), 5)
    return i, Track(i)


async def gone(p, track, how, back):
    await far(p)
    t = time.monotonic()
    docker(how, "keeper")
    died = time.monotonic()
    i, seen = await eyes()
    await i.until(lambda: not busy(i) and not follows(i), 8, "the brake")  # two orders, one after the other
    stood = time.monotonic() - t
    await i.until(lambda: i.get(B, "STOP", "WHY") == "unwatched", 1, "why")
    print(f"  {how} took {died - t:.2f} s; the goto ended {stood:.2f} s after the order to {how}: {i.get(B, 'STOP', 'WHY')}, dec {i.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC'):.1f} of 10, follows {follows(i)}")
    assert stood < 4.5
    # A phone gets no line, and STOP all the same.
    code, late = await shut()
    sent, n = time.monotonic(), count(i)
    status, _ = await post(f"{how}-{sent}")
    print(f"  a phone gets {code} after {late:.2f} s; STOP is answered after {(time.monotonic() - sent) * 1000:.0f} ms")
    assert code in (502, 504) and status == 200
    await i.until(lambda: count(i) == n + 1, 1, "the STOP")
    # By hand, past everything: the brake alone.
    await i.change(M, "MOUNT_SLEW_RATE", {"MAX": True})
    await i.change(B, "KNOWS", {"STOPS": count(i)})
    await i.change(B, "BRAKE", {"SECONDS": 2, "STOPS": count(i)})
    began = await i.change(M, "MOUNT_MOTION_DEC", {"NORTH": True})
    await asyncio.sleep(1.5)
    print(f"  an arrow that comes to INDIGO all the same: moved for {still(seen, began):.2f} s")
    assert not i.get(M, "MOUNT_MOTION_DEC", "NORTH") and still(seen, began) < 0.5
    # A goto that nobody watches.
    n = count(i)
    await i.change(B, "KNOWS", {"STOPS": n})
    await i.change(M, "AGENT_MOUNT_EQUATORIAL_COORDINATES", {"RA": i.get(M, "MOUNT_LST_TIME", "TIME"), "DEC": 60})
    began = await i.change(M, "AGENT_START_PROCESS", {"SLEW": True})
    await i.until(lambda: count(i) > n, 2, "the brake")
    await asyncio.sleep(1)
    print(f"  a goto now: moved for {still(seen, began):.2f} s")
    await i.close()
    docker(back, "keeper")
    began = time.monotonic()
    await reach()
    print(f"  the keeper is there again after {time.monotonic() - began:.2f} s")


async def killed(p, track):
    """The keeper is killed in the middle of a goto."""
    await gone(p, track, "kill", "start")


async def frozen(p, track):
    """The keeper hangs in the middle of a goto (all its processes stand still)."""
    await gone(p, track, "pause", "unpause")


async def old(p, track):
    """A goto and a STOP are given to a keeper that hangs. When it wakes up, nothing of it may begin."""
    await p.arrive(-1, 80)
    docker("pause", "keeper")
    await p.goto(p.lst, 10)
    await asyncio.sleep(0.3)
    n = count(p)
    status, m = await post("w1" + RUN)
    await p.change(B, "STOP", {"ID": "w1" + RUN})
    await asyncio.sleep(0.5)
    docker("unpause", "keeper")  # soon: the gate has not given the connection up yet
    await asyncio.sleep(3)
    async with Phone("a") as q:
        dec = q.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")
        print(f"  0.8 s asleep: STOP {m} of {n + 1}, dec {dec:.2f} of 80, follows {follows(q)}")
        assert abs(dec - 80) <= 1.5 and not follows(q)  # the goto that waited in the keeper comes out, and the brake ends it at the first word of the mount: the simulated one takes steps of 1.5 degrees
        await q.arrive(-1, 80)
        docker("pause", "keeper")
        await q.goto(q.lst, 10)
        await asyncio.sleep(4)
        docker("unpause", "keeper")
        await asyncio.sleep(3)
    async with Phone("a") as q:
        dec = q.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")
        print(f"  a goto, 4 s asleep, no STOP: dec {dec:.2f} of 80")
        assert abs(dec - 80) < 0.5


async def phone(p, track):
    """The phone goes away without a word: with a finger on an arrow, and in the middle of a goto."""
    await p.arrive(-1, 60)
    await p.give("MOUNT_SLEW_RATE", {"MAX": True})
    async with Phone("b") as b:
        seen = Track(b)
        hold = asyncio.create_task(p.hold("DEC", "SOUTH", 20))
        await asyncio.sleep(1.2)
        hold.cancel()
        cut = time.monotonic()
        await p.cut()
        await asyncio.sleep(2)
        print(f"  by hand: last movement {still(seen, cut):.2f} s after it went")
        assert not b.get(M, "MOUNT_MOTION_DEC", "SOUTH") and still(seen, cut) < 1.2
        async with Phone("a") as q:
            await q.goto(q.lst + 1, 20)
            await q.until(lambda: busy(q), 3, "the goto")
            await b.until(lambda: busy(b), 1, "the goto")
            await q.cut()
        await b.until(lambda: not busy(b), 30, "the end of it")
        print(f"  a goto goes on, and somebody looks: {b.state(M, 'AGENT_START_PROCESS')}, dec {b.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC'):.2f} of 20")
        assert b.state(M, "AGENT_START_PROCESS") == "Ok"


async def stops(p, track):
    """STOP with everything alive, five times on each of its two ways, and with both."""
    for what in ("WebSocket", "POST", "both"):
        answers, moved = [], []
        for n in range(5):
            await p.arrive(-1, 80)
            await p.goto(p.lst, 10)
            await p.until(lambda: busy(p), 3, "the goto")
            await asyncio.sleep(0.6 + n * 0.037)
            sent, name = time.monotonic(), f"{what}-{n}-{time.time()}"
            if what != "POST":
                await p.change(B, "STOP", {"ID": name})
            if what != "WebSocket":
                await post(name)
            await p.until(lambda: p.get(B, "STOP", "ID") == name, 2, "the answer")
            answers.append(time.monotonic() - sent)
            await asyncio.sleep(1)
            moved.append(still(track, sent))
            assert not busy(p) and not follows(p)
        print(f"  {what}: answer after {', '.join(f'{x * 1000:.0f}' for x in answers)} ms; last movement seen after {', '.join(f'{x * 1000:.0f}' for x in moved)} ms")


async def two(p, track):
    """Two phones."""
    who = lambda i: "mine" if i.get(K, "COMMAND", "MINE") else "other" if i.get(K, "COMMAND", "OTHER") else "nobody"
    await p.arrive(-1, 60)
    async with Phone("b") as b:
        no = await b.refused(b.goto(b.lst, 40))
        print(f"  the second one gives an order: {no}; the first sees '{who(p)}', the second '{who(b)}'")
        assert no["why"] == "other" and (who(p), who(b)) == ("mine", "other")
        await p.goto(p.lst, 10)
        await p.until(lambda: busy(p), 3, "the goto")
        await asyncio.sleep(0.5)
        sent = await b.change(B, "STOP", {"ID": "b1" + RUN})
        await b.until(lambda: not busy(b), 2, "the STOP")
        print(f"  the second one presses STOP: ended after {(time.monotonic() - sent) * 1000:.0f} ms")
        # Its hand is refused (`stopped`) until the news of the STOP has reached the first and the keeper, some milliseconds one after the other.
        await p.until(lambda: count(p) == count(b), 2, "the news of the STOP to reach the first")
        await asyncio.sleep(0.2)
        await p.give("MOUNT_SLEW_RATE", {"MAX": True})
        hold = asyncio.create_task(p.hold("DEC", "NORTH", 5))
        try:
            await b.until(lambda: b.get(M, "MOUNT_MOTION_DEC", "NORTH"), 2, "the hand of the first")
        except Timeout:
            raise AssertionError(f"the hand of the first did not begin: {p.no()} {p.no('STOPPED')}") from None
        sent = await b.change(K, "COMMAND", {"TAKE": True})
        await b.until(lambda: not b.get(M, "MOUNT_MOTION_DEC", "NORTH"), 2, "the end of it")
        await asyncio.sleep(0.5)
        print(f"  the second one takes over, the finger of the first still on its arrow: stood still after {(time.monotonic() - 0.5 - sent) * 1000:.0f} ms; the first sees '{who(p)}', the second '{who(b)}'")
        assert (who(p), who(b)) == ("other", "mine") and not b.get(M, "MOUNT_MOTION_DEC", "NORTH")
        hold.cancel()
        await p.change(K, "COMMAND", {"TAKE": True})
        await asyncio.sleep(0.2)


async def again(p, track):
    """INDIGO starts again, alone."""
    await p.arrive(-1, 60)
    docker("restart", "indigo")
    began = time.monotonic()
    while True:
        try:
            async with Phone("a") as q:
                await q.until(lambda: q.state(M, "MOUNT_EQUATORIAL_COORDINATES") and all(q.get(a, n, d) for a, n, d in (
                    ("Imager Agent", "FILTER_CCD_LIST", "CCD Imager Simulator"), ("Guider Agent", "FILTER_CCD_LIST", "CCD Guider Simulator"), (M, "FILTER_RELATED_AGENT_LIST", "Imager Agent"))), 10, "the devices")
                print(f"  mount, cameras and their relations are there {time.monotonic() - began:.1f} s after it")
                await asyncio.sleep(1)
                return await q.change(M, "GEOGRAPHIC_COORDINATES", SITE)
        except (aiohttp.ClientError, ConnectionError, AssertionError):
            assert time.monotonic() - began < 20
            await asyncio.sleep(0.2)


CASES = [low, sink, light, during, stops, killed, frozen, old, phone, two, again]


async def main():
    for case in [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]:
        print(f"{case.__name__}: {case.__doc__.splitlines()[0]}", flush=True)
        async with Phone("a") as p:
            if not p.get(K, "COMMAND", "MINE"):
                await p.change(K, "COMMAND", {"TAKE": True})
            await setup(p)
            await p.give("MOUNT_PARK", {"UNPARKED": True})
            await asyncio.sleep(0.3)
            if p.height() < 15:  # a case that failed has left it there
                await p.give("MOUNT_SLEW_RATE", {"MAX": True})
                hold = asyncio.create_task(p.hold("DEC", "NORTH", 60))
                await p.until(lambda: p.height() > 25, 30, "the hand to bring it up")
                hold.cancel()
                await p.change(B, "BRAKE", {"SECONDS": 0})
                await asyncio.sleep(1)
            await case(p, Track(p))
    await post("end" + RUN)
    print("all right")


if __name__ == "__main__":
    asyncio.run(main())
