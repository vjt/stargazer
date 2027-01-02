#!/usr/bin/env python3
"""Where he looks, in a phone-sized browser, against the simulators: the card that he closes, the sky that stands still, and the words that say where that is.

usage: app_look.py [PART ...]     parts: shut, hold, where   (all of them if none is given)

  shut    the small x takes the chosen object away, from the card and from the sky, also one that moves and is told anew each second
  hold    the clock of the sky is put forward by seconds and hours: what he looks at stays where it is on the screen, and so does a chosen Moon among its stars
  where   the size of the view and its middle, in the words on the page, against the engine: the middle only when it is not the telescope's
Pictures go to docs/screenshots/app-look-*.jpg.
"""
import asyncio
import json
import re
import sys

from app_browser import Phone
from app_walk import calm, search
from indigo import Indigo

# In the sky's thread: how far something has moved on the screen since it was noted, in points of the screen; and a clock that can be put forward.
# A place is hours and degrees, or the name of an object as the engine knows it.
HELP = """(() => {
  const now = Date.now; globalThis.ahead = 0; Date.now = () => now() + ahead;
  const at = what => { stel._observer_update(core.observer.v, true); const v = typeof what === 'string' ? stel.getObj('NAME ' + what).getInfo('radec').slice(0, 3) : vector(what), far = Math.hypot(...v.slice(0, 3));
    return stel.convertFrame(core.observer, 'ICRF', 'VIEW', [...v.slice(0, 3).map(x => x / far), 0]).slice(0, 3); };
  let noted;
  globalThis.note = what => { noted = at(what); return 0; };
  globalThis.moved = what => 2 * Math.asin(Math.hypot(...at(what).map((x, n) => x - noted[n])) / 2) / core.fov * size.width;
  globalThis.looksAt = () => { const [ra, dec] = stel.c2s(stel.convertFrame(core.observer, 'OBSERVED', 'ASTROM', stel.s2c(core.observer.yaw, core.observer.pitch))); return { ra: stel.anp(ra) / H, dec: dec / D }; };
  globalThis.later = (seconds, times) => { for (let n = 0; n < times; n++) { ahead += seconds * 1000; tick(); } };
  return 0;
})()"""


async def finger(b, kind, *at):
    await b.call("Input.dispatchTouchEvent", type=kind, touchPoints=[{"x": x, "y": y} for x, y in at])


async def drag(b, x, y, leave=True):
    await finger(b, "touchStart", (200, 250))
    for n in range(1, 11):
        await finger(b, "touchMove", (200 + x * n / 10, 250 + y * n / 10))
        await asyncio.sleep(0.03)
    if leave:
        await asyncio.sleep(0.2)
        await finger(b, "touchEnd")


async def shut(i, b):
    await calm(i)
    await b.go()
    await b.until("document.querySelector('#card').innerText.includes('Togli dal parcheggio')", 5)  # the sky can be there before the telescope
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


