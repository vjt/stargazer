#!/usr/bin/env python3
"""Tonight's best, the page of an object and the equipment, in a phone-sized browser, against the simulators.

usage: app_best.py [PART ...]     parts: gear, best, frame   (all of them if none is given)

  gear    a telescope, eyepieces and a Barlow lens are written with our own keys, a setup is put together, and another phone finds it
  best    the list is in the order of the night; an object has its pictures, its numbers and its curve; Go sends the telescope there
  frame   what the camera sees, and what the eyepiece sees, is drawn in the sky as large as it is
Every page is red on black at night, and its buttons are big enough. Pictures go to docs/screenshots/app-best-*.jpg.
"""
import asyncio
import base64
import io
import sys

from PIL import Image

from app_browser import SITE as ORIGIN, Phone
from app_walk import calm
from indigo import Indigo
from mount import M

I = "Imager Agent"


async def red(b, what):
    """No point of the screen has any light but red."""
    data = await b.call("Page.captureScreenshot", format="png")
    seen = Image.open(io.BytesIO(base64.b64decode(data["data"]))).convert("RGB")
    _, green, blue = (band.getextrema()[1] for band in seen.split())
    # our own red has 58 of green and 40 of blue in it: style.css
    if green > 60 or blue > 42:
        w, h = seen.size
        bad = [(x, y, seen.getpixel((x, y))) for y in range(h) for x in range(w) if seen.getpixel((x, y))[1] > 60 or seen.getpixel((x, y))[2] > 42]
        print(what, len(bad), bad[:3], bad[-3:])
    assert green <= 60 and blue <= 42, f"{what}: green {green}, blue {blue}"
    small = await b.js("""[...document.querySelectorAll('#page button')].filter(e => e.checkVisibility()).map(e => [e.innerText, e.offsetWidth, e.offsetHeight]).filter(([, w, h]) => w < 34 || h < 44)""")
    assert not small, f"{what}: small buttons {small}"
    wide = await b.js("[...document.querySelectorAll('#page *')].filter(e => !e.closest('.strip') && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.tagName + ' ' + e.innerText)")
    assert not wide, f"{what}: beyond the edge {wide}"


async def kept(b):
    return await b.js("fetch('/gear.json', { cache: 'no-store' }).then(a => a.json())")


