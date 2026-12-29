#!/usr/bin/env python3
"""The page in a true browser of the size of a phone, against books that are made up: hundreds of pictures, a Siril that only pretends.

usage: page.py [HOW_MANY]     needs Python with numpy and Pillow, and the browser of the app's own checks: docker build -t stargazer-browser ../docker/browser
Pictures of the page go to the folder SHOTS, if it is given."""
import asyncio
import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE + "/../service", HERE + "/../../scripts"]
import books
import fits
import pages

SHOTS = os.environ.get("SHOTS")
DARK = [{"name": "prefers-color-scheme", "value": "dark"}]
# Only the last step, and without the saturation: the true one is held against the page's in stretch.test.js.
SIRIL = f"""#!{sys.executable}
import re, sys
sys.path[:] = {[HERE + "/../service"] + sys.path!r}  # it is started with another home
import numpy as np
import fits
from PIL import Image
s = open(sys.argv[-1]).read()
low, mid = map(float, re.search(r"mtf (\\S+) (\\S+)", s).groups())
a = (fits.codes(re.search(r"load (\\S+)", s)[1] + ".fit") / 65535.) ** 2
x = np.clip((a - low) / (1 - low), 0, 1)
Image.fromarray((((mid - 1) * x / ((2 * mid - 1) * x - mid)) * 255).round().astype("u1")).save(re.search(r"savejpg (\\S+)", s)[1] + ".jpg", quality=95)
"""


def make_up(folder, many, w=1500, h=1000):
    """There is no catalogue of stars, so the worker does not begin, and does not see that there are no raw pictures either."""
    for name in ("state/pictures", "work", "archive", "catalogs", "siril"):
        os.makedirs(f"{folder}/{name}")
    with open(folder + "/siril/AppRun", "w") as f:
        f.write(SIRIL)
    os.chmod(folder + "/siril/AppRun", 0o755)
    r, y, x = np.random.RandomState(1), *np.mgrid[:h, :w]
    a = 0.01 + r.standard_normal((3, h, w)) * 0.0003 + 0.02 * np.exp(-((x - 700) ** 2 + (y - 500) ** 2) / 2e4) * np.array([1, 0.6, 0.5])[:, None, None]
    for cx, cy, light in zip(r.randint(3, w - 3, 400), r.randint(3, h - 3, 400), 10 ** r.uniform(-2.5, 0, 400)):
        a[:, cy - 1:cy + 2, cx - 1:cx + 2] += light * np.array([[0.2, 0.5, 0.2], [0.5, 1, 0.5], [0.2, 0.5, 0.2]])
    fits.write16(folder + "/clean.fit", np.clip(a, 0, 1))
    fits.write16(folder + "/before.fit", np.clip(a + r.standard_normal((3, h, w)) * 0.003 + 0.004 * (x / w - 0.5), 0, 1))
    for name, source in (("picture", "clean"), ("before", "before")):
        with open(folder + "/s", "w") as f:
            f.write(f"load {folder}/{source}\nmtf 0.0084 0.02 1.0\nsavejpg {folder}/{name} 95\n")
        subprocess.run([folder + "/siril/AppRun", folder + "/s"], check=True)
        small = Image.open(f"{folder}/{name}.jpg")
        small.thumbnail((1200, 1200))
        small.save(f"{folder}/{'small' if name == 'picture' else 'before-small'}.jpg", quality=88)
    db = books.books(folder + "/state")
    state = {1: "failed", 2: "waiting", 3: "gone", 5: "thrown"}
    for i in range(1, many + 1):
        now, night = time.time() - i * 3600, f"20{10 + i // 40:02d}-{1 + i // 4 % 12:02d}-{1 + i // 2 % 28:02d}"
        told = {"sets": [{"exposure": 120.0, "iso": 1600, "light": 9, "dark": 5, "flat": 0}], "used": 9, "seconds": 1080.0, "focal": 987, "camera": "Canon EOS 6D", "at": [16.7, 36.4, 2.0],
                "notes": ["camera colours"], "folder": f"Object {i}/{night}/processed/Object {i} {night}.jpg", "stretch": [0.0084, 0.02], "size": [w, h]}
        db.execute("INSERT INTO pictures VALUES (?, ?, ?, 'folder', 'x', 1, ?, ?, ?, ?, 0.0084, 0.02, ?)", (i, night, f"Object {i}", state.get(i, "done"),
                   {1: json.dumps("add: Error in line 3 ('register'): invalid input sequence."), 5: '"done"'}.get(i), now, None if i < 3 else now, json.dumps(told)))
        db.execute("INSERT OR IGNORE INTO nights VALUES (?, '{}')", (night,))
        os.makedirs(f"{folder}/state/pictures/{i}")
        for f in ("picture.jpg", "small.jpg", "before.jpg", "before-small.jpg", "clean.fit", "before.fit"):
            os.link(f"{folder}/{f}", f"{folder}/state/pictures/{i}/{f}")
    db.close()


