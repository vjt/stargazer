#!/usr/bin/env python3
"""Dithering, and the end of a series after the picture that is being taken, as INDIGO does them.

usage: dither.py [PART ...]     (all of them if none is given; guide.py once before, for the calibration)

  cost   how long the stars take to stand still again, and whether they do (20 minutes)
  alone  with a guider that does not guide, that lost its star, that gives up in the middle: a series must neither hang nor fail
  last   the order to end after this picture (docs/protocol.md, "Pictures") at every moment, twice, and with a STOP after it: the files that
         are there, against what INDIGO's counts say
"""
import asyncio
import math
import random
import statistics
import sys
import time

import aiohttp

from guide import G, pick_star
from indigo import URL, Indigo
from mount import STARS, slew_to
from sequence import I
from setup import setup

FILES = URL.replace("ws", "http", 1).rstrip("/") + "/files/home/indigo/indigo_image_cache/"
GUIDE_CAMERA = "CCD Guider Simulator"
LAST = "AGENT_IMAGER_BREAKPOINT"


def stat(i, item, agent=I):
    return i.get(agent, "AGENT_IMAGER_STATS" if agent == I else "AGENT_GUIDER_STATS", item)


def busy(i, agent=I):
    return i.state(agent, "AGENT_START_PROCESS") == "Busy"


async def files():
    async with aiohttp.ClientSession() as http, http.get(FILES) as r:
        return {l.split("\t")[0] for l in (await r.text()).splitlines() if l.startswith("dither")}


async def begin(i, count, exposure, dither=True, every=1):
    await i.change(I, "CCD_UPLOAD_MODE", {"LOCAL": True})
    await i.change(I, "CCD_LOCAL_MODE", {"OBJECT": "dither", "PREFIX": "%o_%3S"})
    await i.change(I, "AGENT_PROCESS_FEATURES", {"ENABLE_DITHERING": dither})
    await i.change(I, "AGENT_IMAGER_BATCH", {"COUNT": float(count), "EXPOSURE": float(exposure), "DELAY": 0.0, "FRAMES_TO_SKIP_BEFORE_DITHER": every - 1.0})
    await i.change(I, "AGENT_START_PROCESS", {"EXPOSURE": True})
    await i.until(lambda: busy(i) and stat(i, "FRAME") == 1 and stat(i, "FRAMES") == count, 5, "the series")


async def guide(i):
    if not busy(i, G):
        await i.change(G, "AGENT_START_PROCESS", {"GUIDING": True})
    await i.until(lambda: stat(i, "PHASE", G) == 0 and stat(i, "FRAME", G) > 8, 40, "the guiding")


async def dithers(i, count, exposure, every=1):
    """A series. Of each dither the seconds, how far the star had to go on the longer axis, and how far it still was when INDIGO
    went on; and the seconds of the whole."""
    def place():
        return [i.get(G, "AGENT_GUIDER_DITHERING_OFFSETS", x) for x in "XY"]

    spans, since, was = [], None, place()
    start = time.monotonic()
    await begin(i, count, exposure, every=every)

    def see(now, kind, body):
        nonlocal since, was
        if (body.get("device"), body.get("name")) == (I, "AGENT_IMAGER_STATS"):
            if stat(i, "PHASE") == 4:
                since = since or now
            elif since:
                to = place()
                spans.append((round(now - since, 1), round(max(abs(a - b) for a, b in zip(to, was)), 1), round(max(abs(stat(i, x, G)) for x in ("DRIFT_X", "DRIFT_Y")), 2)))
                since, was = None, to

    i.listeners.append(see)
    await i.until(lambda: not busy(i), count * (exposure + 65), "the end of the series")
    i.listeners.remove(see)
    assert i.state(I, "AGENT_START_PROCESS") == "Ok" and stat(i, "FRAME") == count
    return spans, time.monotonic() - start


