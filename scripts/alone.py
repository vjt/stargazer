#!/usr/bin/env python3
"""What holds with no page open: marks, the hand, the way, the park, a keeper and an INDIGO that die. No browser: orders go through the gate as a
phone gives them, and what the mount did is read from the mount itself.

Needs a container with systemd, the units of the package and a simulated StarGO (docs/findings.md) that writes down where it is (/run/fake/at) and
what it was told (/run/fake/said).

usage: BOX=container INDIGO_URL=ws://127.0.0.1:port/ alone.py [CASE ...]
"""
import asyncio
import json
import os
import subprocess
import sys
import time

import aiohttp

from brake import B, M, busy, count, follows
from indigo import Indigo, Timeout
from keeper import K, Phone
from setup import SITE

BOX, MOUNT, I = os.environ["BOX"], "Mount LX200", "Imager Agent"
BEFORE = 2.0


def sh(command):
    return subprocess.run(["docker", "exec", BOX, "sh", "-c", command], check=True, capture_output=True, text=True).stdout


class Truth:
    """The mount itself: (time, axis of the right ascension, of the declination, motors), from home and in degrees, as app/reach.js counts them."""

    def __init__(self, lst):
        self.lst0 = lst - time.time() / 3600 * 1.00273791
        self.began = time.time()

    def points(self, since=None):
        since = since or self.began
        n = int((time.time() - since) * 60) + 100
        for line in sh(f"tail -n {n} /run/fake/at").splitlines():
            t, ra, dec, looks, motors = line.split()
            if float(t) >= since:
                hour = (self.lst0 + float(t) / 3600 * 1.00273791 - float(ra) + 12) % 24 - 12
                yield float(t), ((hour + (-6 if looks == "W" else 6)) * 15 + 180) % 360 - 180, (90 - float(dec)) * (1 if looks == "W" else -1), motors, float(ra), float(dec)

    def now(self):
        return list(self.points(time.time() - 0.3))[-1]

    def stood(self, since):
        """Seconds from `since` until its motors stood still, all of them, for good; None when they do not."""
        points = list(self.points(since))
        last = [p[0] for p in points if p[3] != "00"]
        return None if points[-1][3] != "00" else max(0.0, last[-1] - since) if last else 0.0


def told(since):
    """The commands that moved the mount or stopped it."""
    return [line.split()[1] for line in sh("cat /run/fake/said 2>/dev/null || true").splitlines() if float(line.split()[0]) >= since]


async def ready(p):
    """The simulated StarGO, told where it is and that it is at home."""
    await p.change(K, "COMMAND", {"TAKE": True})
    await p.change(K, "LIMITS", {"LOWEST": 0.0})
    await p.change(K, "LIMITS", {"BEFORE": BEFORE})
    if not p.get(M, "FILTER_MOUNT_LIST", MOUNT):
        await p.change(M, "FILTER_MOUNT_LIST", {MOUNT: True})
    await p.until(lambda: p.state(M, "MOUNT_EQUATORIAL_COORDINATES") and p.get(M, "MOUNT_HOME_SET"), 15, "the mount")
    if not p.get(I, "FILTER_CCD_LIST", "CCD Imager Simulator"):
        await p.change(I, "FILTER_CCD_LIST", {"CCD Imager Simulator": True})
    await p.change(M, "FILTER_RELATED_AGENT_LIST", {I: True})
    if abs((p.get(M, "GEOGRAPHIC_COORDINATES", "LONGITUDE") or 0) - SITE["LONGITUDE"]) > 20:
        await p.change(M, "GEOGRAPHIC_COORDINATES", SITE)
        await asyncio.sleep(1.5)
    sides = lambda: [p.get(M, "MOUNT_SIDE_OF_PIER", s) for s in ("EAST", "WEST")]
    if not any(sides()):
        await p.change(M, "MOUNT_HOME_SET", {"CURRENT": True})
        await p.until(lambda: any(sides()), 8, "the home")
    if p.get(M, "MOUNT_PARK", "PARKED"):
        await p.give("MOUNT_PARK", {"UNPARKED": True})
    await asyncio.sleep(1.5)
    for alert in json.loads(p.get(K, "ALERTS", "LIST")):
        await p.change(K, "READ", {"ID": alert["id"]})
    await unmark(p)


