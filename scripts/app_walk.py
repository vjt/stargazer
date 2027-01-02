#!/usr/bin/env python3
"""The whole evening in a phone-sized browser, against the simulators, with a finger and nothing else.

usage: app_walk.py [PART ...]     parts: way, park, hand, align, here, truth, follow, refuse, steady, night, stays   (all of them if none is given)

  way     say where we are, connect, choose by name, go, STOP half way, go again, arrive, choose with a tap, park
  park    in and out of the park: each asks once, no is no, and out of it the mount counts again from the pole
  hand    the arrows: a movement ends with the finger, with the page, with a phone that sleeps, with the line, with STOP
  align   the star is in the middle: said on the page, after one question
  here    the same with a button of the controller, at once
  truth   the line drops, the phone sleeps, the page is loaded again, another client moves the telescope, the clock is wrong
  follow  STOP while it follows the stars, go again; the sky dragged away comes back to the telescope in one movement
  refuse  under the horizon, near the Sun, no GPS
  steady  what the card says of a planet, whose place changes a little each second, does not come and go
  night   no point of the page is anything but red on black, from the first moment; every button is big enough
  stays   a page that he has moved stays there when a button on it changes something; another page, and another word, begin at the top
Pictures go to docs/screenshots/app-*.jpg. Each part ends with "good" or stops with what the page said.
"""
import asyncio
import base64
import io
import json
import math
import subprocess
import sys
import time

from PIL import Image

from app_browser import NAME, NETWORK, SITE as ORIGIN, URL, Phone
from indigo import Indigo, Timeout
from mount import M, far
from setup import SITE, setup


FAR = ("Pleiadi", "Presepe", "Nebulosa di Orione", "Galassia di Andromeda", "Ammasso di Ercole", "Nebulosa Anello", "Nebulosa Laguna")


async def calm(i):
    """Everything connected, no guiding and no pictures, the mount parked, the site of the tests."""
    await setup(i)
    for agent in ("Guider Agent", "Imager Agent"):
        if i.state(agent, "AGENT_START_PROCESS") == "Busy":
            await i.change(agent, "AGENT_ABORT_PROCESS", {"ABORT": True})
            await i.until(lambda: i.state(agent, "AGENT_START_PROCESS") != "Busy", 10, f"{agent} to end")
    await i.until(lambda: not i.get(M, "ABORT_RELATED_PROCESS", "GUIDER"), 5, "the mount to know that nobody guides")  # docs/findings.md: else it spoils the next guiding
    if not i.get(M, "MOUNT_PARK", "PARKED") or i.state(M, "MOUNT_PARK") != "Ok":
        await i.change(M, "AGENT_START_PROCESS", {"PARK": True})
        await i.until(lambda: i.get(M, "MOUNT_PARK", "PARKED") and i.state(M, "MOUNT_PARK") == "Ok", 40, "the park")
    await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 10, "the agent to be free")  # until then it drops orders


async def left(b):
    return await b.js("document.querySelector('.big')?.innerText")


async def search(b, word, name):
    await b.press("Cerca")
    for k in word:
        await b.press(k, "#page")
    await b.press(name, "#page")
    await b.until(f"document.querySelector('#card h1')?.innerText === {name!r}", 3)


async def up(b):
    """The app's own list of what is worth a look now: [[name, height], ...]"""
    await b.press("Cerca")
    await b.until("document.querySelector('.typed.empty')", 2)  # until the next frame the page still has what was searched before
    names = await b.js("[...document.querySelectorAll('.list button')].map(e => [e.innerText.split('\\n')[0], parseInt(e.querySelector('.up').innerText) || 0])")
    await b.shut()
    return names