async def cost(i):
    """As INDIGO comes (5 pictures of a star that stands still), and as our page sets it (app/dither.js): so many that the star has arrived."""
    before = {k: v["value"] for k, v in i.get(G, "AGENT_GUIDER_SETTINGS")["items"].items() if k in ("EXPOSURE", "STACK") or k.startswith("DITHERING")}
    step = abs(i.get(G, "AGENT_GUIDER_SETTINGS", "SPEED_RA")) * math.cos(math.radians(STARS["Capella"][1]))
    print(f"with each second of pulse the star goes {step:.2f} points of the guide camera to the east or west")
    await i.change(G, "AGENT_GUIDER_DITHERING_STRATEGY", {"RANDOM": True})
    for seconds, far, still in ((1, 3, 5), (1, 3, None), (2, 3, None)):
        still = still or 5 + math.ceil(2 * far / step)
        await i.change(G, "AGENT_GUIDER_SETTINGS", {"EXPOSURE": float(seconds), "STACK": 10.0, "DITHERING_MAX_AMOUNT": float(far), "DITHERING_LIMIT": float(still), "DITHERING_SETTLE_TIME_LIMIT": 2.0 * still * (seconds + 1)})
        await i.change(G, "AGENT_ABORT_PROCESS", {"ABORT": True})  # a new guiding, with a new measure of how quiet it is
        await i.until(lambda: not busy(i, G), 5, "the end of the guiding")
        await guide(i)
        spans, _ = await dithers(i, 21, 10, 4)
        print(f"guide pictures of {seconds} s, up to {far} points, {still} pictures: {', '.join(f'{s} s for {d} ({left} left)' for s, d, left in spans)}; on average {statistics.fmean(s for s, *_ in spans):.1f} s", flush=True)
    await i.change(G, "AGENT_GUIDER_SETTINGS", before)


