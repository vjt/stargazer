#!/usr/bin/env python3
"""Pictures of INDIGO's guider and imager pages while they work. The guider must be calibrated already (guide.py)."""
import asyncio

from guide import G, pick_star
from indigo import Indigo
from mount import STARS, slew_to
from pages import MEASURE, Browser
from sequence import I, start_sequence
from setup import setup


async def main():
    async with Indigo("live") as i, Browser() as b:
        await setup(i)
        await slew_to(i, *STARS["Capella"])
        await i.change(I, "AGENT_PROCESS_FEATURES", {"ENABLE_DITHERING": False})
        await pick_star(i)
        await i.change(G, "AGENT_START_PROCESS", {"GUIDING": True})
        await i.until(lambda: i.get(G, "AGENT_GUIDER_STATS", "PHASE") == 0, 30, "the guiding")
        await start_sequence(i, 20, 5)
        try:
            for page in ("guider", "imager"):
                await b.open(page)
                await asyncio.sleep(25)
                await b.picture(page + "-working")
                print(page, "canvases and pictures:", await b.js(
                    "[...document.querySelectorAll('canvas, img, svg')].map(e => [e.tagName, e.id, Math.round(e.getBoundingClientRect().top + scrollY), Math.round(e.getBoundingClientRect().width)]).filter(e => e[3] > 100)"),
                    "height", (await b.js(MEASURE))["height"])
                await b.js("scrollTo({top: 1e6, behavior: 'instant'})")
                await asyncio.sleep(1)
                await b.picture(page + "-working-bottom")
        finally:
            for agent in (I, G):
                await i.change(agent, "AGENT_ABORT_PROCESS", {"ABORT": True})
            await i.quiet(1, 3)


asyncio.run(main())
