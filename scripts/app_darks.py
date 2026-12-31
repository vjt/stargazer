#!/usr/bin/env python3
"""Flats, darks and their list, in a phone-sized browser, with a finger, against the simulators.

usage: app_darks.py [PART ...]     (all of them if none is given)

  flats     the time of a flat is found and follows the sky while it gets darker; trials do not stay; an uneven light, too much, too little; STOP
  darks     pictures, the question for their darks, the cap: off, then on; the list on the telescope; now, later, enough
  goto      the same question before the telescope goes elsewhere, and what is wanted at home
  two       two phones that write at the same moment, and a page that is an hour old: nothing is lost
  look      the three pages at night and by day: only red, buttons large enough, STOP where it always is
The simulated camera takes the same picture whatever its exposure and with the cap on, so this script makes the light: it changes the points of a file on
its way to the page, and leaves its words alone. Everything else, the files, their names and the list, is INDIGO's and nginx's.
Pictures go to docs/screenshots/app-*.jpg. Each part ends with "good" or stops with what the page said.
"""
import asyncio
import base64
import math
import re
import struct
import sys

import aiohttp

from app_browser import NAME, Phone
from app_evening import HTTP, I, MAIN, PLANETS, arrived, go_to, listing, number, says
from app_walk import SMALL, STOP_ON_TOP, calm, not_red, state, up
from indigo import Indigo

LIST = HTTP + "/darks/"
FILES = HTTP + "/files/home/indigo/indigo_image_cache/"


