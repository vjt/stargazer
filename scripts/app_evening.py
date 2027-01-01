#!/usr/bin/env python3
"""The evening after "Vai", in a phone-sized browser, with a finger: guiding and pictures, against the simulators.

usage: app_evening.py [PART ...]     (all of them if none is given)

  learn     choose the devices, the focus, two minutes of calibration, and it guides; the parts after it need this one once
  focus     the focus of the guide camera is turned, with pictures as the true one gave them: no star, a faint disc 180 points wide, smaller and
            smaller; exposure and gain; "Guida" and "Vai" while pictures run that somebody else has started
  guide     one press and it guides; the graph against INDIGO and against its log, a setting changed, the page loaded again,
            another star with a tap, a star that is lost and comes back, the end
  pictures  a trial, a series, the phone away and back in the middle of it, how far the stars moved
  between   the stars moved on purpose between two pictures: when it is on by itself, its cost before the start, off and on by hand
  last      the end after the picture that is being taken: with the phone there and away, during a dither, and with a STOP after it
  middle    a new Vai, a park and a STOP while pictures are taken
  light     both pages at work, night and day: only red at night, buttons large enough, STOP where it always is
  cables    the guide camera goes away during a series, then the main one: what every page says
  trouble   no star, a star lost while it learns, a calibration that fails, other pulses, an object that sinks; after it, learn again
Pictures go to docs/screenshots/app-*.jpg. Each part ends with "good" or stops with what the page said.
"""
import asyncio
import json
import math
import sys

import aiohttp

from app_browser import Phone
from app_walk import SMALL, STOP_ON_TOP, calm, not_red, state, up
from indigo import URL, Indigo
from mount import M, slew_to
from setup import setup

G, I = "Guider Agent", "Imager Agent"
CAMERA, MAIN = "CCD Guider Simulator", "CCD Imager Simulator"
HTTP = URL.replace("ws", "http", 1).rstrip("/")
PLANETS = ("Luna", "Giove", "Marte", "Venere", "Saturno", "Urano", "Nettuno")


async def says(b, words, seconds):
    """Waits for these words in the box that says how it goes; returns all of it."""
    await b.until(f"document.querySelector('.verdict')?.innerText.includes({words!r})", seconds)
    return (await b.js("document.querySelector('.verdict').innerText")).replace("\n", " / ")


async def go_to(b, number=0, least=30):
    """Vai, with a finger, to the first, second... of the things that are high."""
    target = [n for n, h in await up(b) if h > least and n not in PLANETS][number]
    await b.press("Cerca")
    await b.press(target, "#page")
    await b.vai()
    return target


async def arrived(b):
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 45)


async def away(b, seconds):
    """The phone in a pocket: the page goes out of sight, and comes back. Returns what it said meanwhile."""
    await b.js("Object.defineProperty(document, 'hidden', { configurable: true, get: () => window.away }); window.away = true; document.dispatchEvent(new Event('visibilitychange'))")
    said = (await b.js("document.querySelector('.verdict').innerText")).replace("\n", " / ")
    await asyncio.sleep(seconds)
    await b.js("window.away = false; document.dispatchEvent(new Event('visibilitychange'))")
    return said


async def bare(i):
    """As INDIGO is the first time: no camera chosen, its own settings."""
    await calm(i)
    await i.change(G, "AGENT_GUIDER_SETTINGS", {"STACK": 1.0, "I_GAIN_RA": 0.5, "I_GAIN_DEC": 0.5})
    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": 8.5, "IMAGE_RA_OFFSET": 0.0, "IMAGE_DEC_OFFSET": 0.0})
    for agent, name in ((G, "FILTER_CCD_LIST"), (G, "FILTER_GUIDER_LIST"), (I, "FILTER_CCD_LIST")):
        await leave(i, agent, name)


async def leave(i, agent, name):
    await i.change(agent, name, {"NONE": True})
    await i.until(lambda: i.get(agent, name, "NONE") and i.state(agent, name) == "Ok", 10, name)


async def ready(i, b):
    """Arrived at something, with everything chosen in the part before."""
    await calm(i)
    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": 8.5})
    await b.go()
    await state(b, "Parcheggiato", 5)
    print("goes to", await go_to(b))
    await arrived(b)


def stat(i, item):
    return i.get(G, "AGENT_GUIDER_STATS", item)


# Added to the page by this test: remembers what is drawn on the graph, so that the lines themselves can be compared.
PEN = """(() => {
  const ink = CanvasRenderingContext2D.prototype, path = [];
  for (const name of ['beginPath', 'moveTo', 'lineTo', 'fillText']) {
    const real = ink[name];
    ink[name] = function (...args) {
      if (this.canvas.className === 'graph') {
        if (name === 'beginPath') path.length = 0;
        else if (name === 'fillText') (window.drawn ??= {})[args[0].split(' ')[0]] = { scale: Number(args[0].match(/±([\\d.]+)/)[1]), path: path.slice(), width: this.canvas.clientWidth, height: this.canvas.clientHeight };
        else path.push(args);
      }
      return real.apply(this, args);
    };
  }
})()"""


async def drawn(b):
    """The two lines of the graph, read back from the pen: a list of errors in arc seconds for each axis."""
    d = await b.js("window.drawn")
    lines = {}
    for n, (axis, name) in enumerate((("ra", "Est-ovest"), ("dec", "Nord-sud"))):
        room, scale = d[name]["height"] / 2, d[name]["scale"]
        lines[axis] = [(room * (n + 0.5) - y) * scale / (room / 2 - 4) for _, y in d[name]["path"]]
    return lines