marks = lambda p: json.loads(p.get(K, "MARKS", "LIST"))
alerts = lambda p: json.loads(p.get(K, "ALERTS", "LIST"))


async def unmark(p):
    for m in marks(p):
        await p.give("UNMARK", {"RA": m["ra"], "DEC": m["dec"]}, K)
    await p.until(lambda: not marks(p), 2, "the marks to go")


def at(p, ra, dec):
    """The place in the sky for these axes, with the tube in the west of the pier: dec from home, positive."""
    return (p.lst - (ra / 15 - 6)) % 24, 90 - dec


async def to(p, ra, dec):
    await p.goto(*at(p, ra, dec))
    try:
        await p.until(lambda: busy(p), 3)
    except Timeout:
        raise AssertionError(f"the goto to {ra} {dec} did not begin: {p.no()}") from None
    await p.until(lambda: not busy(p), 90, "the goto to end")
    assert p.state(M, "AGENT_START_PROCESS") == "Ok", p.no("STOPPED")
    await asyncio.sleep(1.2)


async def mark(p):
    n, stops = len(marks(p)), count(p)
    await p.give("MARK", {"HERE": True}, K)
    await p.until(lambda: len(marks(p)) > n and count(p) > stops and not follows(p), 3, "the mark, and the end of the following: it stands on it")
    await asyncio.sleep(1)  # INDIGO still ends what the STOP has ended: an order that comes 0.2 s after it fails
    return marks(p)[-1]


async def pictures(p, seconds=1.0, n=500):
    await p.change(I, "CCD_UPLOAD_MODE", {"LOCAL": True})
    await p.change(I, "AGENT_IMAGER_BATCH", {"EXPOSURE": seconds, "COUNT": n})
    await p.give("AGENT_START_PROCESS", {"EXPOSURE": True}, I)
    await p.until(lambda: p.state(I, "AGENT_START_PROCESS") == "Busy", 3, "the pictures")


async def again():
    """A new connection when there is somebody to talk to."""
    began = time.monotonic()
    while True:
        try:
            p = await Phone("a").__aenter__()
            if p.state(K, "ALERTS") and p.state(M, "AGENT_START_PROCESS"):
                return p
            await p.close()
        except (aiohttp.ClientError, ConnectionError, Timeout, KeyError):
            pass
        assert time.monotonic() - began < 30, "nobody there"
        await asyncio.sleep(0.2)


async def follow(p, truth):
    """It follows a star into a mark while no phone is there, and takes pictures."""
    await to(p, 40, 50)
    m = await mark(p)
    limit = m["ra"] - BEFORE
    await to(p, limit - 0.12, 50)
    await pictures(p)
    print(f"  the mark is at {m['ra']:.2f}, so it stops at {limit:.2f}; it follows from {truth.now()[1]:.2f}, until {p.get(K, 'UNTIL', 'WHEN')} ({p.get(K, 'UNTIL', 'WHY')})")
    await p.cut()
    await asyncio.sleep(40)
    points = list(truth.points(time.time() - 38))
    end = next(x for x in points if x[3] == "00")
    async with Phone("a") as q:
        print(f"  the motors stood at {end[1]:.3f}: {q.no('STOPPED')}, pictures {q.state(I, 'AGENT_START_PROCESS')}, follows {follows(q)}")
        assert abs(end[1] - limit) < 0.02 and q.no("STOPPED")["why"] == "touches" and q.state(I, "AGENT_START_PROCESS") != "Busy" and not follows(q)