class Light:
    """What falls on the sensor: `rate`, how full it is after one second; `side`, by how much more on one side; `fades`, from one flat to the next."""
    def __init__(self, i, b):
        self.i, self.b, self.rate, self.side, self.fades, self.cap, self.seen = i, b, 0.5, 0.0, 1.0, True, []

    async def __aenter__(self):
        self.b.hears["Fetch.requestPaused"] = lambda m: asyncio.ensure_future(self.change(**m["params"]))
        await self.b.call("Fetch.enable", patterns=[{"urlPattern": "*/files/*.fits", "requestStage": "Response"}])
        return self

    async def __aexit__(self, *_):
        await self.b.call("Fetch.disable")

    async def change(self, requestId, request, responseStatusCode=0, **_):
        flat, dark = re.search(r"/(flat|trial)[_/]", request["url"]), "/dark/" in request["url"]
        if request["method"] != "GET" or responseStatusCode != 200 or not (flat or dark and not self.cap):
            try:
                return await self.b.call("Fetch.continueRequest", requestId=requestId)
            except RuntimeError as e:  # the page has read the first words of this file and let the rest go
                assert "Invalid InterceptionId" in str(e), e
                return
        body = await self.b.call("Fetch.getResponseBody", requestId=requestId)
        body = base64.b64decode(body["body"]) if body["base64Encoded"] else body["body"].encode()
        width, height = (int(re.search(rb"NAXIS%d *= *(\d+)" % n, body).group(1)) for n in (1, 2))
        head = len(body) - (width * height * 2 + 2879) // 2880 * 2880
        seconds = self.i.get(I, "AGENT_IMAGER_BATCH", "EXPOSURE")
        level = seconds * self.rate if flat else 0.004
        rows = []
        for y in range(9):
            row = b""
            for x in range(9):
                dx, dy = (x - 4) / 9, (y - 4) / 9
                v = level * (1 - 1.2 * (dx * dx + dy * dy)) * (1 + self.side * dx)
                row += struct.pack(">h", round(min(1, v) * 65535) - 32768) * (width * (x + 1) // 9 - width * x // 9)
            rows += [row] * (height * (y + 1) // 9 - height * y // 9)
        new = b"".join(rows)
        self.seen.append((request["url"].split("/")[-2], seconds, min(1, level)))
        if "/flat/" in request["url"]:
            self.rate *= self.fades
        await self.b.call("Fetch.fulfillRequest", requestId=requestId, responseCode=200, responseHeaders=[{"name": "Content-Length", "value": str(len(body))}],
                          body=base64.b64encode(body[:head] + new + b"\0" * (len(body) - head - len(new))).decode())


async def ask(method, url, **more):
    async with aiohttp.ClientSession() as http, http.request(method, url, **more) as r:
        return r.status, await r.text()


async def lots(folder):
    """The lines of the files in this folder of the list, file by file."""
    status, names = await ask("GET", LIST + folder + "/")
    return [(await ask("GET", LIST + folder + "/" + n))[1].splitlines()[1:] for n in re.findall(r'"name":"([^"]+)"', names)]


async def empty(i):
    """No pictures and no list, as on the first evening. Never on a telescope: that one has a button to switch it off, the simulators have none (nginx.conf)."""
    assert (await ask("GET", HTTP + "/off"))[0] != 204, "this is a true telescope: nothing is deleted there"
    for f in await listing():
        await ask("DELETE", FILES + f)
    for folder in ("made", "wanted"):
        for n in re.findall(r'"name":"([^"]+)"', (await ask("GET", LIST + folder + "/"))[1]):
            await ask("DELETE", LIST + folder + "/" + n)
    await ask("PUT", LIST + "archive.txt", data="")


async def begin(i, b, page="Flat"):
    """On something, with the main camera, on one of the three pages."""
    await calm(i)
    await i.change(I, "FILTER_CCD_LIST", {MAIN: True})
    await i.until(lambda: i.get(I, "FILTER_CCD_LIST", MAIN) and i.state(I, "FILTER_CCD_LIST") == "Ok" and i.state(I, "CCD_LENS"), 15, "the camera")
    await i.change(I, "CCD_GAIN", {"GAIN": 100.0})
    await b.go()
    await state(b, "Parcheggiato", 5)
    await go_to(b)
    await arrived(b)
    await b.press("Foto", "#acts")
    if page != "Foto":
        await b.press(page, ".steps")


async def steps(b, wanted, seconds=8):
    """What the three buttons say: Flat, Foto, Dark."""
    await b.until(f"[...document.querySelectorAll('.steps button')].map(e => e.innerText.split('\\n').at(-1)).join() === {wanted!r}", seconds)


async def flats(i, b):
    await empty(i)
    async with Light(i, b) as light:
        await begin(i, b)
        await steps(b, "adesso,poi,poi")
        print("nothing yet:", await says(b, "Stanotte non ci sono ancora flat", 3))
        await b.picture("app-flats")
        await number(b, "Quanti", "6")
        light.rate, light.fades = 9.0, 0.8  # full after a ninth of a second, and it gets darker quickly
        await b.press("Inizia", ".verdict")
        print("looks for the time:", await says(b, "Cerco la posa giusta", 5))
        print("takes them:", await says(b, "Flat 2 di 6", 40))
        await b.picture("app-flats-running")
        await says(b, "Flat di stanotte: 6", 60)
        await steps(b, "6,adesso,poi")
        tries, good = ([(round(s, 4), round(l, 2)) for kind, s, l in light.seen if kind == k] for k in ("trial", "flat"))
        print("  trials (seconds, how full):", tries, "\n  flats:", good)
        assert len(good) == 6 and all(0.5 / 1.6 < l < 0.5 * 1.6 for _, l in good) and good[-1][0] > good[0][0]
        files = await listing()
        print("  files:", files)
        assert len(files) == 6 and all(re.fullmatch(r"calibration/(\d{4}-\d\d-\d\d)/flat/flat_\1_00\d\.fits", f) for f in files)

        light.side, light.fades, light.rate = 0.35, 1.0, 0.5
        await b.press("Inizia", ".verdict")
        print("lit from one side:", await says(b, "La luce non è uguale", 40))
        await b.picture("app-flats-uneven")
        assert len(await listing()) == 6
        await b.press("Falli lo stesso", ".verdict")
        await says(b, "Flat 2 di 6", 30)
        await b.press("STOP")
        print("STOP in the middle:", await says(b, "Flat di stanotte", 5))
        before = len(await listing())
        await asyncio.sleep(3)
        assert len(await listing()) == before and i.state(I, "AGENT_START_PROCESS") != "Busy", "it went on after STOP"
        light.side = 0.0
        for rate, words in ((400.0, "Troppa luce"), (0.0005, "Troppo buio")):
            await b.press("Riprova" if words == "Troppo buio" else "Inizia", ".verdict")
            light.rate = rate
            print(await says(b, words, 90))
        assert not [f for f in await listing() if f.startswith("trial")], "a trial stayed"


async def darks(i, b):
    await empty(i)
    async with Light(i, b) as light:
        await begin(i, b, "Foto")
        await number(b, "Quante", "3")
        await number(b, "Secondi l’una", "2")
        await b.press("Inizia", ".verdict")
        print("pictures:", await says(b, "Foto finite: 3", 30))
        await says(b, "Dark: nessuno", 5)
        await steps(b, "mancano,3,adesso")
        await b.picture("app-darks-none")
        await b.press("Dark", ".steps")
        print("asked:", await says(b, "I dark per queste foto?", 3), "|", (await b.js("document.querySelector('.sets section').innerText")).replace("\n", " / "))
        await b.picture("app-darks-asked")
        await number(b, "Quanti", "4")
        await b.press("Adesso", ".sets")
        print("the cap:", await says(b, "Metti il tappo", 3))
        await b.picture("app-darks-cap")
        light.cap = False
        await b.press("C’è: inizia", ".verdict")
        print("cap off:", await says(b, "C’era luce", 20))
        await b.picture("app-darks-lit")
        left = [f for f in await listing() if "/dark/" in f]
        print("  taken before it stopped:", len(left), "of 4; on the list:", await lots("made"))
        assert len(left) < 4 and await lots("made") == []
        light.cap = True
        await b.press("Butta e rifai", ".verdict")
        await says(b, "Metti il tappo", 10)
        assert not [f for f in await listing() if "/dark/" in f]
        await b.press("C’è: inizia", ".verdict")
        print("cap on:", await says(b, "Dark 1 di 4", 5))
        print("  ended:", await says(b, "Dark finiti: 4", 30))
        await steps(b, "mancano,3,4")
        made = await lots("made")
        print("  on the list:", made, "|", [f for f in await listing() if "/dark/" in f][-1])
        assert len(made) == 1 and re.fullmatch(MAIN + r"\t100\t2\t25\t4\t\d{4}-\d\d-\d\d", made[0][0]) and len(made[0]) == 1, made
        print("  the page:", (await b.js("document.querySelector('.sets section').innerText")).replace("\n", " / "))
        assert "Stesse temperature" in await b.js("document.querySelector('.sets section').innerText")
        await b.picture("app-darks-done")
        await b.press("Foto", ".tabs") if await b.js("document.querySelector('.steps button:nth-child(2)').classList.contains('chosen')") else await b.press("Foto", ".steps")
        await b.press("ISO", ".pair")
        print("what has its darks:", (await b.js("document.querySelector('#page .rows').innerText")).replace("\n", " / "))
        await b.press("2 s, ISO 100", "#page")
        await says(b, "Inizia", 3)
        # Pictures as long as those that have colder darks at home: the difference is shown, and he decides.
        night = made[0][0].split("\t")[-1]
        await ask("PUT", LIST + "archive.txt", data=f"camera\tiso\tseconds\tcelsius\tcount\tnight\n{MAIN}\t100\t3\t18\t12\t2020-08-15\n{MAIN}\t100\t2\t25\t4\t{night}\n")
        await number(b, "Secondi l’una", "3")
        await number(b, "Quante", "1")
        await b.press("Inizia", ".verdict")
        print("darks of another temperature:", await says(b, "Fino a 7° di differenza", 20))
        await b.press("Dark", ".steps")
        await steps(b, "mancano,4,adesso")
        await b.press("Bastano questi", ".sets")
        await steps(b, "mancano,4,4")
        print("  enough: nobody asks any more")
        # Darks of other numbers, as at home: half a second and another ISO, which the pictures do not keep.
        for label, digits in (("Quanti", "1"), ("Secondi l’una", "0,5"), ("ISO", "1600")):
            await number(b, label, digits)
        await b.press("Inizia", ".verdict")
        await b.press("C’è: inizia", ".verdict")
        print("an ISO that this camera does not have:", await says(b, "non ha preso gli ISO", 10))
        await i.until(lambda: i.get(I, "CCD_GAIN", "GAIN") == 100, 5, "the ISO of the pictures")
        await number(b, "ISO", "400")
        await b.press("Inizia", ".verdict")
        await b.press("C’è: inizia", ".verdict")
        await i.until(lambda: i.get(I, "CCD_GAIN", "GAIN") == 400, 5, "the other ISO")
        await says(b, "Dark finiti: 1", 15)
        await i.until(lambda: i.get(I, "CCD_GAIN", "GAIN") == 100, 5, "the ISO of the pictures")
        await asyncio.sleep(2)
        other = [f for f in await listing() if "ISO400" in f], [l for f in await lots("made") for l in f if "\t400\t" in l]
        print("of other numbers:", other, "| the ISO of the pictures is back")
        assert re.search(r"/dark_0\.5s_ISO400_", other[0][0]) and other[1][0].split("\t")[1:5] == ["400", "0.5", "25", "1"], other


async def goto(i, b):
    await empty(i)
    await begin(i, b, "Foto")
    await number(b, "Quante", "2")
    await number(b, "Secondi l’una", "2")
    await b.press("Inizia", ".verdict")
    await says(b, "Dark: nessuno", 20)
    await b.press("Chiudi")
    print("on the sky:", (await b.js("document.querySelector('#card').innerText")).replace("\n", " / "))
    await b.picture("app-darks-card")
    other = [n for n, h in await up(b) if h > 30 and n not in PLANETS][1]
    await b.press("Cerca")
    await b.press(other, "#page")
    await b.press("Vai", "#acts")
    await b.until("document.querySelector('#card h1').innerText === 'I dark per queste foto?'", 3)
    print("before it goes:", (await b.js("document.querySelector('#card').innerText")).replace("\n", " / "))
    await b.picture("app-darks-goto")
    await b.press("Dopo, a casa", "#acts")
    await b.until("document.querySelector('#state').innerText === 'Si muove'", 5)
    print("  it goes; wanted:", await lots("wanted"))
    assert len(await lots("wanted")) == 1
    await arrived(b)
    await b.press("Foto", "#acts")
    await b.press("Dark", ".steps")
    await b.until("document.querySelector('.sets').innerText.includes('Dark da fare a casa')", 5)
    await b.picture("app-darks-later")
    print("  the page:", (await b.js("document.querySelector('.sets').innerText")).replace("\n", " / "))
    await b.press("Togli", ".sets")
    await b.until("!document.querySelector('.sets').innerText.includes('Dark da fare a casa')", 5)
    assert await lots("wanted") == []


async def two(i, b):
    """The same things as in tests/darks.test.js, against the true nginx, and with whole pages."""
    await empty(i)
    async with Phone(name=NAME + "-2") as c:
        for phone in (b, c):
            await phone.go(0)
        lot = "{ camera: 'X', iso: 100, seconds: 300, celsius: %d, count: %d, night: '2026-12-29' }"
        add = "import('./darks.js').then(d => d.add('made', [" + lot + "]))"
        old = "import('./darks.js').then(d => d.load()).then(l => l.darks.map(d => [d.celsius, d.count]).sort().join(' '))"
        await c.js(old)
        for n in range(10):
            await asyncio.gather(b.js(add % (n, 5)), c.js(add % (20 + n, 7)), b.js(add % (50, n + 1)), c.js(add % (50, n + 1)))
        one, other = await asyncio.gather(b.js(old), c.js(old))
        print(f"40 files by two pages, two at a time; both read: {one}")
        assert one == other and len(one.split()) == 21 and "50,10" in one, (one, other)
        name = re.search(r'"name":"([^"]+)"', (await ask("GET", LIST + "made/"))[1]).group(1)
        print("written once more:", (await ask("PUT", LIST + "made/" + name, data="x"))[0], "| from a foreign page:", (await ask("PUT", LIST + "made/z.txt", data="x", headers={"Origin": "http://example.org"}))[0], "| a whole folder deleted:", (await ask("DELETE", LIST + "made/"))[0])
        assert (await ask("GET", LIST + "made/" + name))[1] != "x"

        # Two phones see the same series end, and both write it down.
        await empty(i)
        await begin(i, b, "Dark")
        await c.go(0)
        await number(b, "Quanti", "3")
        await number(b, "Secondi l’una", "1")
        await b.press("Inizia", ".verdict")
        await b.press("C’è: inizia", ".verdict")
        await says(b, "Dark finiti: 3", 20)
        await asyncio.sleep(3)
        print("one series, two phones:", await lots("made"), "| they read:", await b.js(old), "|", await c.js(old))
        assert await b.js(old) == await c.js(old) == "25,3"
        assert not c.errors or all("pictures/index.json" in e for e in c.errors), c.errors


async def look(i, b):
    await begin(i, b)
    places = {await b.js(STOP_ON_TOP)}
    for page in ("Flat", "Dark"):
        await b.press(page, ".steps")
        await asyncio.sleep(1)
        shot = (await b.call("Page.captureScreenshot", format="png"))["data"]
        print(f"{page}: most green or blue {not_red(shot)}, buttons under 44 points: {await b.js(SMALL)}, wider than the page: {await b.js('document.querySelector(\".rows\").scrollWidth > innerWidth')}")
        assert not_red(shot) < 70 and not await b.js(SMALL)
        places.add(await b.js(STOP_ON_TOP))
    print("STOP on every page (left, top, width, height):", places)
    assert len(places) == 1 and False not in places
    await b.press("Chiudi")
    await b.press("Altro")
    await b.press("Giorno", "#page")
    await b.press("Foto", "#page")
    await b.press("Flat", ".steps")
    await b.picture("app-day-flats")


PARTS = {"flats": flats, "darks": darks, "goto": goto, "two": two, "look": look}


async def main():
    async with Indigo("darks") as i:
        for name in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await PARTS[name](i, b)
                wrong = [e for e in b.errors if "/blob/" not in e and "pictures/index.json" not in e]
                assert not wrong, wrong
                print(f"== {name}: good\n", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