async def compare(i, b, what):
    """The lines on the page against INDIGO's log, point by point, and the error that it says against the one of INDIGO."""
    async with aiohttp.ClientSession() as http, http.get(HTTP + "/guiding") as r:
        log = [[float(x) for x in l.split(",")[5:7]] for l in (await r.text()).splitlines() if l[:2] == '"2']
    lines = await drawn(b)
    n = len(lines["ra"])
    late = min(range(3), key=lambda k: abs(lines["ra"][-1] - log[-1 - k][0]))  # a picture may have come between the two readings
    theirs = log[len(log) - late - n:len(log) - late]
    off = max(max(abs(a - t[0]), abs(d - t[1])) for a, d, t in zip(lines["ra"], lines["dec"], theirs))
    print(f"{what}: {n} points drawn, {len(log)} in the log, the largest difference {off:.6f} arc seconds")
    assert len(theirs) == n >= min(len(log), 200) - 2 and off < 1e-3
    said = await b.js("document.querySelector('.verdict p').innerText")
    ours = float(said.split(" di ")[1].split("″")[0].replace(",", "."))
    indigo = math.hypot(stat(i, "RMSE_RA_S_ST"), stat(i, "RMSE_DEC_S_ST"))
    last = [math.hypot(*(math.sqrt(sum(t[k] ** 2 for t in log[-m:]) / m) for k in (0, 1))) for m in (min(len(log), 60),)]
    print(f"  it says {said!r}; INDIGO {indigo:.2f}; our own sum over the last lines of the log {last[0]:.2f}")
    assert abs(ours - indigo) < 0.15


async def begin(b):
    """It guides. The first time of an evening the focus comes before."""
    await b.until("document.querySelector('.verdict button')", 10)
    if "si comincia dal fuoco" in await b.js("document.querySelector('.verdict').innerText"):
        await b.press("Metti a fuoco", ".verdict")
        await b.until("document.querySelector('.verdict button.main')?.innerText === 'Guida' && !document.querySelector('.verdict button.main').disabled", 15)
    await b.press("Guida", ".verdict")


async def learn(i, b):
    loop = asyncio.get_running_loop()
    await bare(i)
    await b.go()
    await state(b, "Parcheggiato", 5)
    print("goes to", await go_to(b))
    await arrived(b)
    await b.picture("app-30-arrived")
    await b.press("Guida", "#acts")
    await says(b, "Quale camera guida?", 3)
    await b.picture("app-31-which")
    await b.press(CAMERA, "#page")
    await says(b, "Chi muove la montatura?", 15)
    await b.press(CAMERA + " (guider)", "#page")
    print("ready:", await says(b, "Non guida", 15))
    await b.picture("app-32-ready")

    await begin(b)
    start, step = loop.time(), None
    while not i.get(G, "AGENT_START_PROCESS", "GUIDING"):
        assert loop.time() < start + 200, ("the calibration does not end", await b.words(), i.get("Keeper", "REFUSED"), i.get(G, "AGENT_START_PROCESS"))
        said = (await b.js("document.querySelector('.verdict').innerText")).split("\n")
        if said[0] != step and said[0].startswith("Impar"):
            step = said[0]
            print(f"  {loop.time() - start:5.1f} s:", " / ".join(x for x in said if x))
            if "4 di" in step:
                await b.picture("app-33-calibrating")
        await asyncio.sleep(0.3)
    print(f"it guides after {loop.time() - start:.0f} s")
    await asyncio.sleep(25)
    await compare(i, b, "live")
    await b.picture("app-34-guiding")

    settings = i.get(G, "AGENT_GUIDER_SETTINGS")["items"]
    assert settings["STACK"]["value"] == 10 and settings["I_GAIN_RA"]["value"] == 0.5 and i.get(G, "AGENT_PROCESS_FEATURES", "ENABLE_LOGGING")


# The raw pictures of the guide camera in the page's readers, made there: a flat sky of 8 bits with the noise and the hot points of a true evening
# (docs/findings.md), and one star, `blur` points wide, whose light is always the same. INDIGO goes on seeing its simulated stars.
RAW = """(() => {
  const W = 1280, H = 960, real = fetch, grain = new Float32Array(W * H), hot = Array.from({ length: 1500 }, () => [Math.floor(Math.random() * W * H), 2 * Math.random() ** -0.8]);
  for (let i = 0; i < W * H; i += 2) { const r = 0.7 * Math.sqrt(-2 * Math.log(1 - Math.random())), a = 2 * Math.PI * Math.random(); grain[i] = r * Math.cos(a); grain[i + 1] = r * Math.sin(a); }
  globalThis.blur = 0;
  fetch = async (path, ...rest) => {
    if (!String(path).includes('.raw')) return real(path, ...rest);
    const file = new ArrayBuffer(12 + W * H), dots = new Uint8ClampedArray(file, 12), light = new Float32Array(W * H), from = Math.floor(Math.random() * W * H);
    new Uint32Array(file, 0, 3).set([0x31574152, W, H]);
    for (let y = 0; blur && y < H; y++) for (let x = 0; x < W; x++) {
      const d = Math.hypot(x - 850.3, y - 400.6);
      light[y * W + x] = blur < 6 ? 30000 * 0.8825 / blur ** 2 * Math.exp(-2.7726 * d * d / blur ** 2) : d < blur / 2 ? 30000 / (0.7854 * blur ** 2) : 0;
    }
    for (const [n, high] of hot) light[n] += high;
    for (let i = 0; i < W * H; i++) dots[i] = 15.955 + grain[(i + from) % (W * H)] + light[i];
    return new Response(file);
  };
})()"""