async def arrow(p, truth):
    """An arrow held into a mark, at each of the four speeds."""
    await to(p, 60, 50)
    m = await mark(p)
    limit = m["ra"] - BEFORE
    for speed, first in (("GUIDE", 0.12), ("CENTERING", 0.3), ("FIND", 4), ("MAX", 14)):
        await to(p, limit - first - 2, 50)  # what it goes to moves on with the sky meanwhile: the last way is a short one
        await to(p, limit - first, 50)
        await p.give("MOUNT_SLEW_RATE", {speed: True})
        await asyncio.sleep(0.5)
        began = time.time()
        hold = asyncio.create_task(p.hold("RA", "WEST", 30))
        await p.until(lambda: p.no("STOPPED"), 30, "the end")
        hold.cancel()
        await asyncio.sleep(1.5)
        points = list(truth.points(began))
        moved = [x for x in points if x[3][0] == "5"]
        assert moved, (p.no(), p.no("STOPPED"), told(began))
        fast = (moved[-1][1] - moved[0][1]) / (moved[-1][0] - moved[0][0])
        print(f"  {speed}: {fast:.3f} degrees a second, the motor stood {limit - moved[-1][1]:.3f} degrees before {limit:.2f}, {m['ra'] - moved[-1][1]:.2f} before the mark ({p.no('STOPPED')['why']})")
        assert moved[-1][1] <= limit + 0.01 and points[-1][3] == "00"
    no = await p.refused(p.give("MOUNT_MOTION_RA", {"WEST": True}))
    hand = p.get(K, "HAND", "WEST"), p.get(K, "HAND", "EAST")
    print(f"  once more the same way: {no}; the arrows say west '{hand[0]}', east '{hand[1]}'")
    assert no["why"] == "touches" and hand[0].endswith("touches") and hand[1] == ",,,"


async def way(p, truth):
    """A goto whose end is past a mark, one whose way is, and the park."""
    await to(p, 70, 50)
    await mark(p)
    await to(p, 20, 25)
    await mark(p)
    began = time.time()
    no = await p.refused(p.goto(*at(p, 75, 50)))
    print(f"  the end past the mark: {no}")
    assert no["why"] == "touches"
    await to(p, 60, 50)
    began = time.time()
    no = await p.refused(p.goto(*at(p, 10, 8)))
    print(f"  the way past the mark: {no}")
    assert no["why"] == "touches"
    no = await p.refused(p.give("AGENT_START_PROCESS", {"PARK": True}))
    print(f"  the way home past the mark: {no}")
    assert no["why"] == "touches"
    await asyncio.sleep(2)
    orders = [c for c in told(began) if c[0] == "M" or c == "X362"]
    print(f"  what the mount was told of all this: {orders}")
    assert not orders
    await unmark(p)
    await p.give("AGENT_START_PROCESS", {"PARK": True})
    await p.until(lambda: p.get(M, "MOUNT_PARK", "PARKED") and p.state(M, "MOUNT_PARK") == "Ok", 60, "the park")
    print("  without marks it parks")


async def keeper(p, truth):
    """The keeper dies, hangs, and stays away, while the mount follows a star and takes pictures."""
    pid = "$(systemctl show -p MainPID --value stargazer-keeper)"
    for what, command, wait in (("killed", f"kill -9 {pid}", 6), ("hung", f"kill -STOP {pid}", 18), ("away for good", "systemctl stop stargazer-keeper", 20)):
        await to(p, 30, 50)
        await pictures(p)
        await asyncio.sleep(3)
        await p.close()
        began = time.time()
        sh(command)
        await asyncio.sleep(wait)
        if what == "away for good":
            sh("systemctl start stargazer-keeper")
        p = await again()
        await asyncio.sleep(2)
        moved = truth.stood(began)
        runs = p.state(I, "AGENT_START_PROCESS") == "Busy"
        told_ = [{**a, "from": round(a["from"] / 1000 - began, 1), "to": round(a["to"] / 1000 - began, 1)} for a in alerts(p)]
        print(f"  {what}: the motors {'went on' if moved is None else f'stood after {moved:.1f} s'}, the pictures {'went on' if runs else 'ended'}; alert {told_}")
        assert (moved is None) == runs == (what != "away for good") and [a["who"] for a in told_] == ["keeper"]
        await p.change(I, "AGENT_ABORT_PROCESS", {"ABORT": True})
        for a in alerts(p):
            await p.change(K, "READ", {"ID": a["id"]})
        await asyncio.sleep(1)
    print("  the book:", sh("cat /var/lib/stargazer/indigo_image_cache/book/*.txt | grep alert | tail -3").replace("\t", " | ").strip().replace("\n", "\n            "))
    # and while it goes somewhere
    await to(p, 80, 60)
    await p.goto(*at(p, 10, 20))
    await p.until(lambda: busy(p), 3, "the goto")
    await asyncio.sleep(3)
    began = time.time()
    sh(f"kill -9 {pid}")
    await p.close()
    await asyncio.sleep(6)
    p = await again()
    print(f"  killed in a goto: the motors stood after {truth.stood(began):.1f} s; alert {[a['stopped'] for a in alerts(p)]}")
    assert truth.stood(began) < 3.5 and alerts(p)[0]["stopped"].startswith("go")
    return p


