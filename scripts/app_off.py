#!/usr/bin/env python3
"""The button that switches the machine on the telescope off, with a finger, against the simulators. They have no such door (/off), so
the browser answers in its place, and the line is cut where the machine would go: nothing is switched off.

It must not be there without the door; it asks; the page counts and then says that the current may be cut; "Annulla" leaves everything as it
was; it says when the door does not answer, and when the mount still moves. That everything stands still first is the work of the telescope
itself (packaging/files/usr/lib/stargazer/off, packaging/test.sh)."""
import asyncio
import json

from app_browser import NETWORK, Phone
from app_walk import calm, line, search, up, FAR
from indigo import Indigo
from mount import M


async def title(b, words, seconds=8):
    await b.until(f"document.querySelector('#card h1')?.innerText === {json.dumps(words)}", seconds)


async def buttons(b):
    return await b.js("[...document.querySelectorAll('#page button')].map(e => e.innerText.trim())")


async def main():
    async with Indigo("off") as i, Phone(NETWORK) as b:
        await calm(i)
        await b.go(0)
        await b.press("Altro")
        assert "Spegni" not in await buttons(b), "a button without a door"
        print("no door, no button")

        # From here on the page finds a door: put before its own code runs.
        await b.call("Page.addScriptToEvaluateOnNewDocument", source="""(() => { const real = window.fetch; window.pressed = [];
            window.fetch = (url, o) => url !== '/off' ? real(url, o) : Promise.resolve(new Response(null, {status: o.method === 'HEAD' ? 204 : (window.pressed.push(1), window.gives || 204)})); })()""")
        await b.go()
        name = next(n for n, h in await up(b) if h > 30 and n in FAR)
        await search(b, name[:4].upper(), name)
        await b.vai()
        await i.until(lambda: i.state(M, "MOUNT_EQUATORIAL_COORDINATES") == "Busy", 5, "the departure")
        going = lambda: i.state(M, "MOUNT_EQUATORIAL_COORDINATES") == "Busy" or i.get(M, "MOUNT_TRACKING", "ON")  # or it has arrived, and follows

        await b.press("Altro")
        await b.press("Spegni", "#page")
        await title(b, "Spengo tutto?")
        await b.picture("app-71-off-asks")
        await b.press("Annulla")
        assert not await b.js("pressed.length") and going(), "leaving it on touched something"
        print("left on: nothing was touched")

        await b.js("window.gives = 502")
        await b.press("Altro")
        await b.press("Spegni", "#page")
        await b.press("Spegni", "#card")
        await b.until("document.querySelector('#card').innerText.includes('Non si è spento')", 12)
        print("a door that does not answer: said")

        await b.js("window.gives = 409")
        await b.press("Altro")
        await b.press("Spegni", "#page")
        await b.press("Spegni", "#card")
        await b.until("document.querySelector('#card').innerText.includes('si muove ancora')", 5)
        print("a mount that still moves: said")

        await b.js("window.gives = 204")
        await b.press("Altro")
        await b.press("Spegni", "#page")
        await b.press("Spegni", "#card")
        await title(b, "Si spegne")
        await b.picture("app-72-off-counts")
        line(b, False)
        await title(b, "Spento", 30)
        await b.picture("app-73-off")
        print("counted, then:", await b.words())
        assert await b.js("pressed.length") == 3
        line(b, True)
        await b.until("document.querySelector('#card h1')?.innerText !== 'Spento'", 10)
        print("on again: the page goes on by itself")
        print("good")


asyncio.run(main())
