#!/usr/bin/env python3
"""Guides and takes pictures for a long time, and watches INDIGO's memory. usage: long.py MINUTES

The guider must be calibrated already (guide.py).
"""
import asyncio
import subprocess
import sys
import time

from guide import G, pick_star
from indigo import Indigo, told
from mount import STARS, slew_to
from sequence import I, start_sequence
from setup import setup


def memory():
    """Resident memory of INDIGO's worker in MB, read from this host."""
    for line in subprocess.check_output(["docker", "top", told("PROJECT") + "-indigo-1", "-eo", "pid,rss,comm"], text=True).splitlines():
        if "indigo_worker" in line:
            return int(line.split()[1]) / 1024


async def main():
    minutes = float(sys.argv[1])
    async with Indigo("long") as i:
        await setup(i)
        await slew_to(i, *STARS["Capella"])
        for agent in (G, I):
            await i.change(agent, "CCD_PREVIEW", {"ENABLED": True})
        await pick_star(i)
        await i.change(G, "AGENT_START_PROCESS", {"GUIDING": True})
        await i.until(lambda: i.get(G, "AGENT_GUIDER_STATS", "PHASE") == 0, 30, "the guiding")
        await start_sequence(i, int(minutes * 60 / 5) + 20, 5)
        begun = time.monotonic()
        try:
            while time.monotonic() - begun < minutes * 60:
                print(f"{(time.monotonic() - begun) / 60:5.1f} min: {memory():6.1f} MB, picture {i.get(I, 'AGENT_IMAGER_STATS', 'FRAME'):.0f}, "
                      f"guide frame {i.get(G, 'AGENT_GUIDER_STATS', 'FRAME'):.0f}, error {i.get(G, 'AGENT_GUIDER_STATS', 'RMSE_RA_S'):.2f}/"
                      f"{i.get(G, 'AGENT_GUIDER_STATS', 'RMSE_DEC_S'):.2f} arcsec", flush=True)
                await asyncio.sleep(60)
        finally:
            for agent in (I, G):
                await i.change(agent, "AGENT_ABORT_PROCESS", {"ABORT": True})
            await i.quiet(1, 5)


asyncio.run(main())