class Phone(pages.Browser):
    def __init__(self, port):
        network = pages.COMMAND.index("--network")
        pages.COMMAND[network:network + 2] = ["--add-host", "darkroom:host-gateway"]
        pages.COMMAND[pages.COMMAND.index("--name") + 1] = f"darkroom-browser-{port}"
        self.url = f"http://darkroom:{port}/"

    async def until(self, code, seconds=10):
        """How long it took."""
        began = time.monotonic()
        while time.monotonic() < began + seconds:
            if await self.js(f"Boolean({code})"):
                return time.monotonic() - began
            await asyncio.sleep(0.02)
        raise TimeoutError(f"{code}; the page says: {await self.js('document.body.innerText.slice(0, 500)')}; errors: {self.errors}")

    async def press(self, word):
        find = (f"(() => {{ const e = [...document.querySelectorAll('button, a')].find(b => b.checkVisibility() && b.innerText.trim() === {json.dumps(word)}); if (!e) return null;"
                " const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        await self.until(find)
        await self.tap(*await self.js(find))

    async def fingers(self, begin, end):
        """Two of them, from two places to two others."""
        def at(t):
            return [{"id": i, "x": a[0] + (b[0] - a[0]) * t, "y": a[1] + (b[1] - a[1]) * t} for i, (a, b) in enumerate(zip(begin, end))]
        await self.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=at(0))
        for k in range(1, 11):
            await self.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=at(k / 10))
        await self.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])

    async def shot(self, name):
        if SHOTS:
            data = await self.call("Page.captureScreenshot", format="jpeg", quality=85)
            with open(f"{SHOTS}/{name}.jpg", "wb") as f:
                f.write(base64.b64decode(data["data"]))

    async def spent(self):
        """Seconds that the page has had of the processor, whatever else the machine does."""
        all = {m["name"]: m["value"] for m in (await self.call("Performance.getMetrics"))["metrics"]}
        return {k: all[k] for k in ("ScriptDuration", "LayoutDuration", "RecalcStyleDuration")}

    async def fine(self, where):
        """Nothing goes over the edge, a cold finger hits every button, and nothing went wrong."""
        bad = await self.js("""[...document.querySelectorAll('button, #view *, #nights *')].filter(e => e.checkVisibility() && !e.closest('#sheet')).filter(e => {
            const r = e.getBoundingClientRect(); return r.left < -1 || r.right > innerWidth + 1 || e.tagName === 'BUTTON' && (r.height < 44 || r.width < 44); }).map(e => e.tagName + ' ' + e.id + ' ' + e.innerText)""")
        assert not bad and not self.errors, (where, bad, self.errors)


