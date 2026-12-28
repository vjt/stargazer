#!/usr/bin/env python3
"""What the sky weighs and how fast it is, at the size of a phone.

usage: app_sky.py [--slow N]     N: the page's processor is N times slower (a cheap phone)

Bytes and requests from an empty cache; time to the first sky and to the whole one; memory; then
the time of the engine's own work for each frame at rest, while a finger drags and while the telescope moves.
This browser has no graphics chip: frames for each second here say little about a phone, the milliseconds of work say more.
"""
import argparse
import asyncio
import statistics
import subprocess

from app_browser import Phone
from indigo import Indigo
from mount import M, STARS, goto
from setup import setup


def memory():
    out = subprocess.run(["docker", "exec", "stargazer-browser", "sh", "-c",
                          "for p in /proc/[0-9]*; do tr '\\0' ' ' <$p/cmdline | grep -o 'type=[a-z-]*' | head -1; grep Pss: $p/smaps_rollup; done 2>/dev/null"], capture_output=True, text=True).stdout.split()
    sizes, kind = {}, "browser"
    for i, word in enumerate(out):
        if word.startswith("type="):
            kind = word[5:]
        elif word == "Pss:":
            sizes[kind] = sizes.get(kind, 0) + int(out[i + 1]) // 1024
            kind = "browser"
    return sizes


async def frames(b, seconds, during=None):
    await b.worker("frames = []")
    if during:
        await during(seconds)
    else:
        await asyncio.sleep(seconds)
    ms = await b.worker("frames.map(f => f[1])")
    if not ms:
        return "no frames"
    ms.sort()
    return f"{len(ms)} frames in {seconds} s, work for each: median {statistics.median(ms):.1f} ms, 95% under {ms[int(len(ms) * .95)]:.1f}, worst {ms[-1]:.1f}"


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slow", type=float, default=1)
    args = ap.parse_args()
    async with Indigo("app-sky") as i, Phone() as b:
        await setup(i)
        await b.call("Emulation.setCPUThrottlingRate", rate=args.slow)
        loop = asyncio.get_running_loop()
        start = loop.time()
        await b.go()
        print(f"the engine is ready after {loop.time() - start:.2f} s")
        await b.until("true", 1)
        last, since = -1, loop.time()
        while loop.time() - since < 2 and loop.time() - start < 20:
            n = sum(m == "loadingFinished" for m, _ in b.wire)
            if n != last:
                last, since = n, loop.time()
            await asyncio.sleep(0.05)
        print(f"everything that this view needs is there after {since - start:.2f} s")
        urls = {p["requestId"]: p["request"]["url"] for m, p in b.wire if m == "requestWillBeSent"}
        size = {}
        for m, p in b.wire:
            if m == "loadingFinished" and p["requestId"] in urls:
                url = urls[p["requestId"]].split("/app/")[-1]
                group = "engine" if "stellarium-web-engine" in url else "sky data" if url.startswith("sky/data") else "names" if "catalog" in url else "our app"
                n, total = size.get(group, (0, 0))
                size[group] = (n + 1, total + p["encodedDataLength"])
        for group, (n, total) in size.items():
            print(f"  {group}: {n} files, {total / 1000:.0f} kB")
        print(f"  all: {sum(t for _, t in size.values()) / 1000:.0f} kB")
        print("hosts asked:", sorted({u.split("/")[2] for u in urls.values() if "//" in u}))
        print("memory of the engine:", round(await b.worker("stel.HEAPU8.length / 1048576")), "MB; of the browser's processes (MB):", memory())
        await asyncio.sleep(8)  # the last things fade in
        print("at rest:", await frames(b, 5))

        async def drag(seconds):
            end, n = loop.time() + seconds, 0
            await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": 100, "y": 250}])
            while loop.time() < end:
                n += 1
                await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": 100 + abs(n % 80 - 40) * 4, "y": 250 + abs(n % 60 - 30) * 3}])
                await asyncio.sleep(0.016)
            await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])

        print("a finger drags:", await frames(b, 5, drag))
        print("memory of the engine after that:", round(await b.worker("stel.HEAPU8.length / 1048576")), "MB")
        await b.js("document.getElementById('center').click()")
        await goto(i, STARS["Capella"][0], -40.0)
        await i.until(lambda: i.state(M, "AGENT_START_PROCESS") == "Busy", 5, "the slew")
        await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 30, "the end")
        await goto(i, *STARS["Capella"])
        print("the telescope moves:", await frames(b, 5))
        await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 30, "the end")
        print("errors:", b.errors)


asyncio.run(asyncio.wait_for(main(), 58))
