#!/usr/bin/env python3
"""Small facts that docs/protocol.md states, one by one. The first is the one that matters:
what happens when the phone is lost while a finger holds a direction key.
"""
import asyncio

import aiohttp

from guide import G
from indigo import Indigo
from mount import M, STARS, slew_to
from sequence import HTTP, I, start_sequence
from setup import setup


def where(i):
    e = i.get(M, "MOUNT_EQUATORIAL_COORDINATES")["items"]
    return round(e["RA"]["value"], 4), round(e["DEC"]["value"], 4)


async def finger(rate):
    a = await Indigo("finger").__aenter__()
    await setup(a)
    await slew_to(a, STARS["Capella"][0], 20.0)
    await a.change(M, "MOUNT_SLEW_RATE", {rate: True})
    await asyncio.sleep(0.3)
    start = where(a)
    await a.change(M, "MOUNT_MOTION_DEC", {"NORTH": True})
    await asyncio.sleep(2)
    down = where(a)
    await a.cut()
    await asyncio.sleep(10)
    async with Indigo("another") as b:
        await b.quiet()
        first = where(b)
        await asyncio.sleep(3)
        second = where(b)
        print(f"finger down on north at {rate}: {start}, after 2 s {down}; connection lost; 10 s later {first}, 3 s more {second}; "
              f"MOUNT_MOTION_DEC.NORTH is {b.get(M, 'MOUNT_MOTION_DEC', 'NORTH')}")
        await b.change(M, "AGENT_ABORT_PROCESS", {"ABORT": True})
        await asyncio.sleep(1)
        third = where(b)
        await asyncio.sleep(3)
        print(f"  after AGENT_ABORT_PROCESS: {third}, 3 s later {where(b)}, NORTH is {b.get(M, 'MOUNT_MOTION_DEC', 'NORTH')}")


async def main():
    await finger("MAX")
    async with Indigo("details") as i:
        await setup(i)
        await slew_to(i, *STARS["Capella"])
        for item in ("TRACK_OFF", "TRACK_ON"):
            await i.change(M, "AGENT_START_PROCESS", {item: True})
            await asyncio.sleep(1)
            print(f"{item}: MOUNT_TRACKING ON is {i.get(M, 'MOUNT_TRACKING', 'ON')}, process {i.state(M, 'AGENT_START_PROCESS')}")

        await i.change(G, "AGENT_GUIDER_SELECTION", {"X": 883.0, "Y": 694.0})
        await asyncio.sleep(0.5)
        print("guide star by its place on the picture:", {k: i.get(G, "AGENT_GUIDER_SELECTION", k) for k in "XY"})
        await i.change(G, "CCD_PREVIEW", {"ENABLED": True})
        await i.change(G, "AGENT_START_PROCESS", {"PREVIEW_1": True})
        await i.until(lambda: i.get(G, "CCD_PREVIEW_IMAGE", "IMAGE"), 20, "the guide picture")
        await asyncio.sleep(1)
        async with aiohttp.ClientSession() as http:
            async with http.get(HTTP + i.get(G, "CCD_PREVIEW_IMAGE", "IMAGE")) as r:
                print("guide camera preview:", r.status, r.headers.get("Content-Type"), len(await r.read()), "bytes")

            await start_sequence(i, 1, 1)
            await i.until(lambda: i.state(I, "AGENT_START_PROCESS") != "Busy", 20, "one picture")
            url = i.get(I, "CCD_PREVIEW_IMAGE", "IMAGE")
            for u in (url, url + "?frame=2"):
                async with http.get(HTTP + u) as r:
                    print(u, r.status, len(await r.read()), {k: v for k, v in r.headers.items() if k.lower() in ("cache-control", "etag", "last-modified")})

            path = i.get(I, "CCD_IMAGE_FILE", "FILE")
            async with http.delete(HTTP + "/files" + path) as r:
                print("DELETE", path, r.status)
            async with http.get(HTTP + "/files" + path) as r:
                print("GET the same", r.status)

        await i.change("Imager Agent", "FILTER_CCD_LIST", {"NONE": True})
        await asyncio.sleep(2)
        print("camera list on NONE: CCD_EXPOSURE under the agent is", i.get(I, "CCD_EXPOSURE"),
              "; the camera's own CONNECTION:", i.get("CCD Imager Simulator", "CONNECTION", "CONNECTED"))
        await setup(i)


if __name__ == "__main__":
    asyncio.run(main())