LOOKS = "document.querySelector('.wide:not([hidden])')"


async def focus(i, b):
    loop = asyncio.get_running_loop()
    await ready(i, b)
    await b.press("Guida", "#acts")
    await says(b, "Non guida", 5)
    for reader in b.readers:
        await b.worker(RAW, reader)

    async def turned(to, last=None):
        """The knob is turned. Returns the number when it is another one, what the page says of it, whether it lets him guide, and how long that took."""
        for reader in b.readers:
            await b.worker(f"blur = {to}", reader)
        start = loop.time()
        while True:
            said = [x for x in (await b.js("document.querySelector('.wide').innerText")).split("\n") if x]
            number = float(said[0].replace(",", ".")) if said and said[0][0].isdigit() else None
            if number is None and not to and said[:1] == ["Nessuna stella"] or number and (last is None or abs(number / last - 1) > 0.1):
                return number, " / ".join(said), not await b.js("document.querySelector('.verdict button.main').disabled"), loop.time() - start
            assert loop.time() < start + 20, said
            await asyncio.sleep(0.05)

    await b.press("Metti a fuoco", ".verdict")
    await b.until(LOOKS, 5)
    assert i.get(G, "AGENT_START_PROCESS", "PREVIEW")
    _, said, can, _ = await turned(0)
    print("only hot points:", said, "/ Guida" if can else "/ no Guida")
    assert not can
    await b.picture("app-38-focus-none")
    last = None
    for wide, word in ((180, None), (90, "Meglio"), (40, "Meglio"), (16, "Meglio"), (5, "Meglio"), (2.5, "Meglio"), (30, "Peggio")):
        number, said, can, late = await turned(wide, last)
        print(f"  a star {wide} points wide: {said}; {'Guida' if can else 'no Guida'}; seen after {late:.1f} s")
        assert not word or word in said, said
        assert can == (number <= 1.8 * i.get(G, "AGENT_GUIDER_SELECTION", "RADIUS"))
        last = number
        if wide in (180, 2.5):
            await b.picture("app-39-focus-wide" if wide == 180 else "app-40-focus-sharp")
            assert not_red((await b.call("Page.captureScreenshot", format="png"))["data"]) < 70, "only red at night"
    assert not await b.js(SMALL), await b.js(SMALL)
    low = await b.js("(() => { document.querySelector('.rows').scrollTop = 0; const r = document.querySelector('.sets button').getBoundingClientRect(); return [r.bottom, document.querySelector('nav').getBoundingClientRect().top]; })()")
    assert low[0] <= low[1], f"the exposure is out of sight: {low}"

    before = {x: i.get(G, p, x) for p, x in (("AGENT_GUIDER_SETTINGS", "EXPOSURE"), ("CCD_GAIN", "GAIN"))}
    for n in (1, 2):
        await b.press("+", f".sets section:nth-child({n})")
    await i.until(lambda: i.get(G, "AGENT_GUIDER_SETTINGS", "EXPOSURE") == before["EXPOSURE"] + 0.5 and i.get(G, "CCD_GAIN", "GAIN") > before["GAIN"], 5, "exposure and gain")
    print(f"longer and with more gain, while it looks: {before} -> {i.get(G, 'AGENT_GUIDER_SETTINGS', 'EXPOSURE')}, {i.get(G, 'CCD_GAIN', 'GAIN')}")
    for n in (1, 2):
        await b.press("−", f".sets section:nth-child({n})")
    await i.until(lambda: i.get(G, "AGENT_GUIDER_SETTINGS", "EXPOSURE") == before["EXPOSURE"] and i.get(G, "CCD_GAIN", "GAIN") == before["GAIN"], 5, "both back")
    await b.press("Basta", ".verdict")
    await says(b, "Non guida", 5)
    assert i.state(G, "AGENT_START_PROCESS") == "Ok"

    # What kept the owner from guiding: pictures that somebody else has started.
    await i.change(G, "AGENT_START_PROCESS", {"PREVIEW": True})
    await b.until(LOOKS, 5)
    for reader in b.readers:
        await b.worker("blur = 2.5", reader)
    await b.until("!document.querySelector('.verdict button.main').disabled", 15)
    await b.press("Guida", ".verdict")
    print("pictures that somebody else has started: the page shows them, and Guida ends them:", await says(b, "La stella balla", 40))
    await b.press("Basta guidare", ".verdict")
    await says(b, "Non guida", 5)
    await i.change(G, "AGENT_START_PROCESS", {"PREVIEW": True})
    await b.until(LOOKS, 5)
    await b.press("Chiudi")
    print("  and so does Vai, to", await go_to(b, 2))
    await arrived(b)
    assert i.state(G, "AGENT_START_PROCESS") == "Ok"


