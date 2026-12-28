#!/usr/bin/env python3
"""Compares the state before and after a restart of the container.

usage: restart.py save FILE      writes the state to a file
       restart.py compare FILE   says what is different now
"""
import asyncio
import json
import sys

from indigo import Indigo

# what moves by itself: clocks, coordinates, counters
ALIVE = ("COORDINATES", "LST_TIME", "AGENT_LIMITS", "TEMPERATURE", "COOLER", "FITS_HEADER", "STATS", "IMAGE")


async def state():
    async with Indigo("restart") as i:
        await i.until(lambda: i.get("Server", "SESSION_FEATURES") or i.get("Server", "FEATURES"), 20, "the state")
        await i.quiet(1, 5)
        return {f"{d}.{n}": {k: v.get("target", v.get("value")) for k, v in p["items"].items()} for (d, n), p in i.props.items()}


async def main():
    what, path = sys.argv[1:]
    now = await state()
    if what == "save":
        with open(path, "w") as f:
            json.dump(now, f)
        print(len(now), "properties saved")
        return
    with open(path) as f:
        before = json.load(f)
    agents = lambda names: sorted(n for n in names if "Agent." in n)
    gone, new = set(before) - set(now), set(now) - set(before)
    print(f"before {len(before)}, now {len(now)}; gone {len(gone)}, of the agents {agents(gone)}; new {sorted(new)}")
    for name in sorted(set(before) & set(now)):
        if any(a in name for a in ALIVE) or before[name] == now[name]:
            continue
        for item in sorted(set(before[name]) | set(now[name])):
            a, b = before[name].get(item), now[name].get(item)
            if a != b:
                print(f"  {name}.{item}: {a!r} -> {b!r}")


asyncio.run(main())
