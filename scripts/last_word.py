#!/usr/bin/env python3
"""Does INDIGO lose the last word about a property? (docs/findings.md; its library has a patch of ours against it, docker/drivers/libindigo.patch)

An axis of the mount is told "off" twice, up to 8 ms apart, while some more clients listen: each one makes the telling longer. When the mount's agent
still says Busy after 3 s, of a mount that stands still, the word is lost: it would say so for ever. Then the mount itself is told "off", which makes it speak again.

usage: last_word.py [SECONDS] [LISTENERS]
"""
import asyncio
import random
import sys
import time

from indigo import Indigo
from setup import setup

A, D, N, OFF = "Mount Agent", "Mount Simulator", "MOUNT_MOTION_RA", {"WEST": False, "EAST": False}


async def main(seconds, listeners):
    crowd = [await Indigo(f"listener {n}").__aenter__() for n in range(listeners)]
    async with Indigo("last word") as i:
        await setup(i)
        await i.change(A, "MOUNT_PARK", {"UNPARKED": True})
        await i.until(lambda: i.get(A, "MOUNT_PARK", "UNPARKED") and i.state(A, "MOUNT_PARK") == "Ok", 10, "the way out of the park")
        pairs, lost, end = 0, 0, time.monotonic() + seconds
        while time.monotonic() < end:
            pairs += 1
            for _ in range(2):
                await i.change(A, N, OFF)
                await asyncio.sleep(random.random() * 0.008)
            await asyncio.sleep(0.05)
            sent = time.monotonic()
            while i.state(A, N) == "Busy" and time.monotonic() < sent + 3:
                await asyncio.sleep(0.01)
            if i.state(A, N) == "Busy":
                lost += 1
                await i.change(D, N, OFF)
                await i.until(lambda: i.state(A, N) != "Busy", 5, "the agent to hear it")
        print(f"{pairs} pairs of orders, {listeners} more clients: the last word lost {lost} times")
        await i.change(A, "MOUNT_PARK", {"PARKED": True})
    for one in crowd:
        await one.close()
    return lost > 0


sys.exit(asyncio.run(main(*(int(a) for a in [*sys.argv[1:], *["150", "8"][len(sys.argv) - 1:]]))))