async def hold(i, b):
    await calm(i)
    await b.go()
    await b.worker(HELP)
    told = lambda what: b.worker(f"moved({json.dumps(what)})")
    async def still(words, what, seconds, times, most=1.0, also=None):
        await b.worker(f"note({json.dumps(what)})")
        await b.worker(f"later({seconds}, {times})")
        far = await told(what)
        print(f"{words}, {seconds * times / 60:.0f} minutes later: {far:.2f} points away")
        assert far < most, f"{words}: the sky slides"

    # Nothing chosen: what is in the middle stays there. The sky turns by 15 seconds of arc a second, 1.6 points in a view of one degree.
    await drag(b, -150, -60)
    await b.until("!document.querySelector('#center').hidden", 3)
    for fov in (75, 1):
        await b.worker(f"core.fov = {fov} * D, draw(), 0")
        await still(f"a view of {fov} degrees, nothing chosen", await b.worker("looksAt()"), 1, 600)
    # A star, and then he drags: it stays where he has put it.
    await search(b, "RIGEL", "Rigel")
    await asyncio.sleep(1.5)
    await b.worker("core.fov = D, draw(), 0")
    star = await b.worker("(({ ra, dec }) => ({ ra, dec }))(describe(core.selection))")
    await still("Rigel in the middle", star, 1, 600)
    await drag(b, 90, 40)
    await asyncio.sleep(0.3)
    await still("Rigel, dragged aside", star, 1, 60)
    # The Moon goes its own way among the stars, its own width in an hour.
    await b.worker("tellPlanets()")  # the page learns once a minute where they are, and here the clock has jumped
    await search(b, "LUNA", "Luna")
    await asyncio.sleep(1.5)
    await b.worker("core.fov = D, draw(), 0")
    behind = await b.worker("looksAt()")
    await still("the Moon", "Moon", 5, 720, most=2)
    print(f"  and the stars behind it: {await told(behind):.0f} points")
    # A finger holds the sky: the clock waits, and what is under the finger does not slide away.
    await b.js("document.querySelector('#shut').click()")  # the Moon would take the view along
    await drag(b, 60, 20, leave=False)
    held = await b.worker("looksAt()")
    await still("under a finger that rests", held, 60, 1)
    await finger(b, "touchEnd")
    await asyncio.sleep(0.3)
    await still("and when it has gone", held, 60, 1)
    # Back at the telescope, which stands still: the stars go by.
    await b.press("Telescopio")
    await asyncio.sleep(1.5)
    await b.worker("core.fov = 20 * D, draw(), 0")
    off = await b.worker("(later(60, 10), draw(), Math.hypot(...stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', vector(telescope)).slice(0, 3).map((x, n) => x - stel.s2c(core.observer.yaw, core.observer.pitch)[n])) / D)")
    print(f"back at the telescope: {off:.3f} degrees from it after ten minutes")
    assert off < 0.01


async def where(i, b):
    await calm(i)
    await b.go()
    await b.worker(HELP)
    words = lambda: b.js("document.querySelector('#view').innerText")
    await b.until("document.querySelector('#view').innerText === 'Campo 75°'", 3)  # it is the telescope's middle: the line at the top has it
    await drag(b, -150, -60)
    await b.until("document.querySelector('#view').innerText.includes('Centro')", 2)
    await b.worker("core.fov = 1.2 * D, wake(1000), 0")
    await b.until("document.querySelector('#view').innerText.includes('Campo 1,2°')", 2)
    said, true = await words(), await b.worker("looksAt()")
    h, m, sign, d, n = re.search(r"Centro (\d+)h (\d+)m, ([+−])(\d+)° (\d+)′", said).groups()
    ra, dec = int(h) + int(m) / 60, (int(d) + int(n) / 60) * (1 if sign == "+" else -1)
    print("the page says:", said.replace("\n", " / "), "- the engine:", true)
    assert abs((ra - true["ra"] + 12) % 24 - 12) <= 0.51 / 60 and abs(dec - true["dec"]) <= 0.51 / 60
    # A view that moves tells it a few times a second, one that stands still not at all.
    count = "globalThis.told = 0; const tells = postMessage; postMessage = m => { told += 'view' in m; tells(m); }; 0"
    await b.worker(count)
    await asyncio.sleep(3)
    assert await b.worker("told") == 0, "it says the same again"
    await finger(b, "touchStart", (200, 250))
    for n in range(40):
        await finger(b, "touchMove", (200 + n * 2, 250))
        await asyncio.sleep(0.05)
    await finger(b, "touchEnd")
    often = await b.worker("told")
    print(f"while he drags for two seconds and more: told {often} times")
    assert 2 <= often <= 25
    small = await b.js("parseFloat(getComputedStyle(document.querySelector('#view')).fontSize)")
    assert small <= 15
    await search(b, "45", "Pleiadi")
    await asyncio.sleep(3)
    await b.picture("app-look-where")
    await b.press("Telescopio")
    await b.until("!document.querySelector('#view').innerText.includes('Centro')", 3)
    print("back at the telescope:", await words())


PARTS = {"shut": shut, "hold": hold, "where": where}


async def main():
    async with Indigo("look") as i:
        for part in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await PARTS[part](i, b)
                assert not b.errors, b.errors
            print(part, "good")


if __name__ == "__main__":
    asyncio.run(main())
