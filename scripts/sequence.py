#!/usr/bin/env python3
"""Takes a short sequence with the simulated main camera and fetches preview and files.

usage: sequence.py [--count N] [--exposure S] [--wire FILE] [--save DIR]
"""
import argparse
import asyncio
import os
import time
from urllib.parse import quote

import aiohttp

from indigo import URL, Indigo
from setup import setup

I = "Imager Agent"
CAMERA = "CCD Imager Simulator"
HTTP = URL.replace("ws", "http", 1).rstrip("/")
# AGENT_IMAGER_STATS.PHASE, from indigo_names.h
PHASES = ("idle", "filter", "focusing", "capturing", "dithering", "waiting", "rotating", "slewing", "calibrating")


async def start_sequence(i, count, exposure):
    await i.change(I, "CCD_UPLOAD_MODE", {"LOCAL": True})
    await i.change(I, "CCD_PREVIEW", {"ENABLED": True})
    await i.change(I, "CCD_LOCAL_MODE", {"OBJECT": "test", "PREFIX": "step0_%3S"})
    await i.change(I, "AGENT_IMAGER_BATCH", {"COUNT": float(count), "EXPOSURE": float(exposure), "DELAY": 0.0})
    await asyncio.sleep(0.5)
    sent = await i.change(I, "AGENT_START_PROCESS", {"EXPOSURE": True})
    await i.until(lambda: i.state(I, "AGENT_START_PROCESS") == "Busy", 10, "the sequence to start")
    return sent


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--exposure", type=float, default=5)
    ap.add_argument("--wire")
    ap.add_argument("--save")
    args = ap.parse_args()
    log, previews, rows = [], [], []
    async with Indigo("sequence", log=log) as i:
        await setup(i)

        def see(now, kind, body):
            if body.get("name") == "CCD_PREVIEW_IMAGE" and body.get("state") == "Ok" and kind == "setBLOBVector":
                previews.append((now, body["device"], body["items"][0]["value"]))
            if (body.get("device"), body.get("name")) == (I, "AGENT_IMAGER_STATS"):
                s = {k: v.get("value") for k, v in i.get(I, "AGENT_IMAGER_STATS")["items"].items()}
                rows.append((now, s["PHASE"], s["FRAME"], s["FRAMES"], s["EXPOSURE"]))

        i.listeners.append(see)
        start = await start_sequence(i, args.count, args.exposure)
        async with aiohttp.ClientSession() as http:
            done = 0
            while i.state(I, "AGENT_START_PROCESS") == "Busy" or done < len(previews):
                if done == len(previews):
                    await asyncio.sleep(0.05)
                    continue
                now, device, url = previews[done]
                done += 1
                asked = time.monotonic()
                async with http.get(HTTP + url) as r:
                    data = await r.read()
                print(f"preview {done}: {now - start:6.2f} s after the start, from {device!r}, {url}, "
                      f"{r.status} {r.headers.get('Content-Type')}, {len(data)} bytes, magic {data[:3].hex()}, fetched in {(time.monotonic() - asked) * 1000:.0f} ms")
                if args.save:
                    with open(os.path.join(args.save, f"preview-{done}.jpg"), "wb") as f:
                        f.write(data)
            print(f"sequence: {time.monotonic() - start:.2f} s, process {i.state(I, 'AGENT_START_PROCESS')}, "
                  f"frames {i.get(I, 'AGENT_IMAGER_STATS', 'FRAME'):.0f} of {i.get(I, 'AGENT_IMAGER_STATS', 'FRAMES'):.0f}")
            seen = []
            for now, phase, frame, frames, left in rows:
                if not seen or seen[-1][1:] != (phase, frame):
                    seen.append((now, phase, frame))
            print("steps:", "; ".join(f"{t - start:.1f} s {PHASES[int(p)]} {f:.0f}" for t, p, f in seen))
            print("time left, as sent during one exposure:", [r[4] for r in rows if r[2] == 2][:8])
            async with http.get(HTTP + "/files") as r:
                folders = (await r.text()).split("\n")
            for folder in filter(None, folders):
                async with http.get(HTTP + "/files" + quote(folder)) as r:
                    files = [l.split("\t") for l in (await r.text()).splitlines()]
                print(f"files under {folder}: {len(files)}; last: {files[-3:]}")
                last = [f for f in files if f[0].endswith(".fits")][-1:]
                for path, size, _ in last:
                    async with http.get(HTTP + "/files" + quote(folder + path)) as r:
                        data = await r.read()
                    print(f"fetched {path}: {r.status} {r.headers.get('Content-Type')}, {len(data)} bytes of {size}, starts {data[:30]!r}")
        for _, device, prop, st, text in i.messages:
            if "Imag" in (device or ""):
                print(f"message: {device} {prop or ''}: {st}: {text}")
    if args.wire:
        with open(args.wire, "w") as f:
            for t, d, text in log:
                f.write(f"{t - log[0][0]:9.3f} {d} {text}\n")


if __name__ == "__main__":
    asyncio.run(main())
