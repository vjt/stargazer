#!/usr/bin/env python3
"""Saves the devices of the evening under a name, or puts them back with one message.

usage: config.py save|load NAME
"""
import asyncio
import sys

from indigo import Indigo
from setup import CHOICES, setup

C = "Configuration Agent"


async def main():
    what, name = sys.argv[1:]
    async with Indigo("config") as i:
        await i.quiet()
        if what == "save":
            await setup(i)
            await i.change(C, "AGENT_CONFIG_SAVE", {"NAME": name})
            await i.until(lambda: i.get(C, "AGENT_CONFIG_LOAD", name) is not None, 10, "the saved configuration")
            print("saved", name)
        else:
            t = await i.change(C, "AGENT_CONFIG_LOAD", {name: True})
            end = await i.until(lambda: i.get(C, "AGENT_CONFIG_LAST_CONFIG", "NAME") == name and i.state(C, "AGENT_CONFIG_LAST_CONFIG") != "Busy", 60, "the loading")
            await i.quiet(1, 3)
            print(f"loaded {name} in {end - t:.1f} s, state {i.state(C, 'AGENT_CONFIG_LAST_CONFIG')};",
                  {f"{a} {d}": i.get(a, p, d) for a, p, d in CHOICES})
        for m in i.messages:
            if m[1] == C:
                print("message:", m[3], m[4])


asyncio.run(main())
