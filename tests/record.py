#!/usr/bin/env python3
"""Records tests/frames.txt from the simulators: what INDIGO sends to a client while the mount is
taken away and given back, goes to a star, is stopped and parked ("a"), and the whole state that it
gives to a second client at the end ("b"). A good mirror of the first must be equal to the second.
"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from indigo import Indigo  # noqa: E402
from setup import setup  # noqa: E402

M = "Mount Agent"


def frames(log):
    """Only the mount agent's: the rest says nothing new, and the file stays small."""
    for _, direction, text in log:
        message = json.loads(text)
        if direction == "<" and "message" not in message and next(iter(message.values()))["device"] == M:
            yield json.dumps(message, separators=(",", ":"))


async def main():
    first, second = [], []
    async with Indigo("record", log=first) as i:
        await setup(i)
        for device in ("NONE", "Mount Simulator"):
            await i.change(M, "FILTER_MOUNT_LIST", {device: True})
            await i.until(lambda: i.get(M, "FILTER_MOUNT_LIST", device) and i.state(M, "FILTER_MOUNT_LIST") == "Ok", 10, device)
            await asyncio.sleep(1)
        await i.change(M, "AGENT_MOUNT_EQUATORIAL_COORDINATES", {"RA": 5.27811, "DEC": 45.9985})
        await i.change(M, "AGENT_START_PROCESS", {"SLEW": True})
        await asyncio.sleep(2)
        await i.change(M, "AGENT_ABORT_PROCESS", {"ABORT": True})
        await asyncio.sleep(1)
        await i.change(M, "AGENT_START_PROCESS", {"PARK": True})
        await i.until(lambda: i.get(M, "MOUNT_PARK", "PARKED") and i.state(M, "MOUNT_PARK") == "Ok", 30, "the park")
        await asyncio.sleep(1)
        async with Indigo("record-2", log=second) as j:
            await j.until(lambda: j.get(M, "INFO"), 5, "the state")
            await asyncio.sleep(0.2)
    with open(os.path.join(HERE, "frames.txt"), "w") as f:
        for who, log in (("a", first), ("b", second)):
            for text in frames(log):
                f.write(f"{who} {text}\n")


asyncio.run(asyncio.wait_for(main(), 55))
