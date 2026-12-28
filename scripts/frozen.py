#!/usr/bin/env python3
"""A client that connects and stops reading, as a suspended phone does.
Does it slow down everybody else? A second client measures it.

usage: frozen.py [--ask N] [--every S] [--stop]
  --ask N    ask N times for the whole state (190 kB each), to fill the buffers
  --every S  one request every S seconds instead of all at once
  --stop     the healthy client sends a STOP in the middle of a slew meanwhile
"""
import argparse
import asyncio
import json
import time

import aiohttp

from indigo import URL, Indigo, Timeout
from mount import M, STARS, Track, goto, slew_to
from setup import setup


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ask", type=int, default=100)
    ap.add_argument("--every", type=float, default=0)
    ap.add_argument("--seconds", type=int, default=75)
    ap.add_argument("--stop", action="store_true")
    args = ap.parse_args()
    async with Indigo("watcher") as i:
        await setup(i)
        beats = []
        i.listeners.append(lambda now, kind, body: beats.append(now) if (body.get("device"), body.get("name")) == (M, "MOUNT_LST_TIME") else None)

        async def answer(k):
            rate = ("CENTERING", "FIND")[k % 2]
            sent = await i.change(M, "MOUNT_SLEW_RATE", {rate: True})
            try:
                return await i.until(lambda: i.get(M, "MOUNT_SLEW_RATE", rate) and i.state(M, "MOUNT_SLEW_RATE") == "Ok", 60, "answer") - sent
            except Timeout:
                return 60.0

        async def measure(seconds, label):
            beats.clear()
            start, k, times = time.monotonic(), 0, []
            while time.monotonic() - start < seconds:
                times.append(await answer(k))
                k += 1
                await asyncio.sleep(0.5)
            gaps = [b - a for a, b in zip(beats, beats[1:])]
            print(f"{label}: answers to {len(times)} orders, worst {max(times) * 1000:.0f} ms; "
                  f"mount heard {len(beats)} times, longest silence {max(gaps):.1f} s")

        await measure(10, "before")
        async with aiohttp.ClientSession() as http:
            frozen = await http.ws_connect(URL, max_msg_size=0)
            frozen._response.connection.transport.pause_reading()
            ask = json.dumps({"getProperties": {"version": 512, "client": "frozen"}})
            if args.stop:
                track = Track(i)
                await slew_to(i, *STARS["Capella"])
                await goto(i, STARS["Capella"][0], -40.0)
                await asyncio.sleep(1)

            async def fill():
                for _ in range(args.ask):
                    try:
                        await frozen.send_str(ask)
                    except ConnectionError:
                        print("the frozen client was cut off")
                        return
                    await asyncio.sleep(args.every)

            filling = asyncio.create_task(fill())
            print(f"frozen client: {args.ask} requests of the whole state, one every {args.every} s, nothing read")
            if args.stop:
                await asyncio.sleep(0.5)
                sent = await i.change(M, "AGENT_ABORT_PROCESS", {"ABORT": True})
                await i.until(lambda: i.state(M, "MOUNT_EQUATORIAL_COORDINATES") != "Busy", 60, "the stop")
                before = [p for p in track.points if p[0] <= sent][-1]
                print(f"STOP in the middle of a slew: stood still after {time.monotonic() - sent:.2f} s, "
                      f"{abs(i.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC') - before[2]):.1f} deg further on")
            await measure(args.seconds, "with the frozen client")
            filling.cancel()
            frozen._response.connection.transport.abort()
        await measure(10, "after it is gone")


asyncio.run(main())
