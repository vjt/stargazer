#!/usr/bin/env python3
"""Uses INDIGO's own pages as a finger does, and looks at INDIGO to see what happened.

Needs the browser image, see pages.py.
"""
import asyncio
import time

from guide import G
from indigo import Indigo, Timeout
from mount import M, STARS, goto, slew_to
from pages import Browser
from sequence import I
from setup import setup

BUTTONS = "[...document.querySelectorAll('button')].filter(e => e.getBoundingClientRect().width)"
# the button after which the row of the arrows begins
ARROW = f"{BUTTONS}[{BUTTONS}.findIndex(e => e.id == 'goto_button') + 6 + %d]"


async def main():
    async with Browser() as b, Indigo("fingers") as i:
        await setup(i)
        dec = lambda: i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")
        ra = lambda: i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA")

        def held_now():
            return [n for p in ("MOUNT_MOTION_RA", "MOUNT_MOTION_DEC") for n, v in i.get(M, p)["items"].items() if v["value"]]

        await slew_to(i, STARS["Capella"][0], 20.0)
        await b.open("mount")
        # an object by name: the field with the magnifying glass is the third one
        print("fields:", await b.js("[...document.querySelectorAll('input')].map(e => [e.type, e.value])"))
        at = await b.tap_on("[...document.querySelectorAll('input')].find(e => e.type == 'text' && !e.value)")
        await b.call("Input.insertText", text="Vega")
        await b.js("document.activeElement.dispatchEvent(new Event('change', {bubbles: true}))")
        await asyncio.sleep(1.5)
        await b.picture("mount-search")
        print("after typing Vega:", await b.js("[...document.querySelectorAll('input')].map(e => e.value)"),
              "; list:", await b.js("[...document.querySelectorAll('.dropdown-menu.show, datalist, .list-group')].map(e => e.innerText.slice(0, 200))"))

        await goto(i, STARS["Capella"][0], 85.0)
        await asyncio.sleep(1)
        await b.js("scrollTo({top: 0, behavior: 'instant'})")
        await b.picture("mount-slewing")
        await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 60, "the end of the slew")

        # The page draws its sky map again at every position that arrives. Is that what keeps the finger waiting?
        stop = f"{BUTTONS}[{BUTTONS}.findIndex(e => e.id == 'goto_button') + 5]"
        await b.call("Network.enable")
        for case, blocked in (("with the map", []), ("without the map", ["*celestial.min.js"])):
            await b.call("Network.setBlockedURLs", urls=blocked)
            await slew_to(i, STARS["Capella"][0], -60.0)
            await b.open("mount")
            await goto(i, STARS["Capella"][0], 85.0)  # from another client, so that the page has something to stop
            waits = []
            for _ in range(4):
                asked = time.monotonic()
                await b.js("1")
                waits.append(round(time.monotonic() - asked, 1))
                await asyncio.sleep(0.3)
            touched, a = time.monotonic(), dec()
            at = await b.tap_on(stop)
            await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 60, "the end of the slew")
            stopped = i.state(M, "AGENT_START_PROCESS") == "Alert"
            print(f"STOP ({at['w']:.0f} x {at['h']:.0f} points) during a slew, {case}: the page is busy for {waits} s; finger down at DEC {a:.0f}, "
                  f"{'the mount stops' if stopped else 'missed, the slew ended by itself'} {time.monotonic() - touched - 0.3:.1f} s later at DEC {dec():.0f}")
        await b.call("Network.setBlockedURLs", urls=[])
        await b.open("mount")

        await i.change(M, "MOUNT_SLEW_RATE", {"FIND": True})
        await asyncio.sleep(0.5)
        await b.js("""window.L = []; const send = WebSocket.prototype.send;
            WebSocket.prototype.send = function (m) { L.push('sent ' + m); return send.call(this, m); };
            for (const t of ['pointerdown', 'pointerup', 'pointercancel']) document.addEventListener(t, e => L.push(t + ' on ' + e.target.tagName + ' ' + e.target.className + ' "' + e.target.innerText.slice(0, 40) + '"'), true)""")
        for k, name in [*enumerate(("left", "right", "up", "down"))] * 2:
            a = ra(), dec()
            began = asyncio.create_task(i.until(lambda: held_now(), 5, "a movement"))
            asked = time.monotonic()
            held = asyncio.create_task(b.tap_on(ARROW % k, hold=2))
            try:
                await began
                what = f"{held_now()} after {time.monotonic() - asked - 0.3:.1f} s"
            except Timeout:
                what = "NOTHING MOVES"
            await held
            await asyncio.sleep(1)
            print(f"arrow {name} held for 2 s: {what}, after the release {held_now()}, RA {ra() - a[0]:+.4f} h, DEC {dec() - a[1]:+.3f}")
            seen = await b.js("L.splice(0)")
            if what == "NOTHING MOVES":
                print("  what the page saw and sent:", seen)

        await slew_to(i, *STARS["Capella"])
        await b.js("scrollTo({top: 1e6, behavior: 'instant'})")
        await asyncio.sleep(1)
        await b.picture("mount-map")

        await b.open("guider")
        print("guider buttons:", await b.js(f"{BUTTONS}.length"))
        await i.change(G, "CCD_PREVIEW", {"ENABLED": True})
        at = await b.tap_on(f"{BUTTONS}.filter(e => e.className.includes('btn-svg'))[0]")
        await i.until(lambda: i.state(G, "AGENT_START_PROCESS") == "Busy", 5, "a guide picture by a finger")
        await i.until(lambda: i.state(G, "AGENT_START_PROCESS") != "Busy", 10, "its end")
        await asyncio.sleep(1)
        await b.js("scrollTo({top: 1e6, behavior: 'instant'})")
        await asyncio.sleep(1)
        await b.picture("guider-picture")

        await b.open("ctrl")
        await b.tap_on("document.querySelectorAll('button')[1]")
        await asyncio.sleep(1)
        await b.picture("ctrl-open")
        await b.open("mng")
        await b.tap_on("document.querySelector('.navbar-toggler')")
        await asyncio.sleep(1)
        await b.picture("mng-menu")
        print("page errors:", b.errors)


asyncio.run(main())
