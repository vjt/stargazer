#!/usr/bin/env python3
"""Our app and the keeper, with a finger on a phone-sized browser. Needs docker: it kills the keeper and starts it again, at the end INDIGO too.

usage: PROJECT=stargazer app_keeper.py [PART ...]     (all of them if none is given)

  two    another phone commands: the page says so, may only look and stop, takes over, and loses it again with a finger on an arrow
  way    a goto whose way is too low: the card names a place to choose first, and from there it goes
  half   a parking that ends half way, under the lowest height: what the page says, and that its advice works
  sinks  the page says when it will be stopped, and afterwards that it was
  dead   the keeper is killed while the telescope goes somewhere: what the page says, the arrows, STOP, and the way back
Pictures go to docs/screenshots/app-keeper-*.jpg.
"""
import asyncio
import json
import sys
import time

from app_browser import Phone as Page
from app_walk import calm, search, state
from indigo import Indigo
from keeper import K, Phone, docker
from mount import M, far

BAND = "(document.querySelector('#other').hidden ? '' : document.querySelector('#other p').innerText)"
ALARM = "(document.querySelector('#alarm').hidden ? '' : document.querySelector('#alarm').innerText)"
BUTTONS = "[...document.querySelectorAll('#acts button')].map(e => e.innerText)"
FAMOUS = "Pleiadi", "PLEIA"


def busy(i):
    return i.state(M, "AGENT_START_PROCESS") == "Busy"


def follows(i):
    return i.get(M, "MOUNT_TRACKING", "ON")


async def up_there(i, b, ra=None, dec=60.0):
    """Out of the park, high in the sky, with nothing chosen."""
    await i.change(K, "COMMAND", {"TAKE": True})  # a phone keeps it when it goes, also the one of a test before this
    await i.change(K, "LIMITS", {"LOWEST": 15.0})
    await calm(i)
    await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
    await i.until(lambda: i.get(M, "MOUNT_PARK", "UNPARKED") and i.state(M, "MOUNT_PARK") == "Ok", 5, "the way out of the park")
    await tell(i, i.get(M, "MOUNT_LST_TIME", "TIME") - 1 if ra is None else ra, dec)
    await b.go()
    await b.until("['Fermo', 'Segue le stelle'].includes(document.querySelector('#state').innerText)", 10)


