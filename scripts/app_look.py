#!/usr/bin/env python3
"""Where he looks, in a phone-sized browser, against the simulators: the card that he closes.

usage: app_look.py [PART ...]     parts: shut   (all of them if none is given)

  shut    the small x takes the chosen object away, from the card and from the sky, also one that moves and is told anew each second
Pictures go to docs/screenshots/app-look-*.jpg.
"""
import asyncio
import sys

from app_browser import Phone
from app_walk import calm, search
from indigo import Indigo


async def shut(i, b):
    await calm(i)
    await b.go()
    empty = await b.js("document.querySelector('#card').innerText")
    for word, name in (("45", "Pleiadi"), ("LUNA", "Luna")):  # the second one moves: the sky says it again each second
        await search(b, word, name)
        await b.until("document.querySelector('#shut').checkVisibility()", 3)
        assert await b.worker("Boolean(core.selection)")
        if name == "Pleiadi":
            await asyncio.sleep(2)
            await b.picture("app-look-shut")
            x, y, w, h, right, top = await b.js("(() => { const r = document.querySelector('#shut').getBoundingClientRect(), c = document.querySelector('#card').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2, r.width, r.height, c.right - r.right, r.top - c.top]; })()")
            print(f"the x is {w:.0f} by {h:.0f} points, {right:.0f} and {top:.0f} from the corner of the card")
            assert w >= 56 and h >= 56 and right < 3 and top < 3
        await b.tap(x, y)
        await b.until("!document.querySelector('#shut').checkVisibility()", 2)
        await asyncio.sleep(2.5)  # nothing brings it back
        assert await b.js("document.querySelector('#card').innerText") == empty, await b.words()
        assert not await b.worker("Boolean(core.selection)"), "the ring stays in the sky"
        print(f"{name}: closed, and the card is the one of the beginning")


PARTS = {"shut": shut}


async def main():
    async with Indigo("look") as i:
        for part in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await PARTS[part](i, b)
                assert not b.errors, b.errors
            print(part, "good")


if __name__ == "__main__":
    asyncio.run(main())