async def number(b, label, digits):
    await b.js(f"[...document.querySelectorAll('.rows section')].find(s => s.querySelector('h2')?.innerText === {label!r}).querySelector('button').scrollIntoView({{ block: 'center' }})")
    at = await b.js(f"(() => {{ const r = [...document.querySelectorAll('.rows section')].find(s => s.querySelector('h2')?.innerText === {label!r}).querySelector('button').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
    await b.tap(*at)
    await b.until("document.querySelector('.keys')", 2)
    for d in digits:
        await b.press({" ": "spazio"}.get(d, d), ".keys")
    await b.press("Salva")
    await b.until("!document.querySelector('.keys')", 2)


async def gear(i, b):
    await calm(i)
    await i.change(I, "FILTER_CCD_LIST", {"NONE": True})
    await b.go()
    await b.js("fetch('/gear.json', { method: 'PUT', body: '{}' }).then(() => localStorage.clear())")
    await b.go()
    await b.press("Altro")
    await b.press("Attrezzatura")
    await red(b, "the empty equipment")
    await b.press("+ telescopio")
    await number(b, "Nome", "RIFRATTORE 160")
    await number(b, "Diametro", "160")
    await number(b, "Focale", "1140")
    await red(b, "a telescope")
    await b.press("Fatto")
    for focal, field in (("31", "82"), ("9", "100")):
        await b.press("+ oculare")
        await number(b, "Focale", focal)
        await number(b, "Campo apparente", field)
        await b.press("Fatto")
    await b.press("+ barlow")
    await number(b, "Fattore", "2")
    await b.press("Fatto")
    await b.press("Componi un setup")  # there is only one telescope: it is chosen already
    told = lambda words: b.until(f"document.querySelector('#page .loud')?.innerText.includes({words!r})", 3)
    await b.press("Usa questo")
    await told("Prima scegli un oculare o una camera")  # it says what is missing, and there is a way back
    await b.press("Indietro")
    await b.press("Componi un setup")
    await b.press("31 mm 82°")
    await b.until("document.querySelector('#page h1 + p').innerText.startsWith('37 ingrandimenti, campo 2,2°, pupilla 4,4 mm')", 3)
    await b.press("2×")
    await b.until("document.querySelector('#page h1 + p').innerText.startsWith('74 ingrandimenti, campo 1,1°, pupilla 2,2 mm')", 3)
    await b.press("Senza")
    await red(b, "a setup")
    await b.picture("app-best-setup")
    await b.press("Usa questo")
    await b.until("document.querySelector('#page b')?.innerText === 'RIFRATTORE 160 + 31 mm 82°'", 3)
    await b.picture("app-best-gear")
    await b.js("localStorage.clear()")  # another phone
    await b.go()
    await b.press("Altro")
    await b.press("Attrezzatura")
    await b.until("document.querySelector('#page b')?.innerText === 'RIFRATTORE 160 + 31 mm 82°'", 3)
    assert not await b.js("fetch('/gear.json').then(a => a.headers.get('X-Nothing'))")
    print("equipment:", {k: len(v) if isinstance(v, list) else v for k, v in (await kept(b)).items()})
    # The camera is connected: it writes itself, and it is what looks now.
    await i.change(I, "FILTER_CCD_LIST", {"CCD Imager Simulator": True})
    await i.until(lambda: i.get(I, "CCD_INFO", "WIDTH"), 10, "the camera")
    await i.change(I, "CCD_LENS", {"FOCAL_LENGTH": 114.0})
    await b.until("document.querySelector('#page b')?.innerText === 'CCD Imager Simulator'", 5)
    print("with the camera:", await b.js("document.querySelector('#page .rows section').innerText"))
    assert (await kept(b))["cameras"][0]["width"] == i.get(I, "CCD_INFO", "WIDTH")
    # He looks through it all the same, when he says so, and takes the camera again.
    seen = lambda words: b.until(f"document.querySelector('#page b')?.innerText === {words!r}", 5)
    await b.press("RIFRATTORE 160 + 31 mm 82°")
    await b.press("Usa questo")
    await seen("RIFRATTORE 160 + 31 mm 82°")
    await red(b, "with the eye, a camera connected")
    await b.press("Passa alla camera")
    await seen("CCD Imager Simulator")
    # A setup for a camera: used when it is the one that is connected, and otherwise it says why not.
    await b.press("Componi un setup")
    await b.press("CCD Imager Simulator")
    await b.press("Usa questo")
    await i.until(lambda: i.get(I, "CCD_LENS", "FOCAL_LENGTH") == 114, 5, "the focal length")
    await seen("CCD Imager Simulator")
    await i.change(I, "FILTER_CCD_LIST", {"NONE": True})
    await seen("RIFRATTORE 160 + 31 mm 82°")
    await b.press("RIFRATTORE 160 + CCD Imager Simulator")
    await b.press("Usa questo")
    await told("CCD Imager Simulator non è collegata")
    await red(b, "a camera that is not there")
    await b.press("Indietro")
    await i.change(I, "FILTER_CCD_LIST", {"CCD Imager Simulator": True})
    await seen("CCD Imager Simulator")
    await b.js("""fetch('/gear.json').then(a => a.json()).then(g => fetch('/gear.json', { method: 'PUT', body: JSON.stringify({ ...g, cameras: [...g.cameras, { id: 90, name: 'ALTRA', width: 5000, height: 3000, pixel: 5 }],
        setups: [...g.setups, { id: 91, tube: g.tubes[0].id, camera: 90 }] }) })).then(() => document.dispatchEvent(new Event('visibilitychange')))""")
    await b.press("RIFRATTORE 160 + ALTRA")
    await b.press("Usa questo")
    await told("È collegata CCD Imager Simulator, e questo setup è per ALTRA")
    await b.press("Indietro")
    await seen("CCD Imager Simulator")
    await b.press("Chiudi")


async def best(i, b):
    await calm(i)
    await b.go()
    await b.press("Il meglio di stanotte")
    await b.until("document.querySelector('.best .up')", 5)
    rows = await b.js("[...document.querySelectorAll('.best h2, .best button:not(.with)')].map(e => e.innerText.replaceAll('\\n', ' | '))")
    print("tonight:", await b.js("document.querySelector('.best p').innerText"), *rows, sep="\n   ")
    assert 5 <= sum("|" in r for r in rows) <= 15
    await b.until("[...document.querySelectorAll('.best img')].slice(0, 5).every(e => e.complete && e.naturalWidth)", 5)
    await red(b, "the best")
    await b.picture("app-best-list")
    first = next(r for r in rows if " | M " in r).split(" | ")[0]  # one with a name of its own, which has pictures: a planet has none
    await b.press(first, ".best")
    await b.until(f"document.querySelector('.object h1')?.innerText === {first!r}", 3)
    await b.until("[...document.querySelectorAll('.strip img')].some(e => e.complete && e.naturalWidth)", 5)
    print("object:", (await b.js("document.querySelector('#page').innerText")).replace("\n", " | "))
    await red(b, "an object")
    await b.picture("app-best-object")


async def drawn(b):
    """How large the frame is in the sky, in degrees, both ways: from what the engine is told to draw."""
    return await b.worker("""(() => {
      const { setData } = border; let told;
      border.setData = data => { told = data; setData(data); };
      drawFrame();
      border.setData = setData;
      const last = told.features[0].geometry.coordinates[0].map(([ra, dec]) => stel.s2c(ra * D, dec * D).slice(0, 3)), far = (a, b) => 2 * Math.asin(Math.hypot(...a.map((x, i) => x - b[i])) / 2) / D;
      return last.length === 5 ? [far(last[0], last[1]), far(last[1], last[2])] : [far(last[0], last[24]), far(last[12], last[36])];
    })()""")


async def frame(i, b):
    await calm(i)
    await b.go()
    await i.change(I, "CCD_LENS", {"FOCAL_LENGTH": 114.0})
    await b.press("Cerca")
    await b.press("M", "#page"); await b.press("4", "#page"); await b.press("5", "#page")
    await b.press("Pleiadi", "#page")
    await b.vai()
    await b.until("document.querySelector('#card p')?.innerText === 'Puntato su'", 60)
    await b.worker("core.fov = 4 * Math.PI / 180, wake(3000)")
    await asyncio.sleep(3)
    await b.picture("app-best-frame")
    long, short = await drawn(b)
    wide, high = (i.get(I, "CCD_INFO", side) * i.get(I, "CCD_INFO", "PIXEL_SIZE") / 1000 / 1140 * 57.2958 for side in ("WIDTH", "HEIGHT"))
    print(f"the camera sees {wide:.2f} x {high:.2f} degrees, drawn {long:.2f} x {short:.2f}")
    assert abs(long / wide - 1) < 0.06 and abs(short / high - 1) < 0.06
    # Without the camera it is the circle of the eyepiece; and a finger inside it still finds the star below.
    await i.change(I, "FILTER_CCD_LIST", {"NONE": True})
    await b.js("""fetch('/gear.json', { method: 'PUT', body: JSON.stringify({ tubes: [{ id: 1, name: '', aperture: 160, focal: 1140 }],
        eyepieces: [{ id: 2, name: '', focal: 13, stop: 17.6 }], setups: [{ id: 3, tube: 1, eyepiece: 2 }], eye: 3 }) }).then(() => document.dispatchEvent(new Event('visibilitychange')))""")
    await b.until("JSON.parse(localStorage.stargazer).gear?.eye === 3", 5)
    await asyncio.sleep(2)
    await b.picture("app-best-circle")
    long, short = await drawn(b)
    print(f"the eyepiece sees {17.6 / 1140 * 57.2958:.2f} degrees, drawn {long:.2f} x {short:.2f}")
    assert abs(long / (17.6 / 1140 * 57.2958) - 1) < 0.06 and abs(short / long - 1) < 0.06
    middle = await b.js("(() => { const r = document.querySelector('#sky').getBoundingClientRect(); return [r.width / 2, r.height * 0.4]; })()")
    await b.tap(*middle)
    await b.until("document.querySelector('#card h1').innerText !== 'Che cosa guardiamo?'", 3)
    print("a finger inside:", await b.js("document.querySelector('#card h1').innerText"))


PARTS = {"gear": gear, "best": best, "frame": frame}


async def main():
    async with Indigo("best") as i:
        for part in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await PARTS[part](i, b)
                assert not b.errors, b.errors
            print(part, "good")


if __name__ == "__main__":
    asyncio.run(main())