async def way(i, b):
    await calm(i)
    await i.change(M, "FILTER_MOUNT_LIST", {"NONE": True})
    await i.until(lambda: i.get(M, "FILTER_MOUNT_LIST", "NONE") and not i.get(M, "MOUNT_PARK"), 10, "the mount to leave")
    await i.change(M, "GEOGRAPHIC_COORDINATES", {"LATITUDE": 0.0, "LONGITUDE": 0.0, "ELEVATION": 0.0})
    await i.until(lambda: i.get(M, "GEOGRAPHIC_COORDINATES", "LATITUDE") == 0, 10, "the site to go")
    await b.whole("Browser.grantPermissions", permissions=["geolocation"], origin=ORIGIN)
    await b.call("Emulation.setGeolocationOverride", latitude=SITE["LATITUDE"], longitude=SITE["LONGITUDE"], accuracy=10)
    await b.go()
    await b.until("document.querySelector('#acts button')", 5)
    print("before the mount:", await b.words())
    await b.picture("app-1-where")
    await b.press("Usa il GPS")
    await b.until("document.querySelector('#card h1').innerText === 'Montatura scollegata'", 10)
    print("the place is known:", await b.words())
    await b.picture("app-2-connect")
    await b.press("Collega")
    await b.until("document.querySelector('#card h1').innerText === 'Che cosa guardiamo?'", 15)
    assert abs(i.get(M, "MOUNT_GEOGRAPHIC_COORDINATES", "LATITUDE") - 45) < 0.001, "the site did not reach the mount"
    await asyncio.sleep(3)
    await b.picture("app-3-sky")
    names = await up(b)
    print("now in the sky:", names[:8])
    target = next(n for n, h in names if h > 25 and n in FAR)
    await b.press("Cerca")
    await b.picture("app-4-search")
    for k in target.split()[-1].upper()[:5]:
        await b.press(k, "#page")
    await b.picture("app-5-typed")
    await b.press(target, "#page")
    await b.until(f"document.querySelector('#card h1')?.innerText === {target!r}", 3)
    await asyncio.sleep(2)
    await b.picture("app-6-chosen")
    print("chosen:", await b.words())
    await b.vai()
    await b.until("document.querySelector('.big')", 5)
    await asyncio.sleep(2)
    first = await left(b)
    await b.picture("app-7-travel")
    await b.press("STOP")
    await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 5, "the STOP")
    await b.until("!document.querySelector('.big')", 3)
    await asyncio.sleep(0.5)
    where = i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")
    await asyncio.sleep(1)
    assert i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC") == where, "it still moves"
    print(f"STOP with {first} left:", await b.words())
    await b.picture("app-8-stopped")
    await b.vai()
    await b.until("document.querySelector('.big')", 5)
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 40)
    await asyncio.sleep(1)
    print("arrived:", await b.words())
    await b.picture("app-9-arrived")
    # a tap on the sky: the brightest thing near the middle, wherever it is
    for x, y in [(195, 120), (100, 200), (300, 200), (195, 260), (90, 330), (310, 330), (60, 130), (330, 130)]:
        await b.tap(x, y)
        await asyncio.sleep(0.6)
        got = await b.js("document.querySelector('#card h1').innerText")
        if got not in (target, "Che cosa guardiamo?"):
            break
    print("a tap on the sky:", await b.words())
    await b.picture("app-10-tap")
    # two fingers open: closer, and the sky still follows; one finger drags: it does not, and a button brings it back
    fov = "core.fov / D"
    before = await b.worker(fov)
    await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": 180, "y": 300, "id": 1}, {"x": 210, "y": 300, "id": 2}])
    for k in range(1, 9):
        await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": 180 - k * 8, "y": 300, "id": 1}, {"x": 210 + k * 8, "y": 300, "id": 2}])
        await asyncio.sleep(0.03)
    await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    await asyncio.sleep(0.5)
    after = await b.worker(fov)
    assert await b.js("document.querySelector('#center').hidden")
    await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": 100, "y": 250}])
    for k in range(1, 6):
        await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": 100 + k * 20, "y": 250}])
    await asyncio.sleep(0.2)  # the finger rests before it leaves: after a throw Chrome takes the next tap for the hand that stops it, and there is no click (MEASURED)
    await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    await b.press("Telescopio")
    await b.until("document.querySelector('#center').hidden", 3)
    print(f"two fingers: from {before:.0f} to {after:.0f} degrees of sky")
    assert after < before / 2
    await b.press("Menu")
    await b.picture("app-11-menu")
    await b.press("Parcheggia")
    await b.press("Sì, parcheggia", "#acts")
    await b.until("document.querySelector('#card h1').innerText === 'il parcheggio'", 5)
    await b.picture("app-12-parking")
    await b.until("document.querySelector('#state').innerText === 'Parcheggiato'", 40)
    assert i.get(M, "MOUNT_PARK", "PARKED") and i.state(M, "MOUNT_PARK") == "Ok"
    print("parked:", await b.words())


async def park(i, b):
    def orders():
        sent = [json.loads(p["response"]["payloadData"]) for kind, p in b.wire if kind == "webSocketFrameSent"]
        return [(o["name"], {x["name"]: x["value"] for x in o["items"]}) for message in sent for kind, o in message.items() if kind != "getProperties" and o["name"] not in ("KNOWS", "ASK")]

    async def buttons():
        return await b.js("[...document.querySelectorAll('#acts button')].map(e => e.innerText)")

    await calm(i)
    await b.go()
    await state(b, "Parcheggiato", 10)
    name = next(n for n, h in await up(b) if h > 25 and n in FAR)
    await search(b, name.split()[-1].upper()[:5], name)
    assert await buttons() == ["Togli dal parcheggio", "Foto e dati"], await buttons()  # a goto would leave the park without a question
    b.wire.clear()
    await b.press("Togli dal parcheggio", "#acts")
    print("out of the park:", await b.words())
    await b.picture("app-15-unpark")
    await b.press("Lascialo lì", "#acts")
    await asyncio.sleep(1)
    assert not orders() and await buttons() == ["Togli dal parcheggio", "Foto e dati"], (orders(), await buttons())
    await b.press("Menu")
    await b.press("Togli dal parcheggio", "#page")
    await b.press("Sì, è al polo", "#acts")
    await b.until("[...document.querySelectorAll('#acts button')].some(e => e.innerText === 'Vai')", 12)
    await i.until(lambda: i.state(M, "MOUNT_HOME_SET") == "Ok" and len(orders()) == 2, 5, "the home")
    assert orders() == [("MOUNT_PARK", {"UNPARKED": True}), ("MOUNT_HOME_SET", {"CURRENT": True})], orders()
    assert i.get(M, "MOUNT_PARK", "UNPARKED") and i.state(M, "MOUNT_PARK") == "Ok"
    assert not i.get(M, "MOUNT_TRACKING", "ON"), "it follows the stars, and nobody has asked for that"
    print("  no is no; after the yes the mount was told, in this order:", orders(), "and the star is still chosen:", await b.words())

    await b.vai()
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 60)
    b.wire.clear()
    await b.press("Menu")
    await b.press("Parcheggia", "#page")
    print("into the park:", await b.words())
    await b.picture("app-16-park")
    await b.press("Resta qui", "#acts")
    await asyncio.sleep(1)
    assert not orders() and i.get(M, "MOUNT_TRACKING", "ON"), orders()
    await b.press("Menu")
    await b.press("Parcheggia", "#page")
    await i.change(M, "AGENT_START_PROCESS", {"PARK": True})  # another phone, while the question is here
    await state(b, "Si parcheggia", 10)
    assert "Lo parcheggio?" not in await b.words(), await b.words()
    await state(b, "Parcheggiato", 60)
    await b.press("Togli dal parcheggio", "#acts")
    await b.press("Sì, è al polo", "#acts")
    await state(b, "Fermo", 12)
    await asyncio.sleep(1)
    assert "Lo parcheggio?" not in await b.words(), "an old question"
    await b.vai()
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 60)
    await b.park()
    await b.until("document.querySelector('#card h1').innerText === 'il parcheggio'", 10)
    assert not await left(b), "a number of degrees, and nobody knows where the park is"
    await state(b, "Parcheggiato", 60)
    print("  no is no; a question that another phone has answered goes away; and then it parks:", await b.words())