async def alone(i):
    await i.change(G, "AGENT_ABORT_PROCESS", {"ABORT": True})
    await i.until(lambda: not busy(i, G), 5, "the end of the guiding")
    print("nobody guides: dithers, seconds of 4 pictures of 1 s:", *await dithers(i, 4, 1))
    await i.change(G, "AGENT_START_PROCESS", {"CLEAR_SELECTION": True})
    await asyncio.sleep(0.5)
    await i.change(I, "FILTER_RELATED_AGENT_LIST", {G: False})
    print("no guider at all:", *await dithers(i, 4, 1))
    await i.change(I, "FILTER_RELATED_AGENT_LIST", {G: True})

    await pick_star(i)
    await guide(i)
    await i.change(GUIDE_CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": -2.0})
    await i.until(lambda: stat(i, "SNR", G) == 0, 20, "the loss of the star")
    print("the star is lost:", *await dithers(i, 3, 1))
    await i.change(GUIDE_CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": 8.5})
    await guide(i)
    await begin(i, 3, 2)
    await i.until(lambda: stat(i, "PHASE") == 4, 10, "a dither")
    await i.change(G, "AGENT_ABORT_PROCESS", {"ABORT": True})
    ended = await i.until(lambda: not busy(i, G), 5, "the end of the guiding")
    await i.until(lambda: stat(i, "PHASE") == 3, 70, "the next picture")
    print(f"the guiding ends during a dither: the next picture begins {time.monotonic() - ended:.1f} s later")
    await i.until(lambda: not busy(i), 20, "the end of the series")
    assert i.state(I, "AGENT_START_PROCESS") == "Ok"


async def last(i):
    """What our page does: the order is a breakpoint, and whoever sees INDIGO wait there ends the series."""
    async def finish(wait=10):
        """Until the end; the page's part of it."""
        await i.until(lambda: not busy(i) or i.state(I, "AGENT_PAUSE_PROCESS") == "Busy", wait, "the pause in front of the next picture")
        waited = busy(i)
        if waited:
            await i.change(I, "AGENT_ABORT_PROCESS", {"ABORT": True})
            await i.until(lambda: not busy(i), 3, "the end")
        await i.change(I, LAST, {"PRE_DELAY": False})
        await i.until(lambda: not i.get(I, LAST, "PRE_DELAY"), 3, "the order to be forgotten")
        return waited

    async def check(what, before, frame, state="Ok", say=True):
        """The files that are there, against INDIGO's counts as the page reads them."""
        await asyncio.sleep(0.1)
        new, counted = len(await files() - before), stat(i, "FRAME") - (i.state(I, "CCD_IMAGE_FILE") == "Busy")
        if say:
            print(f"{what}: {new} files, FRAME {stat(i, 'FRAME'):.0f} of {stat(i, 'FRAMES'):.0f}, the file {i.state(I, 'CCD_IMAGE_FILE')}, process {i.state(I, 'AGENT_START_PROCESS')}, pause {i.state(I, 'AGENT_PAUSE_PROCESS')}")
        assert new == counted and frame in (None, new), f"{what}: {new} files, INDIGO counts {counted}, wanted {frame}"

    async def order():
        await i.change(I, LAST, {"PRE_DELAY": True})

    before = await files()
    await begin(i, 5, 2, False)
    await i.until(lambda: stat(i, "FRAME") == 2, 10, "the second picture")
    await order()
    await asyncio.sleep(0.2)
    await order()
    await i.until(lambda: i.state(I, "AGENT_PAUSE_PROCESS") == "Busy", 5, "the pause")
    await asyncio.sleep(3)
    assert busy(i) and len(await files() - before) == 2, "without anybody it has to wait, and take no more"
    print("the order twice during a picture, and nobody there for 3 s: it waits, and takes no more")
    await finish()
    await check("  then the end", before, 2)

    before = await files()
    await begin(i, 2, 1, False)
    await i.until(lambda: stat(i, "FRAME") == 2, 10, "the last picture")
    await order()
    await finish()
    await check("during the last picture", before, 2)

    before = await files()
    await guide(i)
    await begin(i, 3, 3)
    await i.until(lambda: stat(i, "PHASE") == 4, 10, "a dither")
    await order()
    await i.change(I, "AGENT_ABORT_PROCESS", {"ABORT": True})  # no picture is being taken: the page does not wait
    print(f"during a dither: it waited {await finish()}")
    await check("  then", before, 1)

    for what, wait in (("a STOP right after it", 0), ("a STOP while it waits", None)):
        before = await files()
        await begin(i, 5, 2, False)
        await i.until(lambda: stat(i, "FRAME") == 2, 10, "the second picture")
        await order()
        if wait is None:
            await i.until(lambda: i.state(I, "AGENT_PAUSE_PROCESS") == "Busy", 5, "the pause")
        sent = await i.change(I, "AGENT_ABORT_PROCESS", {"ABORT": True})
        took = await i.until(lambda: not busy(i), 3, "the end") - sent
        await finish()
        await check(f"{what} (the end {took * 1000:.0f} ms after it)", before, 1 if wait == 0 else 2)

    # Short pictures, and the order at any moment of them: also in the few milliseconds between two.
    waits, late, more = 0, 0, []
    for n in range(60):
        before = await files()
        await begin(i, 6, 0.3, False)
        await i.until(lambda: stat(i, "FRAME") == 2, 10, "the second picture")
        await asyncio.sleep(random.random() * 0.8)
        frame = stat(i, "FRAME")
        await order()
        if n % 3 == 2:  # a STOP soon after it, sometimes at the same moment as the page's own end
            await asyncio.sleep(random.random() * 0.4)
            await i.change(I, "AGENT_ABORT_PROCESS", {"ABORT": True})
            await i.until(lambda: not busy(i), 3, "the end after a STOP")
            late += 1
        waits += await finish()
        await check(f"at any moment, number {n}", before, None, say=False)
        more.append(int(stat(i, "FRAME") - frame))
    print(f"at any moment, 60 times: it waited {waits} times, {late} with a STOP after it; the files and INDIGO's counts agree each time;"
          f" pictures begun after the order: none {more.count(0)}, one {more.count(1)}, two or more {sum(m > 1 for m in more)}")
    assert max(more) <= 1
    before = await files()
    await begin(i, 3, 0.3, False)
    await i.until(lambda: not busy(i), 10, "a whole series")
    await check("a series after all this is whole again", before, 3)


PARTS = {"cost": cost, "alone": alone, "last": last}


async def main():
    async with Indigo("dither") as i:
        await setup(i)
        if not busy(i, G):
            await slew_to(i, *STARS["Capella"])
            await pick_star(i)
            await guide(i)
        for name in sys.argv[1:] or PARTS:
            print(f"-- {name}")
            await PARTS[name](i)
        for agent in (I, G):
            await i.change(agent, "AGENT_ABORT_PROCESS", {"ABORT": True})
        await i.quiet(1, 3)


if __name__ == "__main__":
    asyncio.run(main())