async def tell(i, ra, dec):
    """The mount is told that it looks there: nothing moves."""
    await i.change(M, "AGENT_MOUNT_EQUATORIAL_COORDINATES", {"RA": ra % 24, "DEC": dec})
    await i.change(M, "AGENT_START_PROCESS", {"SYNC": True})
    await i.until(lambda: abs(i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC") - dec) < 0.01 and not busy(i), 5, "the sync")


async def finger(b, way, down=True):
    x, y = await b.js(f"(() => {{ const r = document.querySelector('.pad .{way}').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
    await b.call("Input.dispatchTouchEvent", type="touchStart" if down else "touchEnd", touchPoints=[{"x": x, "y": y}] if down else [])


async def two(i, b):
    await up_there(i, b)
    async with Phone("second") as p:
        await p.change(K, "COMMAND", {"TAKE": True})
        await b.until(f"{BAND} === 'Comanda un altro telefono'", 2)
        await search(b, FAMOUS[1], FAMOUS[0])
        await b.picture("app-keeper-other")
        await b.press("Vai", "#acts")
        await b.until("document.querySelector('#words .loud')?.innerText.includes('comanda un altro telefono')", 3)
        print("another one commands, and he presses Vai:", await b.words())
        assert not busy(i)
        await far(p)
        await state(b, "Si muove", 3)
        await b.press("STOP", "nav")
        await i.until(lambda: not busy(i) and not follows(i), 2, "the STOP of the one that only looks")
        await b.until("!document.querySelector('#stop').classList.contains('sent')", 2)
        print("STOP is his too")
        await b.press("Comanda tu", "#other")
        await b.until(f"{BAND} === ''", 2)
        await b.press("Altro")
        await b.press("Sposta", "#page")
        await finger(b, "west")
        await i.until(lambda: i.get(M, "MOUNT_MOTION_RA", "WEST"), 2, "the arrow")
        start = time.monotonic()
        await p.change(K, "COMMAND", {"TAKE": True})
        await i.until(lambda: not i.get(M, "MOUNT_MOTION_RA", "WEST"), 2, "the end of the movement")
        print(f"taken over with a finger on an arrow: it ends after {(time.monotonic() - start) * 1000:.0f} ms")
        await b.until(f"{BAND} === 'Comanda un altro telefono'", 2)
        await b.picture("app-keeper-lost")
        await finger(b, "west", False)
        await b.press("Chiudi", "nav")
        await b.press("Altro")
        assert "altro telefono" in await b.js("document.querySelector('#sheet').innerText"), "the menu does not say who ended it"
    await i.change(K, "COMMAND", {"TAKE": True})


# Among all pairs of known things: from here to there both ends are good, the way is not, and there is a place to go first.
PAIR = """(async () => {
  const { refusal, way, via } = await import('./guard.js'), now = new Date(), here = [{ lat: %s, lon: %s }, now, 15];
  const all = (await (await fetch('sky/catalog.json')).json()).map(([names, , ra, dec]) => ({ name: names[0], ra, dec })).filter(o => !refusal(o, ...here));
  const known = [...document.querySelectorAll('.list button span:first-child')].map(e => e.firstChild.textContent);
  for (const to of all.filter(o => known.includes(o.name))) for (const from of all.slice(0, 200)) if (way(from, to, '%s', ...here)?.way) return { from, to };
})()"""


async def way(i, b):
    await up_there(i, b)
    await b.press("Cerca")
    pair = await b.js(PAIR % (*(i.get(M, "GEOGRAPHIC_COORDINATES", n) for n in ("LATITUDE", "LONGITUDE")), "EAST" if i.get(M, "MOUNT_SIDE_OF_PIER", "EAST") else "WEST"))
    assert pair, "no such pair now"
    await tell(i, pair["from"]["ra"], pair["from"]["dec"])
    await asyncio.sleep(1)
    await b.press(pair["to"]["name"], "#page")
    print(f"from {pair['from']['name']} to {pair['to']['name']}:", await b.words())
    await b.until("document.querySelector('#words').innerText.includes('Per strada')", 3)
    acts = await b.js(BUTTONS)
    assert "Vai" not in acts and f"Prima vai su {acts[0]}: da lì si può." in await b.words(), acts
    await b.picture("app-keeper-way")
    await b.press(acts[0], "#acts")
    await asyncio.sleep(1)
    assert not busy(i), "it went by itself"
    for name in (acts[0], pair["to"]["name"]):
        await search(b, "", name) if name != acts[0] else None
        await b.press("Vai", "#acts")
        await i.until(lambda: busy(i), 3, "the goto")
        await i.until(lambda: not busy(i), 40, "its end")
        # The simulated mount takes its own way, not the one of the StarGO: the watch may end it (scripts/keeper.py).
        print(f"  Vai, {name}: {await b.words()}")


async def half(i, b):
    await up_there(i, b)
    await i.change(K, "LIMITS", {"LOWEST": 60.0})  # above the pole, where it parks
    await b.press("Altro")
    await b.until("document.querySelector('#sheet').innerText.includes('60°')", 3)
    await b.press("Parcheggia", "#page")
    await b.press("Sì, parcheggia", "#acts")
    await b.until(f"{ALARM}.includes('Fermo a metà strada')", 20)
    print("under the lowest height on its way to the park:", await b.words())
    assert not busy(i) and not follows(i) and not i.get(M, "MOUNT_PARK", "PARKED") or i.state(M, "MOUNT_PARK") != "Ok"
    await b.picture("app-keeper-half")
    await b.press("Altro")
    while i.get(K, "LIMITS", "LOWEST") > 25:
        await b.press("−", "#page")
    await b.until("document.querySelector('#sheet').innerText.includes('25°')", 3)
    await b.press("Parcheggia", "#page")
    await b.press("Sì, parcheggia", "#acts")
    await state(b, "Parcheggiato", 30)
    await b.until(f"{ALARM} === ''", 2)
    print("as it was told: a lower lowest height, and it parks")
    await i.change(K, "LIMITS", {"LOWEST": 15.0})


async def sinks(i, b):
    await up_there(i, b, dec=45.0)
    p = Phone("scripts")
    async with p:
        await p.arrive(4, 45)
        await p.change(K, "LIMITS", {"LOWEST": p.height() - 0.12})
        await b.until(f"{ALARM}.includes('si ferma da solo')", 5)
        print("before:", await b.js(ALARM))
        await b.picture("app-keeper-sinks")
        await p.until(lambda: not follows(p), 90, "the end of the following")
        await b.until(f"{ALARM}.includes('non segue più')", 3)
        print("after:", await b.js(ALARM))
        await b.picture("app-keeper-sunk")
        await p.change(K, "LIMITS", {"LOWEST": 15.0})


async def dead(i, b):
    await up_there(i, b)
    await far(i)
    await state(b, "Si muove", 3)
    start = time.monotonic()
    docker("kill", "keeper")
    try:
        await b.until(f"{BAND}.includes('manca chi sorveglia')", 10)
        print(f"the keeper is dead: said after {time.monotonic() - start:.1f} s")
        async with Indigo("eyes") as e:
            await e.quiet()
            await e.until(lambda: not busy(e), 5, "the end of the goto")
            print(f"  and the goto has ended after {time.monotonic() - start:.1f} s")
            await search(b, FAMOUS[1], FAMOUS[0])
            assert "Vai" not in await b.js(BUTTONS), await b.js(BUTTONS)
            await b.picture("app-keeper-dead")
            await b.press("Altro")
            assert "Parcheggia" not in await b.js("[...document.querySelectorAll('#sheet button')].map(e => e.innerText)")
            await b.press("Sposta", "#page")
            await finger(b, "north")
            await e.until(lambda: e.get(M, "MOUNT_MOTION_DEC", "NORTH"), 2, "the arrow")
            await b.press("STOP", "nav")
            await e.until(lambda: not e.get(M, "MOUNT_MOTION_DEC", "NORTH"), 2, "the STOP")
            await b.until("!document.querySelector('#stop').classList.contains('sent')", 2)
            print("  the arrows and STOP work, Vai and the parking are not there")
    finally:
        docker("start", "keeper")
    start = time.monotonic()
    await b.until(f"{BAND} === ''", 10)
    print(f"  it is there again: the page knows after {time.monotonic() - start:.1f} s")


PARTS = {"two": two, "way": way, "half": half, "sinks": sinks, "dead": dead}


async def main():
    for name in sys.argv[1:] or PARTS:
        async with Indigo("app-keeper") as i, Page() as b:
            await PARTS[name](i, b)
            errors = [e for e in b.errors if "502" not in e and "WebSocket" not in e]  # of the gate, while nobody is behind it
            assert not errors, errors
        print(f"== {name}: good\n", flush=True)
    # tell() did not say the truth. The simulated mount adds all of it up and forgets it only when INDIGO starts again: until then the
    # simulated cameras look somewhere else, at the pole for instance, where no pulse moves a star and no calibration ends.
    docker("restart", "indigo")


if __name__ == "__main__":
    asyncio.run(main())