async def follow(i, b):
    await calm(i)
    await b.go()
    await state(b, "Parcheggiato", 5)
    target = next(n for n, h in await up(b) if h > 25 and n in FAR)
    await search(b, target.split()[-1].upper()[:5], target)
    await b.vai()
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 40)
    await state(b, "Segue le stelle", 3)
    print("arrived:", await b.words())

    # the sky dragged away, and back: where it looks at each frame, in degrees from where it ends
    await b.worker("globalThis.path = []; const drawn = draw; draw = () => { const now = performance.now(); drawn(); path.push([now, core.observer.yaw / D, core.observer.pitch / D, gliding]); }; 0")
    for turn in range(3):
        await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": 60, "y": 250}])
        for k in range(1, 13):
            await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": 60 + k * 22, "y": 250 + k * 8}])
        await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        await asyncio.sleep(1.5)
        await b.worker("path.length = 0; path.push([performance.now(), core.observer.yaw / D, core.observer.pitch / D, gliding]); 0")  # from where it is now: the first frame may come late
        await b.press("Telescopio")
        await asyncio.sleep(0.25)
        await b.worker("tick(); 0")  # what comes every second, at the worst moment: half way
        await asyncio.sleep(2)
        path = json.loads(await b.worker("JSON.stringify(path)"))
        end, begun = path[-1], next(t for t, *_, until in path if until != path[0][3])  # the engine counts from the first frame after the order
        away = [(t - begun, math.hypot((yaw - end[1] + 180) % 360 - 180, pitch - end[2])) for t, yaw, pitch, _ in path]
        took = next(t for t, far in away if far < 0.01)
        steps = [(a[1] - c[1]) / away[0][1] for a, c in zip(away, away[1:])]
        print(f"back from {away[0][1]:.0f} degrees in {took:.0f} ms and {sum(s > 0.001 for s in steps)} steps, the largest {max(steps):.0%}:",
              " ".join(f"{far:.0f}" for t, far in away if t <= took))
        assert took > 650, "it jumped"  # a frame may take longer than the way back: then the way is one step, but nobody has seen it arrive too soon

    await b.press("STOP")
    await i.until(lambda: not i.get(M, "MOUNT_TRACKING", "ON"), 3, "the tracking to end")
    await state(b, "Fermo", 2)
    print("STOP while it follows:", await b.words())
    await b.picture("app-20-still")
    await b.vai()
    await i.until(lambda: i.get(M, "MOUNT_TRACKING", "ON"), 20, "the tracking to begin again")
    await state(b, "Segue le stelle", 20)
    print("go again:", await b.words())
    assert await b.js("document.querySelector('#alarm').hidden")
    await b.park()
    await state(b, "Parcheggiato", 40)
    assert await b.js("document.querySelector('#alarm').hidden")


async def state(b, word, seconds):
    await b.until(f"document.querySelector('#state')?.innerText === {word!r}", seconds)


def line(b, on):
    """Takes the browser's container off the network, as a phone that goes out of reach: nobody tells anybody."""
    subprocess.run(["docker", "network", "connect" if on else "disconnect", NETWORK, b.box], check=True)


async def travel(i, b):
    if i.get(M, "MOUNT_PARK", "PARKED"):
        await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
        await i.until(lambda: i.get(M, "MOUNT_PARK", "UNPARKED") and i.state(M, "MOUNT_PARK") == "Ok", 10, "the way out of the park")
    await far(i)
    await i.until(lambda: i.state(M, "AGENT_START_PROCESS") == "Busy", 5, "the slew")


async def still(i, seconds=30):
    await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", seconds, "the mount to stand still")