async def walk(port, many):
    def ask(path="state"):
        return json.load(urllib.request.urlopen(f"http://localhost:{port}/{path}"))

    def picture(i):
        return next(p for n in ask()["nights"] for p in n["pictures"] if p["id"] == i)
    async with Phone(port) as b:
        await b.call("Emulation.setEmulatedMedia", features=DARK)
        await b.call("Emulation.setLocaleOverride", locale="it-IT")
        await b.js("Object.defineProperty(navigator, 'language', { get: () => 'it-IT' })")
        await b.call("Page.addScriptToEvaluateOnNewDocument", source="Object.defineProperty(navigator, 'language', { get: () => 'it-IT' })")
        await b.call("Page.enable")
        await b.call("Performance.enable", timeDomain="threadTicks")

        await b.call("Emulation.setCPUThrottlingRate", rate=4)
        await b.call("Page.navigate", url=b.url)
        print(f"{many} pictures, a processor four times slower: the list after {await b.until('document.querySelectorAll(`article`).length > 5'):.1f} s")
        assert await b.js("document.querySelectorAll('article').length") == many - 1  # one is thrown away
        await b.until("[...document.querySelectorAll('article img')][0].naturalWidth")
        await b.fine("the list")
        await b.shot("list")
        await b.js("scrollTo(0, 3000); window.stays = document.querySelectorAll('article')[20]")
        before = await b.spent()
        urllib.request.urlopen(urllib.request.Request(f"http://localhost:{port}/pictures/{many}/publish", method="POST"))
        await asyncio.sleep(4)  # the page asks every two seconds
        spent = {k: round((v - before[k]) * 1000) for k, v in (await b.spent()).items()}
        assert await b.js("document.querySelector('a[href=\"#%d\"]').parentNode.textContent.includes('Da pubblicare.')" % many)
        print("one picture changes, and the page asks twice: milliseconds of the processor", spent)
        assert await b.js("stays === document.querySelectorAll('article')[20] && scrollY === 3000")
        await b.call("Emulation.setCPUThrottlingRate", rate=1)

        # one picture: large, nearer, before and after
        await b.js("document.querySelector('a[href=\"#4\"]').scrollIntoView({ behavior: 'instant' })")
        await b.tap_on("document.querySelector('a[href=\"#4\"]')")
        await b.until("document.querySelector('#after img')?.naturalWidth === 1500")
        await b.fine("a picture")
        await b.shot("picture")
        width = "document.querySelector('#sheet').getBoundingClientRect().width"
        small, middle = await b.js(width), await b.js("(() => { const r = document.querySelector('#stage').getBoundingClientRect(); return r.top + r.height / 2; })()")
        await b.fingers([(170, middle), (220, middle)], [(70, middle), (320, middle)])
        assert abs(await b.js(width) / small - 5) < 0.1, await b.js(width) / small
        place = "document.querySelector('#sheet').style.cssText"
        there = await b.js(place)
        await b.press("Prima")
        await b.until("document.querySelector('#before img')?.naturalWidth === 1500 && document.querySelector('#after').hidden")
        assert await b.js(place) == there  # the same piece of the sky
        await b.fine("the raw frame")
        await b.shot("before")
        await b.press("Dopo")

        # another stretch: what one sees is what comes out
        await b.press("Ritocca")
        took = await b.until("!document.querySelector('#whole').hidden && !document.querySelector('#near').hidden")
        await b.fine("the sliders")
        r = await b.js("(() => { const r = document.querySelector('#middle').getBoundingClientRect(); return [r.left + r.width * 0.75, r.top + r.height / 2]; })()")
        await b.tap(*r)
        value = await b.js("document.querySelector('#middlevalue').innerText")
        assert value != "0,02" and await b.js("document.querySelector('#whose').innerText") == "Nero e mezzo sono i tuoi.", value
        await b.fingers([(70, middle), (320, middle)], [(170, middle), (220, middle)])
        await b.until("document.querySelector('#near').hidden")
        await b.shot("sliders")
        colours = """(e => { const c = new OffscreenCanvas(1500, 1000).getContext('2d'); c.drawImage(e, 0, 0, 1500, 1000); const d = c.getImageData(0, 0, 1500, 1000).data; let s = 0; for (let i = 0; i < d.length; i += 4) s += d[i + 1]; return s / d.length * 4; })"""
        seen = await b.js(colours + "(document.querySelector('#whole'))")
        await b.press("Tieni")
        took2 = await b.until("document.querySelector('#whole').hidden", 20)
        got = await b.js(colours + "(document.querySelector('#after img'))")
        # The pretended Siril leaves the colours as they are, and the noise of the sky has some: 1 level apart. The old picture was at 23.
        print(f"the sliders after {took:.1f} s, the new picture {took2:.1f} s after it was wanted; green, on the mean: {seen:.1f} seen, {got:.1f} made")
        assert abs(seen - got) < 2 and picture(4)["said"]["stretch"] == picture(4)["told"]["stretch"]
        assert "sono i tuoi" in await b.js("document.querySelector('#state').innerText")
        await b.press("Ritocca")
        await b.press("Come misurato")
        await b.press("Tieni")
        await b.until("!document.querySelector('#state').innerText.includes('sono i tuoi') && document.querySelector('#whole').hidden", 20)

        # the marks, and the way back
        await b.press("Pubblica")
        await b.until("document.querySelector('#state').innerText.includes('Da pubblicare')")
        assert {p["id"] for p in ask("published")} == {4, many}
        await b.press("Butta")
        await b.until("document.querySelector('#view').hidden && !document.querySelector('a[href=\"#4\"]')")
        assert {p["id"] for p in ask("published")} == {many}
        await b.js("scrollTo(0, 0)")
        await b.press("Buttate: 2")
        await b.until("document.querySelectorAll('article').length === 2")
        await b.fine("the thrown ones")
        await b.shot("thrown")
        await b.tap_on("document.querySelector('a[href=\"#4\"]')")
        await b.press("Riprendi")
        await b.until("!document.querySelector('#state').innerText.includes('Buttata')")
        assert picture(4)["state"] == "done"
        await b.press("‹")
        await b.until("document.querySelector('#view').hidden && document.querySelectorAll('article').length === 1")

        # what failed says why, and what the program said is one touch away
        await b.press("Torna alle notti")
        await b.until("document.querySelector('a[href=\"#1\"]')")
        await b.js("document.querySelector('a[href=\"#1\"]').scrollIntoView({ behavior: 'instant', block: 'center' })")
        assert "non sono riuscito a sommare" in await b.js("document.querySelector('a[href=\"#1\"]').parentNode.innerText")
        await b.shot("failed")
        await b.tap_on("document.querySelector('a[href=\"#1\"]')")
        await b.until("[...document.querySelectorAll('#acts a')].some(a => a.href.endsWith('/pictures/1/log.txt'))")
        await b.fine("a failed one")
        assert not b.errors, b.errors


def main():
    many = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    with socket.socket() as s:
        s.bind(("", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or os.path.expanduser("~/.cache")) as folder:
        make_up(folder, many)
        run = subprocess.Popen([sys.executable, "-B", HERE + "/../service/main.py", "serve"], env=os.environ | {
            "STATE": folder + "/state", "WORK": folder + "/work", "ARCHIVE": folder + "/archive", "DELIVER": folder + "/archive", "CATALOGS": folder + "/catalogs", "SIRIL": folder + "/siril", "PORT": str(port)})
        try:
            for _ in range(50):
                time.sleep(0.1)
                with socket.socket() as s:
                    if s.connect_ex(("localhost", port)) == 0:
                        break
            took = []
            for _ in range(20):
                began = time.monotonic()
                size = len(urllib.request.urlopen(f"http://localhost:{port}/state").read())
                took.append(time.monotonic() - began)
            print(f"{many} pictures: the answer has {size / 1000:.0f} kB, {sorted(took)[10] * 1000:.0f} ms")
            asyncio.run(walk(port, many))
        finally:
            run.terminate()
            run.wait()


if __name__ == "__main__":
    main()
