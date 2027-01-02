#!/usr/bin/env python3
"""Puts the simulators in the hands of the agents, as an evening would start:
devices chosen, agents related to each other, site at 45 N, where it is midnight.
It can run again at any time. Our app will have to do the same.
"""
import asyncio
import json
import time

from indigo import Indigo

# Where it is midnight now: the tests go to fixed places in the sky, and at any other hour the Sun may be near one of them, or on the way.
SITE = {"LATITUDE": 45.0, "LONGITUDE": float((180 - round(time.time() / 240)) % 360 - 180), "ELEVATION": 100.0}
CHOICES = [
    ("Mount Agent", "FILTER_MOUNT_LIST", "Mount Simulator"),
    ("Imager Agent", "FILTER_CCD_LIST", "CCD Imager Simulator"),  # before the guider: a camera belongs to one agent at a time
    ("Guider Agent", "FILTER_CCD_LIST", "CCD Guider Simulator"),
    ("Guider Agent", "FILTER_GUIDER_LIST", "CCD Guider Simulator (guider)"),
]


def sidereal():
    """Of the site, in hours."""
    return (18.697374558 + 24.06570982441908 * (time.time() / 86400 - 10957.5) + SITE["LONGITUDE"] / 15) % 24


async def setup(i):
    await i.quiet()
    if i.state("Keeper", "LIMITS"):
        await i.change("Keeper", "COMMAND", {"TAKE": True})  # the phone of a test before this one keeps it, and the telescope keeps the lowest height
        await i.change("Keeper", "LIMITS", {"LOWEST": 15.0})
        for alert in json.loads(i.get("Keeper", "ALERTS", "LIST")):  # app_keeper.py lets INDIGO fall; the page says so over the sky until somebody has read it
            await i.change("Keeper", "READ", {"ID": alert["id"]})
    for agent, name, device in CHOICES:
        if not i.get(agent, name, device):
            await i.change(agent, name, {device: True})
            await i.until(lambda: i.get(agent, name, device) and i.state(agent, name) == "Ok", 20, device)
    await i.change("Mount Agent", "FILTER_RELATED_AGENT_LIST", {"Guider Agent": True, "Imager Agent": True})
    await i.change("Imager Agent", "FILTER_RELATED_AGENT_LIST", {"Mount Agent": True, "Guider Agent": True})
    await i.change("Mount Agent", "GEOGRAPHIC_COORDINATES", SITE)
    await i.until(lambda: i.get("Mount Agent", "MOUNT_GEOGRAPHIC_COORDINATES", "LATITUDE") == SITE["LATITUDE"] and
                  abs((i.get("Mount Agent", "MOUNT_LST_TIME", "TIME") - sidereal() + 12) % 24 - 12) < 0.01, 10, "the site to reach the mount, and its sidereal time")


async def main():
    async with Indigo("setup") as i:
        await setup(i)
        for agent, name, device in CHOICES:
            print(f"{agent:13} {device:30} {i.state(agent, name)}")
        for _, device, _, state, text in i.messages:
            print(f"message: {device}: {state}: {text}")


if __name__ == "__main__":
    asyncio.run(main())