async def truth(i, b):
    loop = asyncio.get_running_loop()
    await calm(i)
    await b.go()
    await state(b, "Parcheggiato", 5)

    await b.drawn()  # before it moves: it is to be loaded again half way
    await travel(i, b)
    await state(b, "Si muove", 2)
    print("another client moves it:", await b.words())
    await b.call("Page.reload")
    start = loop.time()
    await state(b, "Si muove", 5)
    print(f"loaded again half way, the truth after {loop.time() - start:.1f} s:", await b.words())
    await still(i)

    await travel(i, b)
    await state(b, "Si muove", 2)
    line(b, False)
    gone = loop.time()
    await state(b, "Nessun contatto", 10)
    print(f"line lost during a slew, said after {loop.time() - gone:.1f} s:", await b.words())
    await b.picture("app-13-lost")
    await b.press("STOP")
    await b.until("!document.querySelector('#alarm').hidden", 2)
    print("STOP without a line:", await b.words())
    await still(i)
    await travel(i, b)
    line(b, True)
    back = loop.time()
    await i.until(lambda: i.state(M, "AGENT_START_PROCESS") != "Busy", 20, "the late STOP")
    print(f"line back: the STOP that waited reached the mount after {loop.time() - back:.1f} s")
    await b.until("document.querySelector('#alarm').hidden && document.querySelector('#state').innerText === 'Fermo'", 10)
    assert not i.get(M, "MOUNT_TRACKING", "ON"), "it follows the stars after a STOP"
    print("  ", await b.words())

    await b.js("window.said = []; new MutationObserver(() => said.push(document.querySelector('#state').innerText)).observe(document.querySelector('#state'), {childList: true})")
    # This browser has no way back from its own frozen state, so the page is told that it is hidden, and then its thread is held.
    await b.js("Object.defineProperty(document, 'hidden', { get: () => window.away }); window.away = true; document.dispatchEvent(new Event('visibilitychange'))")
    asleep = asyncio.ensure_future(b.js("(() => { const end = performance.now() + 25000; while (performance.now() < end); })()"))
    await i.change(M, "AGENT_START_PROCESS", {"PARK": True})
    await i.until(lambda: i.get(M, "MOUNT_PARK", "PARKED") and i.state(M, "MOUNT_PARK") == "Ok", 24, "the park")
    await asleep
    await b.js("window.away = false; document.dispatchEvent(new Event('visibilitychange'))")
    await state(b, "Parcheggiato", 5)
    said = await b.js("said")
    print("the page slept while it was parked by others; it said, in order:", said)
    assert "Segue le stelle" not in said, "an old state shown as new"

    script = await b.call("Page.addScriptToEvaluateOnNewDocument", source="{ const now = Date.now; Date.now = () => now() - 40000; }")
    await b.go()
    await b.until("!document.querySelector('#alarm').hidden", 5)
    print("a clock 40 s off:", await b.js("document.querySelector('#alarm').innerText"))
    await b.picture("app-14-clock")
    await b.call("Page.removeScriptToEvaluateOnNewDocument", identifier=script["identifier"])


async def refuse(i, b):
    await calm(i)
    await b.go()
    await state(b, "Parcheggiato", 5)
    sums = """(async () => { const { horizon, today } = await import('./guard.js'); const now = new Date(), site = { lat: %s, lon: %s };
        const list = await (await fetch('sky/catalog.json')).json();
        return list.slice(0, 60).map(([n, , ra, dec]) => [n[0], ra, dec, horizon(today({ ra, dec }, now), site, now).altitude]); })()""" % (SITE["LATITUDE"], SITE["LONGITUDE"])
    ours = await b.js(sums)
    theirs = await b.worker("(" + json.dumps(ours) + ").map(([n, ra, dec]) => stel.c2s(stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', vector({ ra, dec })))[1] / D)")
    off = [abs(a[3] - t) for a, t in zip(ours, theirs) if a[3] > 5]
    print(f"height of {len(off)} objects, ours against the engine's: at most {max(off):.3f} degrees apart")
    assert max(off) < 0.2
    moon = await b.worker("(() => { const o = stel.getObj('NAME Moon'), d = describe(o), a = stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', o.getInfo('radec')), v = stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', vector(d)); const r = Math.hypot(a[0],a[1],a[2]), q = Math.hypot(v[0],v[1],v[2]); return 2 * Math.asin(Math.hypot(a[0]/r - v[0]/q, a[1]/r - v[1]/q, a[2]/r - v[2]/q) / 2) / D; })()")
    print(f"the Moon that the telescope is sent to and the Moon in the sky: {moon:.4f} degrees apart")
    assert moon < 0.01

    for word, name, why in (("SOLE", "Sole", "Il Sole mai"), ("CENTAURUS", "NGC 5128", "Non ci vado: è")):  # the second is never above 2 degrees from here, nor near the Sun
        await search(b, word, name)
        await b.until(f"document.querySelector('#card').innerText.includes({json.dumps(why)})", 3)  # the keeper is asked, and answers
        said = await b.words()
        print(f"{name}:", said)
        assert await b.js("[...document.querySelectorAll('#acts button')].map(b => b.innerText).join()") in ("", "Foto e dati")
    await b.picture("app-15-refused")
    low = [n for n, h in await up(b) if h < 45 and n != "Giove"][0]  # which is one of the examples in the field, and always there
    await b.press("Menu")
    for _ in range(6):
        await b.press("+", "#page")
    await b.shut()
    assert low not in [n for n, _ in await up(b)], "it offers what it would refuse"  # not in the words of the page: its example of a name is Giove
    await b.press("Menu")
    for _ in range(6):
        await b.press("−", "#page")
    await b.press("Usa il GPS", "#page")
    await b.until("document.querySelector('#words .loud')", 25)
    print("no GPS:", await b.words())
    await b.press("Menu")
    await b.press("Scrivi", "#page")
    for _ in range(8):
        await b.press("⌫", "#page")
    for k in ("4", "6", ",", "5"):
        await b.press(k, "#page")
    await b.picture("app-16-typed-site")
    await b.press("Salva", "#page")
    await i.until(lambda: i.get(M, "MOUNT_GEOGRAPHIC_COORDINATES", "LATITUDE") == 46.5, 5, "the typed site")
    print("typed site: the mount has it")
    await setup(i)

    good = next(n for n, h in await up(b) if h > 30 and n not in ("Luna", "Giove", "Marte", "Venere", "Saturno", "Urano", "Nettuno"))
    await b.press("Cerca")
    await b.press(good, "#page")
    await b.js("{ const send = WebSocket.prototype.send; WebSocket.prototype.send = function (t) { if (!t.includes('SLEW')) send.call(this, t); } }")
    await b.vai()
    await b.until("document.querySelector('#words .loud')", 6)
    print("an order that gets lost:", await b.words())


