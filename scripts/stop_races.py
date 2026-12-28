#!/usr/bin/env python3
"""The awkward moments for a STOP: is the mount still after each of them?"""
import asyncio

from indigo import Indigo
from mount import M, STARS, goto, slew_to
from setup import setup

ORDERS = {
    "AGENT_ABORT_PROCESS": {"ABORT": True},
    "MOUNT_ABORT_MOTION": {"ABORT_MOTION": True},
}


async def main():
    ra, dec = STARS["Capella"]
    async with Indigo("stop-races") as i:
        await setup(i)

        async def position():
            at = i.get(M, "MOUNT_EQUATORIAL_COORDINATES")["items"]
            return at["RA"]["value"], at["DEC"]["value"]

        async def moves(seconds=2.5):
            a = await position()
            await asyncio.sleep(seconds)
            b = await position()
            return abs(a[0] - b[0]) > 1e-4 or abs(a[1] - b[1]) > 1e-3

        async def slew_and_stop_together():
            await goto(i, ra, -10.0)

        async def slew_past_the_agent():
            await i.change(M, "MOUNT_ON_COORDINATES_SET", {"TRACK": True})
            await i.change(M, "MOUNT_EQUATORIAL_COORDINATES", {"RA": ra, "DEC": -10.0})
            await asyncio.sleep(1)

        async def hand_paddle():
            await i.change(M, "MOUNT_SLEW_RATE", {"MAX": True})
            await i.change(M, "MOUNT_MOTION_DEC", {"SOUTH": True})
            await asyncio.sleep(1)

        async def parking():
            await i.change(M, "AGENT_START_PROCESS", {"PARK": True})
            await asyncio.sleep(1)

        for begin in (slew_and_stop_together, slew_past_the_agent, hand_paddle, parking):
            for order, items in ORDERS.items():
                result = await slew_to(i, ra, dec)
                assert result[1] == "Ok", result
                before = len(i.messages)
                await begin()
                moving = begin is slew_and_stop_together or await moves(0.6)
                await i.change(M, order, items)
                await asyncio.sleep(1)
                after = await moves()
                print(f"{begin.__name__:24} {order:20} was moving {moving}, moves after the stop {after}, "
                      f"coordinates {i.state(M, 'MOUNT_EQUATORIAL_COORDINATES')}, process {i.state(M, 'AGENT_START_PROCESS')}, "
                      f"parked {i.get(M, 'MOUNT_PARK', 'PARKED')}, tracking {i.get(M, 'MOUNT_TRACKING', 'ON')}")
                if after:  # leave it safe before going on
                    await i.change(M, "MOUNT_ABORT_MOTION", {"ABORT_MOTION": True})
                    await asyncio.sleep(1)
                    for _, d, p, s, t in i.messages[before:]:
                        print(f"    message: {d} {p or ''}: {s}: {t}")
                if i.state(M, "AGENT_START_PROCESS") == "Busy":  # the mount stands still, the agent does not know
                    before = len(i.messages)
                    await goto(i, ra, dec)
                    print(f"    the agent is still busy; a goto now: moves {await moves()}, said {[m[4] for m in i.messages[before:]]}")
                    await i.change(M, "AGENT_ABORT_PROCESS", {"ABORT": True})
                    await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 5, "the agent to be free")
                    print(f"    AGENT_ABORT_PROCESS frees it: process {i.state(M, 'AGENT_START_PROCESS')}")
        print("goto again:", await slew_to(i, ra, dec))


asyncio.run(main())