async def guide(i, b):
    loop = asyncio.get_running_loop()
    await ready(i, b)
    await b.press("Guida", "#acts")
    print("a calibration is there:", await says(b, "Non guida", 5))
    await b.press("Guida", ".verdict")
    start = loop.time()
    await says(b, "Guida bene", 20)
    print(f"it guides after {loop.time() - start:.1f} s, without a new calibration")
    await asyncio.sleep(15)
    await compare(i, b, "live")

    await b.press("+", ".sets section:nth-child(1)")
    await i.until(lambda: i.get(G, "AGENT_GUIDER_SETTINGS", "I_GAIN_RA") == 0.75 and i.get(G, "AGENT_GUIDER_SETTINGS", "I_GAIN_DEC") == 0.75, 3, "the setting")
    await b.picture("app-35-settings")
    await b.press("−", ".sets section:nth-child(1)")
    await i.until(lambda: i.get(G, "AGENT_GUIDER_SETTINGS", "I_GAIN_RA") == 0.5, 3, "the setting back")
    print("a setting changed and changed back while it guides")

    await b.drawn()
    await b.call("Page.reload")
    await state(b, "Guida", 10)
    await b.press("Guida", "#acts")
    await b.until("document.querySelector('.graph:not([hidden])') && window.drawn", 10)
    await compare(i, b, "loaded again")
    print("away; the page says:", await away(b, 10))
    await says(b, "Guida bene", 5)
    await asyncio.sleep(1)
    await compare(i, b, "back after ten seconds")

    where = i.get(G, "AGENT_GUIDER_SELECTION", "X"), i.get(G, "AGENT_GUIDER_SELECTION", "Y")
    others = [[float(x) for x in s["label"].strip("[]").split(",")] for k, s in i.get(G, "AGENT_GUIDER_STARS")["items"].items() if k != "REFRESH"]
    star = next(s for s in others if math.dist(s, where) > 200 and 200 < s[0] < 1400 and 200 < s[1] < 1000)
    await b.js("document.querySelector('.view').scrollIntoView()")
    box = await b.js("(() => { const r = document.querySelector('.view').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
    scale = min(box[2] / 1600, box[3] / 1200)
    await b.tap(box[0] + box[2] / 2 + (star[0] - 800) * scale + 5, box[1] + box[3] / 2 + (star[1] - 600) * scale - 5)  # a finger is not that exact
    await i.until(lambda: math.dist((i.get(G, "AGENT_GUIDER_SELECTION", "X"), i.get(G, "AGENT_GUIDER_SELECTION", "Y")), star) < 8, 10, "the other star")
    await i.until(lambda: stat(i, "FRAME") < 3, 10, "a new count")
    await i.until(lambda: stat(i, "FRAME") > 8 and i.get(G, "AGENT_START_PROCESS", "GUIDING"), 25, "the guiding of the other star")
    print(f"a tap: from the star at {where[0]:.0f}, {where[1]:.0f} to the one at {star[0]:.0f}, {star[1]:.0f}, without a new calibration")
    await compare(i, b, "after the tap")

    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": -2.0})
    start = loop.time()
    print(f"no more stars: {await says(b, 'Stella persa', 15)} (after {loop.time() - start:.1f} s)")
    await b.picture("app-36-lost")
    await b.press("Chiudi")
    print("  on the sky:", await b.js("document.querySelector('#alarm').innerText"))
    await b.picture("app-37-lost-sky")
    await b.press("Guida", "#acts")
    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": 8.5})
    print("stars again:", await says(b, "Guida bene", 15))
    await asyncio.sleep(5)
    await compare(i, b, "after the loss")
    await b.press("Basta guidare", ".verdict")
    print("ended:", await says(b, "Non guida", 5))
    assert i.get(M, "MOUNT_TRACKING", "ON"), "only the guiding had to end"


async def number(b, label, digits):
    await b.press(label, ".pair")
    for _ in range(4):
        await b.press("⌫", "#page")
    for d in digits:
        await b.press(d, "#page")
    await b.picture("app-41-number")
    await b.press("Salva", "#page")


async def pictures(i, b):
    """The main camera here is the simulated guide camera: it is the one whose stars can be moved, by a number that we choose."""
    await bare(i)
    await i.change(CAMERA, "SIMULATION_SETUP", {"PER_ERR_VAL": 0.0, "IMAGE_HOTPIXELS": 500.0})  # no worm: only the movement that we put in; dead points, which never move
    await b.go()
    await state(b, "Parcheggiato", 5)
    print("goes to", await go_to(b))
    await arrived(b)
    await b.press("Foto", "#acts")
    await says(b, "Quale camera fa le foto?", 3)
    await b.press(CAMERA, "#page")
    print("ready:", await says(b, "Inizia", 15))

    await number(b, "Secondi l’una", "3")
    await number(b, "Quante", "9")
    await b.press("Prova", ".verdict")
    print("trial:", await says(b, "Foto di prova", 3))
    await says(b, "Inizia", 15)
    files = await listing()
    await b.press("Inizia", ".verdict")  # at once: the picture that comes now must not push the button away
    print("begins:", await says(b, "Foto 1 di 9", 3))
    await says(b, "Foto 2 di 9", 10)
    new = [f for f in await listing() if f not in files]
    assert len(new) == 1, ("the trial must not stay, the first of the series must", new)
    await b.until("localStorage.firstPicture?.includes('\"taken\":1')", 5)
    await i.change(CAMERA, "SIMULATION_SETUP", {"IMAGE_RA_OFFSET": 6.0, "IMAGE_DEC_OFFSET": 8.0})  # 10 points
    await says(b, "Foto 4 di 9", 15)
    print("goes on:", await says(b, "Mancano", 3))
    await b.picture("app-42-series")

    print("away for two pictures and a half; the page says:", await away(b, 9))
    end = asyncio.get_running_loop().time() + 3
    while f"Foto {i.get(I, 'AGENT_IMAGER_STATS', 'FRAME'):.0f} di 9" not in (said := await b.js("document.querySelector('.verdict')?.innerText || ''")):  # the next one may begin while the page comes back
        assert asyncio.get_running_loop().time() < end, (said, i.get(I, "AGENT_IMAGER_STATS", "FRAME"))
        await asyncio.sleep(0.05)
    print(f"back: INDIGO is at {i.get(I, 'AGENT_IMAGER_STATS', 'FRAME'):.0f};", said.replace("\n", " / "))
    promised = await b.js("document.querySelector('.verdict').innerText.match(/alle (\\d\\d:\\d\\d)/)[1]")
    print("ended:", await says(b, "Foto finite: 9", 30), "| promised for", promised, "and it is", await b.js("new Date().toTimeString().slice(0, 5)"))
    await b.until("document.querySelector('.key').innerText.includes('Dalla foto 1 alla 9')", 5)
    print("under the picture:", (await b.js("document.querySelector('.key').innerText")).replace("\n", " / "))
    assert 9 <= await b.js("Number(document.querySelector('.key').innerText.match(/(\\d+) punti/)[1])") <= 11
    await b.picture("app-43-finished")
    new = [f for f in await listing() if f not in files]
    print(f"{len(new)} new files: {new[0]} ... {new[-1]}")
    assert len(new) == 9
    weights = [p["encodedDataLength"] for m, p in b.wire if m == "loadingFinished" and p["requestId"] in {q["requestId"] for n, q in b.wire if n == "responseReceived" and "/blob/" in q["response"]["url"]}]
    print(f"previews fetched: {len(weights)}, the heaviest {max(weights) / 1000:.0f} kB")
    await i.change(CAMERA, "SIMULATION_SETUP", {"IMAGE_RA_OFFSET": 0.0, "IMAGE_DEC_OFFSET": 0.0, "PER_ERR_VAL": 2.0, "IMAGE_HOTPIXELS": 0.0})


async def to_pictures(i, b, guiding):
    """The page of the pictures, with the main camera, while it guides or not."""
    await ready(i, b)
    await b.press("Guida", "#acts")
    if guiding:
        await begin(b)
        await says(b, "La stella balla", 240)  # it learns first, when no part before this one has let it
    await b.press("Foto", ".tabs")
    if not i.get(I, "FILTER_CCD_LIST", MAIN):
        await says(b, "Quale camera fa le foto?", 3)
        await b.press(MAIN, "#page")
    await says(b, "Inizia", 15)


async def series(b, count, seconds):
    await number(b, "Secondi l’una", str(seconds))
    await number(b, "Quante", str(count))


async def dither(b):
    """What the button says, or None when it is not there."""
    return await b.js("[...document.querySelectorAll('.pair button')].find(e => e.innerText.startsWith('Sposta le stelle'))?.innerText.split('\\n').at(-1)")


async def turn(b):
    """The other way. The button stays where it is: a second touch must not hit another one."""
    button = "[...document.querySelectorAll('.pair button')].at(-1)"
    await b.js(button + ".scrollIntoView({block: 'nearest', behavior: 'instant'})")  # as press() does, and the finger of a person: that is no movement of the page
    place = button + ".getBoundingClientRect().top"
    before, wanted = await b.js(place), "no" if await dither(b) == "sì" else "sì"
    await b.press("Sposta le stelle", ".pair")
    await says(b, "Sposta le stelle\n" + wanted, 3)
    assert await b.js(place) == before, (before, await b.js(place))


async def between(i, b):
    def told():
        return i.get(I, "AGENT_PROCESS_FEATURES", "ENABLE_DITHERING"), i.get(I, "AGENT_IMAGER_BATCH", "FRAMES_TO_SKIP_BEFORE_DITHER")

    async def begins_and_ends():
        await b.press("Inizia", ".verdict")
        await says(b, "Foto 1 di", 5)
        await b.press("Basta foto", ".verdict")
        await says(b, "Inizia", 5)

    await to_pictures(i, b, False)
    await series(b, 99, 60)
    print("without guiding:", await says(b, "per quello deve guidare", 3))
    assert await dither(b) is None
    await begins_and_ends()
    assert not told()[0]
    await series(b, 9, 3)
    assert "guidare" not in await says(b, "Inizia", 3), "a short series would not have it anyway"

    await to_pictures(i, b, True)
    assert await dither(b) == "no", "a short series"
    await series(b, 99, 60)
    print("a long series:", await says(b, "costa", 3))
    assert await dither(b) == "sì"
    await b.picture("app-44-dither")
    long = await b.js("document.querySelector('.verdict').innerText.match(/Dura almeno (.*)\\./)[1]")
    await turn(b)
    said = await says(b, "Dura almeno", 3)
    assert "costa" not in said and long not in said, said
    await begins_and_ends()
    assert not told()[0]
    print("  he does not want it: INDIGO was told so; another series, and the rule counts again")
    await series(b, 98, 60)
    assert await dither(b) == "sì"
    await begins_and_ends()
    on, skip = told()
    every = int((await says(b, "Ogni", 3)).split("Ogni ")[1].split()[0])
    assert on and skip == every - 1 and i.get(G, "AGENT_GUIDER_DITHERING_STRATEGY", "RANDOM"), (on, skip, every)
    far, wait = (i.get(G, "AGENT_GUIDER_SETTINGS", x) for x in ("DITHERING_MAX_AMOUNT", "DITHERING_LIMIT"))
    print(f"  INDIGO has: after every {skip + 1:.0f}, up to {far:.1f} points of the guide camera, {wait:.0f} pictures to stand still")
    main, guiding = (i.get(a, "CCD_INFO", "PIXEL_SIZE") * i.get(a, "CCD_BIN", "HORIZONTAL") / i.get(a, "CCD_LENS", "FOCAL_LENGTH") for a in (I, G))
    assert abs(far - 3 * main / guiding) < 0.01 and wait > 5, (far, main, guiding)

    await series(b, 5, 4)
    assert await dither(b) == "no"
    await turn(b)
    print("a short one, and he wants it:", await says(b, "Ogni 3 foto", 3))
    before, spans, since = await listing(), [], []

    def see(now, kind, body):
        if (body.get("device"), body.get("name")) == (G, "AGENT_GUIDER_DITHER"):
            if i.state(G, "AGENT_GUIDER_DITHER") == "Busy":
                since or since.append(now)
            elif since:
                spans.append((now - since.pop(), max(abs(stat(i, x)) for x in ("DRIFT_X", "DRIFT_Y"))))

    i.listeners.append(see)
    await b.press("Inizia", ".verdict")
    print("  in the middle:", await says(b, "Sposto un po’ le stelle", 25))
    await says(b, "Foto finite: 5", 130)
    i.listeners.remove(see)
    await b.until("document.querySelector('.key').innerText", 10)  # the last picture is still on its way
    print(f"  finished: {len(await listing()) - len(before)} files, moved {len(spans)} time in {spans[0][0]:.1f} s, {spans[0][1]:.2f} points from its place at the end; {(await b.js('document.querySelector(".key").innerText')).splitlines()[-1]}")
    assert len(await listing()) - len(before) == 5 and len(spans) == 1 and spans[0][1] < 0.5, spans
    await b.drawn()
    await b.call("Page.reload")
    await state(b, "Guida", 10)
    await b.press("Foto", "#acts")
    await says(b, "Inizia", 5)
    assert await dither(b) == "sì", "he said yes to this series"


async def last(i, b):
    async def begin(frame=2):
        nonlocal before
        before = await listing()
        await b.press("Inizia", ".verdict")
        await says(b, f"Foto {frame} di 5", 25)

    async def ended(n):
        said = await says(b, f"Foto interrotte: fatte {n} di 5", 8)
        await i.until(lambda: not i.get(I, "AGENT_IMAGER_BREAKPOINT", "PRE_DELAY") and i.state(I, "AGENT_START_PROCESS") != "Busy", 3, "the order to be forgotten")
        assert len(await listing()) - len(before) == n and "Batch" not in said, said
        return said

    before = []
    await to_pictures(i, b, True)
    await series(b, 5, 4)
    await begin()
    await b.until("document.querySelector('.view[aria-busy=false]')", 10)
    await b.picture("app-45-running")
    await b.press("Finisci dopo questa", ".verdict")
    print("asked:", await says(b, "È l’ultima", 2))
    assert "Finisci" not in await says(b, "Basta foto", 2)
    print("  then:", await ended(2))
    assert i.state(G, "AGENT_START_PROCESS") == "Busy", "the guiding goes on"

    await begin()
    await b.press("Finisci dopo questa", ".verdict")
    await says(b, "È l’ultima", 2)
    await away(b, 8)
    print("the phone away for two pictures; back:", await ended(2))

    await turn(b)
    await begin(3)
    await says(b, "Sposto un po’ le stelle", 8)
    await b.press("Finisci dopo questa", ".verdict")
    asked = asyncio.get_running_loop().time()
    await ended(3)
    print(f"during a dither: ended {asyncio.get_running_loop().time() - asked:.1f} s later")
    await turn(b)

    for wait in (0, 2.5):  # at once, and about when the picture ends
        await begin()
        await b.press("Finisci dopo questa", ".verdict")
        await asyncio.sleep(wait)
        b.wire.clear()
        begun = asyncio.get_running_loop().time()
        await b.press("STOP", "nav")
        await i.until(lambda: i.state(I, "AGENT_START_PROCESS") != "Busy" and i.state(G, "AGENT_START_PROCESS") != "Busy" and i.get(M, "MOUNT_TRACKING", "OFF"), 5, "everything still")
        assert orders(b)[0][:2] == ("Brake", "STOP"), orders(b)
        print(f"STOP {wait} s after the order: everything still {asyncio.get_running_loop().time() - begun:.1f} s after the finger")
        await i.until(lambda: not i.get(I, "AGENT_IMAGER_BREAKPOINT", "PRE_DELAY"), 3, "the order to be forgotten")
        said = await says(b, "Foto interrotte", 3)
        assert f"fatte {len(await listing()) - len(before)} di 5" in said, said
        await to_pictures(i, b, True)
    before = await listing()
    await number(b, "Quante", "2")
    await b.press("Inizia", ".verdict")
    await says(b, "Foto finite: 2", 20)
    print("a series after all this is whole:", len(await listing()) - len(before), "files")


async def listing():
    """The pictures that INDIGO keeps."""
    async with aiohttp.ClientSession() as http, http.get(HTTP + "/files/home/indigo/indigo_image_cache/") as r:
        return [l.split("\t")[0] for l in (await r.text()).splitlines() if ".fits" in l]


def orders(b):
    """What the page has sent since the wire was cleared, without its questions: [(device, property, items), ...]"""
    sent = [json.loads(p["response"]["payloadData"]) for m, p in b.wire if m == "webSocketFrameSent"]
    bodies = [body for message in sent for kind, body in message.items() if kind != "getProperties" and body["name"] != "ASK"]
    return [(o["device"], o["name"], {x["name"]: x["value"] for x in o["items"]}) for o in bodies]


async def asks(b):
    await b.until("document.querySelector('#card').innerText.includes('Ci sono foto in corso')", 2)
    return (await b.js("document.querySelector('#card').innerText")).replace("\n", " / ")


async def middle(i, b):
    """While it guides and takes pictures: a new Vai, a park, a STOP."""
    await ready(i, b)

    async def both():
        if not i.get(G, "AGENT_START_PROCESS", "GUIDING"):
            await b.press("Guida", "#acts")
            await begin(b)
            await says(b, "Guida", 240)  # it learns first, when no group before this one has let it
            await i.until(lambda: stat(i, "FRAME") > 2, 20, "the guiding")
            await b.press("Foto", ".tabs")
        else:
            await b.press("Foto", "#acts")
        if not i.get(I, "FILTER_CCD_LIST", MAIN):
            await says(b, "Quale camera fa le foto?", 3)
            await b.press(MAIN, "#page")
        await b.press("Inizia", ".verdict")
        await says(b, "Foto 1 di", 5)
        await b.press("Chiudi")

    def busy():
        return [a for a in (M, G, I) if i.state(a, "AGENT_START_PROCESS") == "Busy"]

    await both()
    print("the head of the page:", await b.js("document.querySelector('#state').innerText"))
    await b.picture("app-50-both")

    where = [i.get(M, "MOUNT_EQUATORIAL_COORDINATES", x) for x in ("RA", "DEC")]
    b.wire.clear()
    print("a new Vai, to", await go_to(b, 3))
    print("  it asks:", await asks(b))
    await b.picture("app-51-asks")
    await b.press("Resta qui", "#acts")
    await asyncio.sleep(1)
    assert busy() == [G, I] and not orders(b), orders(b)
    print("  Resta qui: nothing was sent, and it goes on guiding and taking pictures")
    await b.press("Vai", "#acts")
    await b.press("Vai lo stesso", "#acts")
    await arrived(b)
    now = [i.get(M, "MOUNT_EQUATORIAL_COORDINATES", x) for x in ("RA", "DEC")]
    assert not busy() and now != where, "arrived there with nothing going on"
    print("  Vai lo stesso: arrived, the guiding and the pictures had ended; the star is forgotten:", i.get(G, "AGENT_GUIDER_SELECTION", "X"), i.get(G, "AGENT_GUIDER_SELECTION", "Y"))
    assert i.get(G, "AGENT_GUIDER_SELECTION", "X") == 0

    await both()
    await b.press("Altro")
    await b.press("Parcheggia", "#page")
    await asks(b)
    await b.press("Resta qui", "#acts")
    assert busy() == [G, I]
    print("a park asks the same, and Resta qui leaves all as it is")

    b.wire.clear()
    await b.press("STOP", "nav")
    await i.until(lambda: not busy() and i.get(M, "MOUNT_TRACKING", "OFF"), 5, "everything still")
    print("STOP, without a question: all three are still; on the wire:", ", ".join(f"{device} {name}" for device, name, _ in orders(b)))
    assert [o[:2] for o in orders(b)] == [("Brake", "STOP")], orders(b)
    await asyncio.sleep(1)
    await b.picture("app-52-stopped")
    print("  it says:", await b.words())

    print("a new Vai, to", await go_to(b, 5))
    await arrived(b)
    await both()
    await b.press("Altro")
    await b.press("Parcheggia", "#page")
    await b.press("Parcheggia lo stesso", "#acts")
    await state(b, "Parcheggiato", 60)
    print("Parcheggia lo stesso: parked, and", busy() or "nothing goes on")


async def light(i, b):
    await ready(i, b)
    places = {await b.js(STOP_ON_TOP)}
    await b.press("Guida", "#acts")
    await b.press("Guida", ".verdict")
    await i.until(lambda: stat(i, "FRAME") > 8, 30, "the guiding")
    await b.press("Foto", ".tabs")
    await number(b, "Secondi l’una", "5")
    await b.press("Inizia", ".verdict")
    await i.until(lambda: i.get(I, "AGENT_IMAGER_STATS", "FRAME") == 2, 15, "a first picture")
    for page, name in (("Foto", "pictures"), ("Guida", "guide")):
        await b.press(page, ".tabs")
        await b.until("document.querySelector('.view[aria-busy=false]')", 10)
        shot = (await b.call("Page.captureScreenshot", format="png"))["data"]
        print(f"{page}: most green or blue {not_red(shot)}, buttons under 44 points: {await b.js(SMALL)}")
        assert not_red(shot) < 70 and not await b.js(SMALL)
        places.add(await b.js(STOP_ON_TOP))
    print("STOP on every page (left, top, width, height):", places)
    assert len(places) == 1 and False not in places
    await b.press("Chiudi")
    await b.press("Altro")
    await b.press("Giorno", "#page")
    await b.press("Guida", "#page")
    await asyncio.sleep(2)
    await b.picture("app-day-guide")
    await b.press("Foto", ".tabs")
    await b.until("document.querySelector('.view[aria-busy=false]')", 10)
    await b.picture("app-day-pictures")
    await b.press("STOP")
    await i.until(lambda: "Busy" not in (i.state(G, "AGENT_START_PROCESS"), i.state(I, "AGENT_START_PROCESS")), 10, "the end of guiding and pictures")


async def cables(i, b):
    await ready(i, b)
    await b.press("Guida", "#acts")
    await b.press("Guida", ".verdict")
    print("guides:", await says(b, "La stella balla", 40))
    await b.press("Foto", ".tabs")
    await number(b, "Secondi l’una", "5")
    await b.press("Inizia", ".verdict")
    await says(b, "Foto 1", 5)
    await b.press("Chiudi")

    async def alarm(words):
        await b.until(f"!document.querySelector('#alarm').hidden && document.querySelector('#alarm').innerText.includes({words!r})", 30)
        print(await b.words())

    await i.change(CAMERA, "CONNECTION", {"DISCONNECTED": True})
    await alarm("la camera di guida non risponde")
    await alarm("le foto vanno avanti")  # INDIGO's guider has given up
    await b.picture("app-63-cable")
    await i.change(MAIN, "CONNECTION", {"DISCONNECTED": True})
    await alarm("Le foto si sono fermate")
    await setup(i)
    await b.press("Guida", "#acts")
    print("all of it back:", await says(b, "La montatura la conosce già", 10))


async def trouble(i, b):
    loop = asyncio.get_running_loop()
    await ready(i, b)

    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": -2.0})
    await b.press("Guida", "#acts")
    await says(b, "Non guida", 5)
    calibrated = "La montatura la conosce" in await b.js("document.querySelector('.verdict').innerText")
    await b.press("Metti a fuoco", ".verdict")
    await b.until("document.querySelector('.wide').innerText.includes('Nessuna stella')", 15)
    assert await b.js("document.querySelector('.verdict button.main').disabled"), "Guida without a star"
    await b.press("Basta", ".verdict")
    await says(b, "Non guida", 5)
    print("no star: the focus says so, and does not let him guide")
    if calibrated:
        await b.press("Guida", ".verdict")
        print("no star at the start:", await says(b, "togli il tappo", 15))
        await b.picture("app-60-no-star")
    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": 8.5})
    if "Riprova" in await b.words():
        await b.press("Riprova", ".verdict")
    elif not calibrated:
        await begin(b)
    print("  the cap is off:", await says(b, "La stella balla", 200))  # it learns first, if the part before broke that off
    await b.press("Basta guidare", ".verdict")
    await says(b, "Non guida", 5)

    await b.press("Impara di nuovo", ".verdict")
    await says(b, "passo 3", 60)
    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": -2.0})
    print("a cloud while it learns:", await says(b, "Stella persa", 10))
    await i.change(CAMERA, "SIMULATION_SETUP", {"MAGNITUDE_LIMIT": 8.5})
    print("  the cloud is gone:", await says(b, "passo 1", 10))
    await b.press("Basta guidare", ".verdict")
    await says(b, "Non guida", 5)

    # All the simulated pulses move the star: so INDIGO has to be hard to please.
    await i.change(G, "AGENT_GUIDER_SETTINGS", {"MIN_CALIBRATION_DRIFT": 100.0, "MAX_CALIBRATION_STEPS": 3.0})
    await begin(b)
    start = loop.time()
    print("a star that does not move enough:", await says(b, "Non è riuscita", 100), f"(after {loop.time() - start:.0f} s)")
    await b.picture("app-61-failed")
    await i.change(G, "AGENT_GUIDER_SETTINGS", {"MIN_CALIBRATION_DRIFT": 5.0, "MAX_CALIBRATION_STEPS": 20.0})
    await b.press("Cambia", ".sets section:nth-child(8)")
    await says(b, "Chi muove la montatura?", 15)
    await b.press("Mount Simulator (guider)", "#page")
    print("other pulses:", await says(b, "Non guida", 15))
    assert i.get(G, "AGENT_GUIDER_SETTINGS", "SPEED_RA") == 0, "the calibration was of the ones before"

    # something in the west, two degrees over the lowest height and going down
    lat, high, dec = math.radians(45), math.radians(17), math.radians(20)
    hours = math.degrees(math.acos((math.sin(high) - math.sin(lat) * math.sin(dec)) / math.cos(lat) / math.cos(dec))) / 15
    await slew_to(i, (i.get(M, "MOUNT_LST_TIME", "TIME") - hours) % 24, math.degrees(dec))
    await b.press("Chiudi")
    await b.until("!document.querySelector('#alarm').hidden", 5)
    print("something that sinks:", await b.words())
    await b.picture("app-62-sinks")
    await slew_to(i, (i.get(M, "MOUNT_LST_TIME", "TIME") - 1) % 24, 50)  # up again: from so low the keeper stops a parking on its way


PARTS = {"learn": learn, "focus": focus, "guide": guide, "pictures": pictures, "between": between, "last": last, "middle": middle, "light": light, "cables": cables, "trouble": trouble}


async def main():
    async with Indigo("evening") as i:
        for name in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await b.call("Page.addScriptToEvaluateOnNewDocument", source=PEN)
                await PARTS[name](i, b)
                gone = [e for e in b.errors if "/blob/" in e]  # INDIGO offers a picture that it no longer has: one question for each offer
                assert len(set(gone)) == len(gone) and len(gone) == len(b.errors), b.errors
                print(f"== {name}: good\n", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