async def steady(i, b):
    await calm(i)
    await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
    await i.until(lambda: i.get(M, "MOUNT_PARK", "UNPARKED") and i.state(M, "MOUNT_PARK") == "Ok", 10, "the way out of the park")
    await i.change(M, "MOUNT_TRACKING", {"OFF": True})
    await b.go()
    await state(b, "Fermo", 10)
    await search(b, "SOLE", "Sole")  # never allowed, and it moves
    await b.until("document.querySelector('#card').innerText.includes('Il Sole mai')", 3)
    b.wire.clear()
    await b.js("""globalThis.seen = []; const look = () => { const e = document.querySelector('#card'), now = [e.offsetHeight, document.querySelector('#acts').innerText, e.innerText.includes('Il Sole mai')].join();
        if (seen.at(-1) !== now) seen.push(now); }; new MutationObserver(look).observe(document.querySelector('#card'), { childList: true, subtree: true }); look(); 0""")
    await asyncio.sleep(8)
    seen = await b.js("seen")
    asked = sum('"ASK"' in p["response"]["payloadData"] for kind, p in b.wire if kind == "webSocketFrameSent")
    print(f"8 s with the Sun chosen: the card was {seen}, the keeper was asked {asked} times")
    assert len(seen) == 1, "the card comes and goes"
    assert asked <= 2, "asked again and again"  # once a minute, and when the mount, which stands still, looks 0.01 hours further


# Every point that a person can see must be red: green and blue stay under a fifth of full light, and never without red.
def not_red(data):
    image = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
    return max((max(g, b) for (r, g, b) in image.get_flattened_data()), default=0)


STOP_ON_TOP = """(() => { const r = document.getElementById('stop').getBoundingClientRect();
    return [[r.left + 9, r.top + 9], [r.left + r.width / 2, r.top + r.height / 2], [r.right - 9, r.bottom - 9]].every(([x, y]) => document.elementFromPoint(x, y).id === 'stop') && [r.left, r.top, r.width, r.height].map(Math.round).join() })()"""
SMALL = """[...document.querySelectorAll('button')].filter(b => b.checkVisibility()).map(b => [b.innerText.split('\\n')[0], b.getBoundingClientRect()])
    .filter(([, r]) => Math.min(r.width, r.height) < 44).map(([n, r]) => [n, Math.round(r.width), Math.round(r.height)])"""


async def stays(i, b):
    await b.go()
    down = lambda: b.js("document.querySelector('#sheet .rows, #sheet .list').scrollTop")
    move = lambda n: b.js(f"document.querySelector('#sheet .rows, #sheet .list').scrollTop = {n}")
    await b.press("Menu")
    await move(250)
    for label in ("Giorno", "Notte", "Resta acceso", "Si spegne", "+", "−"):
        await b.js(f"[...document.querySelectorAll('#page button')].find(e => e.innerText === {label!r}).click()")  # press() would scroll to it
        await asyncio.sleep(0.7)
        assert await down() == 250, (label, await down())
    await b.press("Cerca")
    await b.press("S", "#page")
    assert await down() == 0
    await move(120)
    await b.press("A", "#page")
    assert await down() == 0, "another word, the old place"
    await b.js("document.querySelector('#menu').click()")
    assert await down() == 0
    print("a page stays where he moved it, another one begins at the top")


async def night(i, b):
    await calm(i)
    await b.go()
    await b.call("Page.startScreencast", format="png", everyNthFrame=1)
    for _ in range(3):  # from our page to our page: the empty one of the browser is white, and is not ours
        await b.go()
        await asyncio.sleep(2)
    await b.call("Page.stopScreencast")
    worst = [not_red(f) for f in b.film]
    print(f"{len(worst)} pictures of the loading, the most green or blue in each (of 255): {worst}")
    assert max(worst) < 70
    places = {await b.js(STOP_ON_TOP)}
    for page in ("Cerca", "Menu"):
        await b.press(page)
        shot = (await b.call("Page.captureScreenshot", format="png"))["data"]
        print(f"{page}: most green or blue {not_red(shot)}, buttons under 44 points: {await b.js(SMALL)}")
        places.add(await b.js(STOP_ON_TOP))
        await b.shut()
    await search(b, "VEGA", "Vega")
    places.add(await b.js(STOP_ON_TOP))
    print("STOP on every page (left, top, width, height):", places)
    assert len(places) == 1 and False not in places
    print("card: buttons under 44 points:", await b.js(SMALL))
    await b.press("Menu")
    await b.press("Giorno", "#page")
    await b.picture("app-day-menu")
    await b.shut()
    name = (await up(b))[4][0]
    await b.press("Cerca")
    await b.picture("app-day-search")
    await b.press(name, "#page")
    await asyncio.sleep(3)
    await b.picture("app-day-sky")


