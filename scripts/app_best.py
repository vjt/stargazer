#!/usr/bin/env python3
"""Tonight's best, the page of an object and the equipment, in a phone-sized browser, against the simulators.

usage: app_best.py [PART ...]     parts: gear, best, back, frame   (all of them if none is given)

  gear    a telescope, eyepieces and a Barlow lens are written with our own keys, a setup is put together, and another phone finds it
  best    the list is in the order of the night; an object has its pictures, its numbers and its curve; Go sends the telescope there
  back    from a page under a page the button at the bottom goes back to the one before, where he had scrolled it; from the first page it closes
  frame   what the camera sees, and what the eyepiece sees, is drawn in the sky as large as it is, where the telescope looks; the same in dashes where he looks, when that is another place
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


async def writing(b):
    """A name as on every phone: a capital first, then small letters, and a caret that goes where a finger says."""
    name = lambda: b.js("document.querySelector('.name').innerText")
    label = "[...document.querySelectorAll('.rows section')].find(s => s.querySelector('h2')?.innerText === 'Nome')"
    async def keys(*names):
        for k in names:
            await b.press(k, ".keys")
    await b.js(label + ".querySelector('button').click()")
    await b.until("document.querySelector('.keys')", 2)
    await keys("T", "e", "c", "spazio", "1")
    assert await name() == "Tec 1", await name()
    left, right, last = await b.js("[document.querySelector('.caret').getBoundingClientRect().left, document.querySelector('.name').lastElementChild === document.querySelector('.caret'), [...document.querySelectorAll('.name span')].at(-1).getBoundingClientRect().right]")
    assert right and abs(left - last) < 3, (left, right, last)
    await red(b, "a name")
    await b.picture("app-best-name")
    await keys("⇧", "⇧", "F", "L", "⇪", "o")
    assert await name() == "Tec 1FLo", await name()
    at = await b.js("(() => { const r = document.querySelectorAll('.name span')[2].getBoundingClientRect(); return [r.right - 2, r.top + r.height / 2]; })()")
    await b.tap(*at)  # after the c
    await keys("⌫", "k")
    assert await name() == "Tek 1FLo", await name()
    await keys(*"⌫⌫⌫⌫⌫")
    assert await name() == " 1FLo", await name()  # before the caret there is nothing more
    await b.tap(*await b.js("(() => { const r = [...document.querySelectorAll('.name span')].at(-1).getBoundingClientRect(); return [r.right - 2, r.top + r.height / 2]; })()"))
    await keys(*"⌫⌫⌫⌫⌫", "⇧", *"RIFRATTORE", "spazio", *"160")
    await b.press("Salva")
    await b.until("document.querySelector('#page h1')?.innerText === 'RIFRATTORE 160'", 3)
    print("a name: capitals, small letters, and the caret")


async def delete(b, yes="Sì, elimina"):
    """"Elimina" asks first, and a finger that presses twice in the same place deletes nothing."""
    words, things = "document.querySelector('#page').innerText", lambda g: sum(len(v) for v in g.values() if isinstance(v, list))
    before = await kept(b)
    await b.js("[...document.querySelectorAll('#page button')].find(e => e.innerText === 'Elimina').scrollIntoView({ block: 'center' })")
    at = await b.js("(() => { const r = [...document.querySelectorAll('#page button')].find(e => e.innerText === 'Elimina').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.height]; })()")
    await b.tap(*at[:2])
    await b.until(f"{words}.includes({yes!r})", 2)
    await red(b, "the question before something goes")
    await b.picture("app-best-delete")
    under = [await b.js(f"document.elementFromPoint({at[0]}, {at[1] + part * at[2]}).innerText") for part in (-0.45, 0, 0.45)]
    assert under == ["No, tienilo"] * 3, under  # wherever on "Elimina" the finger is
    await b.tap(*at[:2])
    await b.until(f"{words}.includes('Elimina')", 2)
    assert await kept(b) == before
    await b.press("Elimina")
    await b.press(yes)
    await b.until(f"{words}.includes('Componi un setup')", 3)
    assert things(await kept(b)) == things(before) - 1
    print("deleted, after the question:", yes)


async def gear(i, b):
    await calm(i)
    await i.change(I, "FILTER_CCD_LIST", {"NONE": True})
    await b.go()
    await b.js("fetch('/gear.json', { method: 'PUT', body: '{}' }).then(() => localStorage.clear())")
    await b.go()
    await b.press("Menu")
    await b.press("Attrezzatura")
    await red(b, "the empty equipment")
    await b.press("+ telescopio")
    await writing(b)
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
    await delete(b)
    await b.press("Componi un setup")
    await b.press("31 mm 82°")
    await b.press("Usa questo")
    await b.until("document.querySelector('#page b')?.innerText === 'RIFRATTORE 160 + 31 mm 82°'", 3)
    await b.picture("app-best-gear")
    await b.js("localStorage.clear()")  # another phone
    await b.go()
    await b.press("Menu")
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
    await b.press("Usa CCD Imager Simulator")
    await seen("CCD Imager Simulator")
    # A setup for a camera that is connected, and then not: its frame stays in the sky, and the words say that it is not there.
    await b.press("Componi un setup")
    await b.press("CCD Imager Simulator")
    await b.press("Usa questo")
    await i.until(lambda: i.get(I, "CCD_LENS", "FOCAL_LENGTH") == 114, 5, "the focal length")
    await seen("CCD Imager Simulator")
    await i.change(I, "CCD_LENS", {"FOCAL_LENGTH": 50.0})
    await i.change(I, "FILTER_CCD_LIST", {"NONE": True})
    await seen("RIFRATTORE 160 + 31 mm 82°")
    await b.press("RIFRATTORE 160 + CCD Imager Simulator")
    await b.press("Usa questo")
    await seen("RIFRATTORE 160 + CCD Imager Simulator")
    now = "document.querySelector('#page .rows section').innerText"
    await b.until(f"{now}.includes('CCD Imager Simulator non è collegata')", 3)
    print("without its camera:", (await b.js(now)).replace("\n", " / "))
    await red(b, "a camera that is not there")
    await b.picture("app-best-away")
    sees = {k: v for k, v in (await kept(b))["cameras"][0].items()}
    wide, drawn = (sees["width"] * sees["pixel"] / 1000 / 1140 * 57.2958 * 60, await b.worker("frame"))
    assert abs(drawn["width"] / wide - 1) < 0.01 and not drawn.get("round"), (drawn, wide)
    await b.shut()
    await b.until("document.querySelector('#view').innerText.includes('Camera non collegata')", 2)
    await b.worker("core.fov = 2 * D, wake(2000), 0")
    await asyncio.sleep(2)
    await b.picture("app-best-away-sky")
    # No pictures with it. Connected from the page, as he does it, it is the one in use, and INDIGO computes with the focal length of the setup.
    await b.press("Menu")
    await b.press("Foto")
    await b.until("document.querySelector('#page h1')?.innerText === 'Quale camera fa le foto?'", 3)
    await b.press("CCD Imager Simulator", "#page")
    await i.until(lambda: i.get(I, "CCD_LENS", "FOCAL_LENGTH") == 114, 20, "the focal length of the setup")
    await b.shut()
    await b.until("!document.querySelector('#view').innerText.includes('non collegata')", 3)
    await b.press("Menu")
    await b.press("Attrezzatura")
    await seen("CCD Imager Simulator")
    # Another camera than the connected one: the same, until he takes the connected one.
    await b.js("""fetch('/gear.json').then(a => a.json()).then(g => fetch('/gear.json', { method: 'PUT', body: JSON.stringify({ ...g, cameras: [...g.cameras, { id: 90, name: 'ALTRA', width: 5000, height: 3000, pixel: 5 }],
        setups: [...g.setups, { id: 91, tube: g.tubes[0].id, camera: 90 }] }) })).then(() => document.dispatchEvent(new Event('visibilitychange')))""")
    await b.press("RIFRATTORE 160 + ALTRA")
    await b.press("Usa questo")
    await seen("RIFRATTORE 160 + ALTRA")
    await b.until(f"{now}.includes('ALTRA non è collegata') && {now}.includes('È collegata CCD Imager Simulator')", 3)
    await b.press("Usa CCD Imager Simulator")
    await seen("CCD Imager Simulator")
    await b.press("RIFRATTORE 160")
    await b.press("Elimina")
    await b.until("document.querySelector('#page').innerText.includes('Sì, elimina: 3 setup resteranno senza')", 2)
    await b.press("No, tienilo")
    await b.press("Fatto")
    await b.press("9 mm 100°")
    await delete(b)
    await b.press("31 mm 82°")
    await delete(b, "Sì, elimina: un setup resterà senza")
    await b.shut()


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


async def back(i, b):
    await calm(i)
    await b.go()
    async def below(*words):
        seen = await b.js("[...document.querySelectorAll('nav button')].map(e => e.innerText)")
        assert seen == list(words), (seen, words)
    title = lambda words: b.until(f"[...document.querySelectorAll('#sheet h1, #sheet h2')].some(e => e.innerText === {words!r})", 5)
    await below("Cerca", "STOP", "Menu")
    await b.press("Menu")
    await below("Cerca", "STOP", "Chiudi")
    await b.press("Il meglio di stanotte", "#page")
    await b.until("document.querySelector('.best .up')", 5)
    await below("Cerca", "STOP", "Indietro")
    last = "[...document.querySelectorAll('.best button:not(.with)')].at(-1)"
    await b.js(f"{last}.scrollIntoView({{ block: 'center' }})")
    down = await b.js("document.querySelector('#sheet .rows, #sheet .list').scrollTop")
    assert down > 100, down
    await b.js(f"{last}.click()")
    await b.until("document.querySelector('.object h1')", 5)
    await below("Cerca", "STOP", "Indietro")
    await b.picture("app-best-back")
    await b.press("Indietro", "nav")
    await b.until("document.querySelector('.best .up')", 5)
    again = await b.js("document.querySelector('#sheet .rows, #sheet .list').scrollTop")
    assert abs(again - down) < 2, f"the list was at {down}, and comes back at {again}"
    await b.press("Indietro", "nav")
    await title("Posizione")
    await below("Cerca", "STOP", "Chiudi")
    print("the object, the list where it was, the menu")
    await b.press("Foto", "#page")
    for tab in ("Guida", "Sposta"):  # beside each other: the way does not grow
        await b.press(tab, ".tabs")
    await b.press("Indietro", "nav")
    await title("Posizione")
    await b.press("Attrezzatura", "#page")
    await b.press("Cerca", "nav")  # begins anew
    await below("Chiudi", "STOP", "Menu")
    await b.press("Chiudi", "nav")
    await below("Cerca", "STOP", "Menu")
    assert await b.js("document.querySelector('#page').hidden")
    print("the tabs are one step, a search begins anew")


async def drawn(b):
    """What the engine was told to draw: how large the frame is, in degrees, both ways; how far its middle is from where the telescope looks;
    how many dashes there are, and how far the middle of those is from the middle of the screen, which is so many degrees from the telescope.
    And how many points of the screen around its middle are lit by that, and by nothing else."""
    return await b.worker("""(() => {
      const unit = v => { const n = Math.hypot(...v.slice(0, 3)); return v.slice(0, 3).map(x => x / n); };
      const far = (a, b) => 2 * Math.asin(Math.hypot(...unit(a).map((x, i) => x - unit(b)[i])) / 2) / D;
      const inner = list => list.flatMap(p => p.slice(0, 2)).map(([ra, dec]) => stel.s2c(ra * D, dec * D).slice(0, 3)), mean = list => list.reduce((s, v) => s.map((x, i) => x + v[i]), [0, 0, 0]);
      const whole = inner(edges.whole).filter((_, i) => i % 2 === 0), dashes = inner(edges.dashes);
      const screen = stel.convertFrame(core.observer, 'OBSERVED', 'ICRF', stel.s2c(core.observer.yaw, core.observer.pitch)), scope = vector(telescope);
      const told = [...(frame.round ? [far(whole[0], whole[24]), far(whole[12], whole[36])] : [far(whole[0], whole[12]), far(whole[12], whole[24])]),
        far(mean(whole), scope), dashes.length / 2, dashes.length ? far(mean(dashes), screen) : 0, far(screen, scope)];
      const gl = stel.canvas.getContext('webgl'), side = Math.round(size.width * size.dpr / 3), had = frame;
      const lit = () => { draw(); const dots = new Uint8Array(side * side * 4);
        gl.readPixels((size.width * size.dpr - side) / 2, Math.round(stel.canvas.height * (0.5 + 0.2 * size.width / size.height) - side / 2), side, side, 6408, 5121, dots);
        return dots.filter((v, i) => i % 4 === 0 && v > 150).length; };
      const on = lit(); frame = null; const off = lit(); frame = had; draw();
      return [...told, on - off];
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
    long, short, off, dashes, *_ = await drawn(b)
    wide, high = (i.get(I, "CCD_INFO", side) * i.get(I, "CCD_INFO", "PIXEL_SIZE") / 1000 / 1140 * 57.2958 for side in ("WIDTH", "HEIGHT"))
    print(f"the camera sees {wide:.2f} x {high:.2f} degrees, drawn {long:.2f} x {short:.2f}")
    assert abs(long / wide - 1) < 0.06 and abs(short / high - 1) < 0.06
    assert off < 0.01 and dashes == 0, (off, dashes)
    # The sky is dragged: the frame stays on the telescope, and the same one in dashes in the middle of the screen; the button takes it away again.
    await b.worker("core.fov = 4 * Math.PI / 180, wake(1000)")
    await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": 300, "y": 250}])
    for n in range(1, 11):
        await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": 300 - 9 * n, "y": 250 + 2 * n}])
        await asyncio.sleep(0.05)
    await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    await asyncio.sleep(2)
    await b.picture("app-best-aside")
    *_, off, dashes, middle, away, lit = await drawn(b)
    print(f"dragged: {dashes:.0f} dashes, {middle:.3f} degrees from the middle of the screen, which is {away:.1f} from the telescope; the whole frame {off:.3f} from the telescope; {lit} points of the screen")
    assert dashes == 24 and middle < 0.01 and off < 0.01 and away > 0.5 and lit > 100
    await b.js("document.getElementById('center').click()")
    await asyncio.sleep(3)
    *_, off, dashes, _, away, _ = await drawn(b)
    assert dashes == 0 and away < 0.05, (dashes, away)
    # Without the camera it is the circle of the eyepiece; and a finger inside it still finds the star below.
    await i.change(I, "FILTER_CCD_LIST", {"NONE": True})
    await b.js("""fetch('/gear.json', { method: 'PUT', body: JSON.stringify({ tubes: [{ id: 1, name: '', aperture: 160, focal: 1140 }],
        eyepieces: [{ id: 2, name: '', focal: 13, stop: 17.6 }], setups: [{ id: 3, tube: 1, eyepiece: 2 }], eye: 3 }) }).then(() => document.dispatchEvent(new Event('visibilitychange')))""")
    await b.until("JSON.parse(localStorage.stargazer).gear?.eye === 3", 5)
    await asyncio.sleep(2)
    await b.picture("app-best-circle")
    long, short, off, dashes, *_ = await drawn(b)
    print(f"the eyepiece sees {17.6 / 1140 * 57.2958:.2f} degrees, drawn {long:.2f} x {short:.2f}")
    assert abs(long / (17.6 / 1140 * 57.2958) - 1) < 0.06 and abs(short / long - 1) < 0.06
    middle = await b.js("(() => { const r = document.querySelector('#sky').getBoundingClientRect(); return [r.width / 2, r.height * 0.4]; })()")
    await b.tap(*middle)
    await b.until("document.querySelector('#card h1').innerText !== 'Che cosa guardiamo?'", 3)
    print("a finger inside:", await b.js("document.querySelector('#card h1').innerText"))


PARTS = {"gear": gear, "best": best, "back": back, "frame": frame}


async def main():
    async with Indigo("best") as i:
        for part in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await PARTS[part](i, b)
                assert not b.errors, b.errors
            print(part, "good")


if __name__ == "__main__":
    asyncio.run(main())