async def indigo(p, truth):
    """INDIGO dies and hangs, while an arrow is held, in a goto, and while the mount follows a star."""
    pid = "$(systemctl show -p MainPID --value stargazer-indigo)"
    for how in ("KILL", "STOP"):
        for what in ("arrow", "goto", "follow"):
            await to(p, 80, 60)
            hold = None
            if what == "arrow":
                await p.give("MOUNT_SLEW_RATE", {"MAX": True})
                hold = asyncio.create_task(p.hold("RA", "EAST", 60))
            elif what == "goto":
                await p.goto(*at(p, 5, 20))
            await asyncio.sleep(2.5)
            was = truth.now()
            began = time.time()
            sh(f"kill -{how} {pid}")
            await asyncio.sleep(0.5)
            if hold:
                hold.cancel()
            await p.close()
            await asyncio.sleep(5 if how == "KILL" else 16)
            p = await again()
            await p.until(lambda: p.state(M, "MOUNT_EQUATORIAL_COORDINATES") and alerts(p), 15, "the mount and the alert")
            await asyncio.sleep(1.5)
            stood, now, [a] = truth.stood(began), truth.now(), alerts(p)
            print(f"  {how} in {what}: motors {was[3]} before, stood after {stood if stood is None else round(stood, 2)} s; alert: {a['who']}, {(a['to'] - a['from']) / 1000:.1f} s, stopped '{a['stopped']}', stands {a.get('stands')}")
            assert stood is not None and stood < (1 if how == "KILL" else 11.5) and a["who"] == "indigo" and a["stands"] and now[3] == "00"
            await p.change(K, "READ", {"ID": a["id"]})
            await p.change(K, "COMMAND", {"TAKE": True})
            await asyncio.sleep(0.5)
    return p


async def switch(p, track):
    """The mount is switched off and on: it has forgotten the speeds, and gets them back before anything moves."""
    await p.give("MOUNT_X_STARGO_TOP_SPEED", {"TOP": 6})
    await p.give("SPEEDS", {"GUIDE": 66, "CENTERING": 16, "FIND": 2}, K)
    await asyncio.sleep(1)
    try:
        await p.give("MOUNT_TRACKING", {"OFF": True})
        await asyncio.sleep(1)
        await p.give("FILTER_MOUNT_LIST", {"NONE": True})
        await asyncio.sleep(1)
        sh("systemctl restart fake")
        began = time.time()
        await asyncio.sleep(1)
        await p.give("FILTER_MOUNT_LIST", {MOUNT: True})
        await p.until(lambda: p.get(M, "MOUNT_HOME_SET") and p.state(M, "MOUNT_EQUATORIAL_COORDINATES"), 15, "the mount")
        await p.give("MOUNT_HOME_SET", {"CURRENT": True})
        no = []
        while not any(c in ("Mn", "Ms") for c in told(began)):  # a finger that cannot wait
            await p.change(B, "BRAKE", {"SECONDS": 0.8, "STOPS": count(p)})
            await p.give("MOUNT_MOTION_DEC", {"SOUTH": True})
            await asyncio.sleep(0.15)
            no.append((p.no() or {}).get("why"))
            assert time.time() - began < 20, no
        await p.change(B, "BRAKE", {"SECONDS": 0})
        orders = [c for c in told(began) if c[0] == "M" or c.startswith(("TTMX", "X03"))]
        print(f"  why not, one after the other: {list(dict.fromkeys(no))}; what the mount was told: {orders[:4]}")
        assert orders[0].startswith("TTMX06") and orders[1].startswith("X03") and orders[2] in ("Mn", "Ms")
    finally:
        await p.give("MOUNT_X_STARGO_TOP_SPEED", {"TOP": 9})
        await p.give("SPEEDS", {"GUIDE": 132, "CENTERING": 33, "FIND": 3}, K)
        await asyncio.sleep(0.5)


CASES = [follow, arrow, way, keeper, indigo, switch]


async def main():
    for case in [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]:
        print(f"{case.__name__}: {case.__doc__.splitlines()[0]}", flush=True)
        p = await again()
        try:
            await ready(p)
            p = await case(p, Truth(p.lst)) or p
        finally:
            await p.close()
    print("all right")


if __name__ == "__main__":
    asyncio.run(main())