async def hand(i, b):
    await calm(i)
    await b.go()
    await b.press("Menu")
    await b.press("Sposta", "#page")
    assert "È parcheggiato" in await b.words(), await b.words()
    assert await b.js("[...document.querySelectorAll('.pad button')].every(e => e.disabled)")
    await b.shut()
    target = next(n for n, h in await up(b) if h > 25 and n in FAR)
    await search(b, target.split()[-1].upper()[:5], target)
    await b.vai()
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 40)
    await b.press("Sposta")
    moves = lambda: [n for p in ("MOUNT_MOTION_RA", "MOUNT_MOTION_DEC") for n, v in i.props[(M, p)]["items"].items() if v["value"]]
    where = lambda: (i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA") * 15, i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC"))

    async def ready():  # after the line or the page comes back the arrows are there at once, and the keeper takes them away again for a moment until it has looked (MEASURED, one time in fourteen)
        await b.until("""(() => { const off = document.querySelector('.pad button')?.disabled ?? true, now = performance.now();
            globalThis.since = off ? 0 : globalThis.since || now; return since && now - since > 500; })()""", 20)

    async def down(label):
        x, y = await b.js(f"(() => {{ const r = [...document.querySelectorAll('.pad button')].find(e => e.innerText === {label!r}).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
        await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
        await i.until(lambda: moves(), 2, f"{label} to move")
        return x, y

    lift = lambda: b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    for speed in ("1", "2", "3"):
        await b.press(speed)
        for label, item in (("Nord", "NORTH"), ("Sud", "SOUTH"), ("Est", "EAST"), ("Ovest", "WEST")):
            a = where()
            await down(label)
            assert moves() == [item], moves()
            await b.until(f"document.querySelector('.pad .held')?.innerText === {label!r}", 5)
            await asyncio.sleep(1.5)
            if speed == "2" and label == "Nord":
                await b.picture("app-60-move")
            up_ = time.monotonic()
            await lift()
            await i.until(lambda: not moves(), 4, f"{label} to end")
            took = time.monotonic() - up_
            await asyncio.sleep(1.2)
            z = where()
            await asyncio.sleep(1.2)
            assert math.dist(z, where()) < 0.003, "it still moves"
            print(f"speed {speed}, {label}: {(z[0] - a[0]) * 60:+.1f}' of right ascension, {(z[1] - a[1]) * 60:+.1f}' of declination; it ended {took * 1000:.0f} ms after the finger")
    # what takes the finger away without lifting it: another page, a phone that sleeps, the line
    await down("Nord")
    await b.js("(Object.defineProperty(document, 'hidden', { value: true, configurable: true }), document.dispatchEvent(new Event('visibilitychange')))")
    print("the phone sleeps:", round(await i.until(lambda: not moves(), 2, "the end") - time.monotonic(), 2), "s")
    await lift()
    await b.js("(delete document.hidden, document.dispatchEvent(new Event('visibilitychange')))")
    back = time.monotonic()
    await ready()
    print(f"it wakes: the arrows are back after {time.monotonic() - back:.1f} s")
    await down("Sud")
    line(b, False)
    cut = time.monotonic()
    await i.until(lambda: not moves(), 15, "the end without a line")
    print(f"the line goes away: it stood still after {time.monotonic() - cut:.1f} s")
    await lift()
    line(b, True)
    await ready()
    x, y = await down("Est")
    sx, sy = await b.js("(() => { const r = document.querySelector('#stop').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y, "id": 0}, {"x": sx, "y": sy, "id": 1}])  # another finger
    await i.until(lambda: not moves() and not i.get(M, "MOUNT_TRACKING", "ON"), 2, "the STOP")
    await lift()
    await state(b, "Fermo", 5)  # only then the page knows of its own STOP: what it orders before is refused
    print("STOP with a finger on an arrow:", await b.words())

    # a game controller: this browser has none, so it is told of one
    assert "pad" not in (words := await b.js("document.querySelector('.verdict').innerText")), f"no controller, but: {words}"
    await b.js("""globalThis.pad = { connected: true, mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false })) };
        navigator.getGamepads = () => [null, globalThis.pad]; 0""")
    button = lambda n, on: b.js(f"pad.buttons[{n}].pressed = {json.dumps(on)}; 0")
    await b.until("document.querySelector('.verdict').innerText.includes('Col pad')", 5)
    await b.picture("app-61-pad")
    await b.press("2")
    for n, speed, item in ((4, "GUIDE", "NORTH"), (5, "CENTERING", "SOUTH"), (5, "FIND", "EAST"), (5, "MAX", "WEST"), (5, "MAX", "SOUTH"), (4, "FIND", "NORTH"), (4, "CENTERING", "EAST")):
        await button(n, True)
        await b.until(f"JSON.parse(localStorage.stargazer).speed === '{speed}'", 5)
        await button(n, False)
        cross = {"NORTH": 12, "SOUTH": 13, "EAST": 14, "WEST": 15}[item]
        await button(cross, True)
        try:
            await i.until(lambda: moves() == [item], 5, item)
        except Timeout:
            raise AssertionError(f"{item} at {speed} does not begin: {await b.words()}; the keeper: {i.get('Keeper', 'REFUSED')}; moves {moves()}")
        assert i.get(M, "MOUNT_SLEW_RATE", speed), speed
        await button(cross, False)
        await i.until(lambda: not moves(), 5, f"{item} to end")
    print("the cross of the pad moves all four ways, at the four speeds")
    stick = lambda x, y: b.js(f"pad.axes[0] = {x}; pad.axes[1] = {y}; 0")
    for x, y, speed, items in ((0.05, -0.1, None, []), (0, -0.3, "GUIDE", ["NORTH"]), (0, -0.5, "CENTERING", ["NORTH"]), (0, -1, "MAX", ["NORTH"]), (0.7, -0.7, "MAX", ["NORTH", "WEST"]),
                               (1, 0.1, "MAX", ["WEST"]), (-0.8, 0, "FIND", ["EAST"]), (-0.93, 0, "FIND", ["EAST"]), (-0.4, 0.4, "CENTERING", ["EAST", "SOUTH"]), (0, 0, None, [])):
        await stick(x, y)
        await i.until(lambda: sorted(moves()) == items and (not speed or i.get(M, "MOUNT_SLEW_RATE", speed)), 5, f"the stick at {x}, {y}: {items}, but {moves()}")
    print("the stick moves eight ways, faster the further it leans")
    await stick(0, -1)
    await i.until(lambda: moves(), 5, "the stick to move")
    await button(1, True)
    await i.until(lambda: not moves(), 5, "the STOP")
    await button(1, False)
    for k in range(20):
        await stick(0, -1 + k % 2 * 0.6)
        await asyncio.sleep(0.05)
        assert not moves(), "a stick that was not let go moves it again after STOP"
    await stick(0, 0)
    await asyncio.sleep(0.2)
    await stick(0, 1)
    await i.until(lambda: moves() == ["SOUTH"], 5, "the stick to move again")
    await stick(0, 0)
    await i.until(lambda: not moves(), 5, "the end")
    print("after STOP it must be let go first")
    await button(12, True)
    await i.until(lambda: moves(), 5, "the pad to move")
    await b.js("pad = null; 0")
    print("the pad is lost: it ended after", round(await i.until(lambda: not moves(), 5, "the end") - time.monotonic(), 2), "s")
    await b.until("document.querySelector('.verdict').innerText.includes('Il pad non lo vedo') && !document.querySelector('.verdict').innerText.includes('Col pad')", 5)
    await b.js("globalThis.pad = { connected: true, mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false })) }; 0")
    await button(12, True)
    await i.until(lambda: moves(), 5, "the pad to move")
    await button(12, False)
    await i.until(lambda: not moves(), 5, "the end")
    await b.shut()
    await button(12, True)
    await i.until(lambda: moves(), 5, "the pad to move without the page of the arrows")
    await button(12, False)
    await i.until(lambda: not moves(), 5, "the end")
    await button(4, True)
    await b.until("document.querySelector('#words').innerText.includes('Velocità 1 di 4')", 5)
    await button(4, False)
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await i.until(lambda: i.get(M, "MOUNT_TRACKING", "ON"), 5, "the tracking")
    await button(1, True)
    await i.until(lambda: not i.get(M, "MOUNT_TRACKING", "ON"), 5, "the STOP of the pad")
    await button(1, False)
    print("without the page of the arrows the cross moves too, L1 says the speed, and B is STOP")
    await b.park()
    await state(b, "Parcheggiato", 40)


# He has brought the telescope on a star by hand, and says which one: nothing moves, and the mount believes him.
async def align(i, b):
    await calm(i)
    await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
    await i.until(lambda: i.get(M, "MOUNT_PARK", "UNPARKED") and i.state(M, "MOUNT_PARK") == "Ok", 10, "the mount to leave its park")
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await i.until(lambda: i.get(M, "MOUNT_TRACKING", "ON"), 5, "the tracking")
    await b.go()
    await b.until("document.querySelector('#state').innerText === 'Segue le stelle'", 10)
    names = [n for n, h in await up(b) if h > 25 and n in FAR]
    await search(b, names[0].split()[-1].upper()[:5], names[0])
    before = i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA"), i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")
    await b.press("È già qui")
    await b.until("document.querySelector('#card h1').innerText.endsWith('è al centro?')", 3)
    await b.picture("app-62-align")
    print("asked once:", await b.words())
    await b.press("Non ancora")
    await b.until(f"document.querySelector('#card h1').innerText === {names[0]!r}", 3)
    await asyncio.sleep(1)
    assert before == (i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA"), i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")), "it learned without a yes"
    await b.press("È già qui")
    began = time.monotonic()
    await b.press("Sì, è al centro")
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 10)
    print(f"learned after {time.monotonic() - began:.1f} s, from {before}:", await b.words())
    assert i.state(M, "AGENT_START_PROCESS") == "Ok"
    await b.picture("app-63-aligned")
    # It was not there: the simulated camera still looks where the mount really is, and the guiding of another test with it. So it is told the truth again.
    await i.change(M, "AGENT_MOUNT_EQUATORIAL_COORDINATES", dict(zip(("RA", "DEC"), before)))
    await i.change(M, "AGENT_START_PROCESS", {"SYNC": True})
    await i.until(lambda: abs(i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC") - before[1]) < 1e-3, 5, "the truth")


# The same from the controller, his eye at the eyepiece: one press, for the place he went to or the star he has chosen.
async def here(i, b):
    await calm(i)
    await b.go()
    await b.until("document.querySelector('#state').innerText === 'Parcheggiato'", 5)  # the sky can be there before the telescope
    await b.js("""globalThis.pad = { connected: true, mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false })) };
        navigator.getGamepads = () => [null, globalThis.pad]; 0""")
    button = lambda n, on: b.js(f"pad.buttons[{n}].pressed = {json.dumps(on)}; 0")
    at = lambda: (i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA"), i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC"))
    off = lambda a, z: math.hypot((a[0] - z[0]) * 15 * math.cos(math.radians(z[1])), a[1] - z[1])
    busy = lambda: any(i.state(M, p) == "Busy" for p in ("MOUNT_MOTION_RA", "MOUNT_MOTION_DEC", "MOUNT_EQUATORIAL_COORDINATES", "AGENT_START_PROCESS"))

    async def press(says):
        await button(0, True)
        await b.until(f"document.querySelector('#words').innerText.includes({says!r})", 6)
        await button(0, False)

    async def aside(speed, seconds, during=None):
        """With the cross, away from the star; then at rest."""
        await b.js(f"document.querySelectorAll('.sets section')[0].querySelectorAll('button')[{speed - 1}].click(); 0")
        await button(12, True)
        await asyncio.sleep(seconds)
        if during:
            await during()
        await button(12, False)
        await asyncio.sleep(1)
        await i.until(lambda: not busy(), 5, "it to stand still")

    async def learn(star, name):
        """One press; then the mount is told the truth again: the simulated camera did not move with what it learned."""
        true = at()
        await press(f"Imparato: {name} è al centro.")
        await i.until(lambda: off(at(), star) < 0.02, 3, "the mount to believe it")
        print(f"it was {off(true, star) * 60:.1f}' away and has learned that it is on {name}")
        await i.change(M, "AGENT_MOUNT_EQUATORIAL_COORDINATES", dict(zip(("RA", "DEC"), true)))
        await i.change(M, "AGENT_START_PROCESS", {"SYNC": True})
        await i.until(lambda: off(at(), true) < 0.005 and not busy(), 5, "the truth")

    await press("È parcheggiato")
    name, other = [n for n, h in await up(b) if h > 25 and n in FAR][:2]
    await search(b, name.split()[-1].upper()[:5], name)
    await b.vai()
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 40)
    star = at()
    assert f"✕ (o A): {name} è al centro." in await b.words(), await b.words()
    assert "È già qui" in await b.words(), "it is there, and the last little cannot be told on the page"
    await b.picture("app-65-there")
    await b.press("Sposta")
    await b.until(f"document.querySelector('.verdict').innerText.includes({name + ' è al centro.'!r})", 3)
    await b.picture("app-64-here")
    top = "document.querySelector('.pad').getBoundingClientRect().top"
    still = await b.js(top)

    async def moving():
        assert await b.js(top) == still, "the arrows go away from under a finger"
        await press("Si muove ancora")

    await aside(4, 1.5, moving)
    assert off(at(), star) > 0.1, "the cross did not move it"
    await learn(star, name)
    await b.until(f"document.querySelector('.verdict h1').innerText === {f'Imparato: {name} è al centro.'!r}", 3)
    # Nearly there already: only the order itself can say that it was heard.
    await i.change(M, "AGENT_MOUNT_EQUATORIAL_COORDINATES", dict(zip(("RA", "DEC"), star)))
    await i.change(M, "AGENT_START_PROCESS", {"SLEW": True})
    await i.until(lambda: off(at(), star) < 0.005 and not busy(), 20, "the star again")
    await aside(2, 1)
    assert 0 < off(at(), star) < 0.1, off(at(), star)
    await learn(star, name)
    # Another star under his eyes: the page says which one it is before he presses.
    await b.shut()
    await search(b, other.split()[-1].upper()[:5], other)
    assert f"✕ (o A): {other} è al centro." in await b.words(), await b.words()
    # Nobody went anywhere and nothing is chosen
    await b.js("(() => { const s = JSON.parse(localStorage.stargazer); delete s.goal; localStorage.stargazer = JSON.stringify(s); })()")
    await b.go()
    await b.js("""globalThis.pad = { connected: true, mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false })) };
        navigator.getGamepads = () => [null, globalThis.pad]; 0""")
    await b.until("document.querySelector('#state').innerText === 'Segue le stelle'", 10)
    true = at()
    await press("Prima scegli nel cielo")
    await asyncio.sleep(1)
    assert off(at(), true) < 0.02, "it learned something without a star"
    print("without a star, parked, or still moving: it only says why not")


PARTS = {"way": way, "park": park, "hand": hand, "align": align, "here": here, "follow": follow, "truth": truth, "refuse": refuse, "steady": steady, "night": night, "stays": stays}


async def main():
    async with Indigo("walk") as i:
        for name in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await PARTS[name](i, b)
                errors = [e for e in b.errors if "INTERNET_DISCONNECTED" not in e]  # the line that the walk itself takes away
                assert not errors, errors
                print(f"== {name}: good\n", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
