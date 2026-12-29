#!/usr/bin/env python3
"""Puts the simulators in the hands of the agents, as an evening would start:
devices chosen, agents related to each other, site at 45 N 10 E.
It can run again at any time. Our app will have to do the same.
"""
import asyncio

from indigo import Indigo

SITE = {"LATITUDE": 45.0, "LONGITUDE": 10.0, "ELEVATION": 100.0}
CHOICES = [
    ("Mount Agent", "FILTER_MOUNT_LIST", "Mount Simulator"),
    ("Imager Agent", "FILTER_CCD_LIST", "CCD Imager Simulator"),  # before the guider: a camera belongs to one agent at a time
    ("Guider Agent", "FILTER_CCD_LIST", "CCD Guider Simulator"),
    ("Guider Agent", "FILTER_GUIDER_LIST", "CCD Guider Simulator (guider)"),
]


async def setup(i):
    await i.quiet()
    if i.state("Keeper", "LIMITS"):
        await i.change("Keeper", "COMMAND", {"TAKE": True})  # the phone of a test before this one keeps it
    for agent, name, device in CHOICES:
        if not i.get(agent, name, device):
            await i.change(agent, name, {device: True})
            await i.until(lambda: i.get(agent, name, device) and i.state(agent, name) == "Ok", 20, device)
    await i.change("Mount Agent", "FILTER_RELATED_AGENT_LIST", {"Guider Agent": True, "Imager Agent": True})
    await i.change("Imager Agent", "FILTER_RELATED_AGENT_LIST", {"Mount Agent": True, "Guider Agent": True})
    await i.change("Mount Agent", "GEOGRAPHIC_COORDINATES", SITE)
    await i.until(lambda: i.get("Mount Agent", "MOUNT_GEOGRAPHIC_COORDINATES", "LATITUDE") == SITE["LATITUDE"],
                  10, "the site to reach the mount")


async def main():
    async with Indigo("setup") as i:
        await setup(i)
        for agent, name, device in CHOICES:
            print(f"{agent:13} {device:30} {i.state(agent, name)}")
        for _, device, _, state, text in i.messages:
            print(f"message: {device}: {state}: {text}")


if __name__ == "__main__":
    asyncio.run(main())
