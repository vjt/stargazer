#!/usr/bin/env python3
"""The phone goes away in the middle of a guided sequence, then comes back.
Then another phone falls asleep with the page open: do the others notice?
"""
import asyncio
import json
import socket
import time

import aiohttp

from guide import G, pick_star, start_guiding
from indigo import URL, Indigo
from mount import M, STARS, slew_to
from sequence import I, start_sequence
from setup import setup


def now_running(i):
    return (f"sequence {i.state(I, 'AGENT_START_PROCESS')} frame {i.get(I, 'AGENT_IMAGER_STATS', 'FRAME'):.0f}/"
            f"{i.get(I, 'AGENT_IMAGER_STATS', 'FRAMES'):.0f}, guiding {i.state(G, 'AGENT_START_PROCESS')} "
            f"phase {i.get(G, 'AGENT_GUIDER_STATS', 'PHASE'):.0f} frame {i.get(G, 'AGENT_GUIDER_STATS', 'FRAME'):.0f} "
            f"RMSE {i.get(G, 'AGENT_GUIDER_STATS', 'RMSE_RA_S'):.2f}/{i.get(G, 'AGENT_GUIDER_STATS', 'RMSE_DEC_S'):.2f} arcsec")


async def main():
    log = []
    a = await Indigo("phone-a", log=log).__aenter__()
    await setup(a)
    print("slew:", await slew_to(a, *STARS["Capella"]))
    await a.change(I, "AGENT_PROCESS_FEATURES", {"ENABLE_DITHERING": False})
    await a.change(G, "AGENT_PROCESS_FEATURES", {"ENABLE_LOGGING": True})
    await pick_star(a)
    print("calibration and guiding:", await start_guiding(a))
    await start_sequence(a, 20, 10)
    mark, start = len(log), time.monotonic()
    await asyncio.sleep(25)
    size = sum(len(t) for _, d, t in log[mark:] if d == "<")
    print(f"traffic to one client during a guided sequence: {size / (time.monotonic() - start) / 1000:.1f} kB/s")
    print("before the cut:  ", now_running(a))
    before = {k: set(v["items"]) for k, v in a.props.items()}
    await a.cut()

    await asyncio.sleep(30)

    async with Indigo("phone-b") as b:
        await b.until(lambda: b.get("Server", "SESSION_FEATURES"), 5, "the state")
        await b.quiet(0.1, 0.5)
        print("30 s with nobody connected, then after reconnecting:")
        print("                 ", now_running(b))
        after = {k: set(v["items"]) for k, v in b.props.items()}
        print(f"properties before {len(before)}, after {len(after)}, missing {sorted(set(before) - set(after))}, "
              f"new {sorted(set(after) - set(before))}, items missing {[(k, before[k] - after[k]) for k in before if k in after and before[k] - after[k]]}")
        print("preview still offered:", b.get(I, "CCD_PREVIEW_IMAGE", "IMAGE"), "; last file:", b.get(I, "CCD_IMAGE_FILE", "FILE"))
        async with aiohttp.ClientSession() as http:
            async with http.get(URL.replace("ws", "http", 1) + "guiding") as r:
                text = await r.text()
            lines = text.splitlines()
            print(f"/guiding: {r.status} {r.headers.get('Content-Type')}, {len(lines)} lines, the past of the graph is there")
            for line in lines[:2] + lines[-2:]:
                print("   ", line[:200])

            async def order(k):
                rate = ("CENTERING", "FIND")[k % 2]
                sent = await b.change(M, "MOUNT_SLEW_RATE", {rate: True})
                return await b.until(lambda: b.get(M, "MOUNT_SLEW_RATE", rate) and b.state(M, "MOUNT_SLEW_RATE") == "Ok", 60, "answer") - sent

            sleeping = socket.socket()
            sleeping.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
            host, port = URL.split("/")[2].split(":")
            sleeping.connect((host, int(port)))
            sleeping.sendall((f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                              "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            await asyncio.sleep(0.3)
            body = json.dumps({"getProperties": {"version": 512, "client": "asleep"}}).encode()
            sleeping.sendall(bytes([0x81, 0x80 | len(body), 0, 0, 0, 0]) + body)
            print("another phone connects, asks for the state and falls asleep")
            begin, worst, k = time.monotonic(), 0, 0
            while time.monotonic() - begin < 90:
                worst = max(worst, await order(k))
                k += 1
                await asyncio.sleep(0.5)
            print(f"  for 90 s: {k} orders of the other phone, worst answer {worst * 1000:.0f} ms;", now_running(b))
            sleeping.close()
        for agent in (I, G):
            await b.change(agent, "AGENT_ABORT_PROCESS", {"ABORT": True})
            await b.until(lambda: b.state(agent, "AGENT_START_PROCESS") != "Busy", 20, "the end")
        print("stopped:", now_running(b))


if __name__ == "__main__":
    asyncio.run(main())
