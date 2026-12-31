#!/usr/bin/env python3
"""Opens INDIGO's own pages in a phone-sized browser, takes pictures, measures what a finger can hit.

The browser runs in a container on the closed network, next to INDIGO: nothing is published for it.
It is driven through its standard input and output (--remote-debugging-pipe).

usage: pages.py [PAGE ...]     needs: docker build -t stargazer-browser docker/browser
"""
import asyncio
import base64
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "docs", "screenshots")
SITE = "http://gate:8080"
PAGES = ("mng", "ctrl", "mount", "guider", "imager", "astrometry", "script", "planner", "scheduler")
WIDTH, HEIGHT = 390, 844
COMMAND = ["docker", "run", "-i", "--rm", "--name", "stargazer-browser", "--network", f"{os.environ.get('PROJECT')}_closed", "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges", "--read-only", "--tmpfs", "/tmp:size=256m", "--tmpfs", "/home/browser:size=64m,uid=10002",
           "--memory", "1g", "--cpus", "2", "--shm-size", "256m", "stargazer-browser", "sh", "-c",
           # no sandbox of its own: it would need capabilities; the container is the sandbox, and it only sees our own server
           "exec chromium-headless-shell --no-sandbox --disable-gpu --remote-debugging-pipe --user-data-dir=/tmp/profile about:blank 3<&0 4>&1 >/dev/null 2>&1"]

# What a finger can hit: Apple asks for 44 points, 24 is the least that WCAG 2.2 accepts
MEASURE = """(() => {
  const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const all = [...document.querySelectorAll('button, a[href], select, input:not([type=hidden]), textarea, [onclick], [role=button]')].filter(seen);
  const box = e => { const r = e.getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height), x: Math.round(r.left), y: Math.round(r.top)}; };
  const name = e => (e.innerText || e.value || e.title || e.id || e.tagName).trim().replace(/\\s+/g, ' ').slice(0, 30);
  return {title: document.title, viewport: document.querySelector('meta[name=viewport]')?.content ?? null,
    width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight, inner: innerWidth,
    controls: all.length, under44: all.filter(e => Math.min(box(e).w, box(e).h) < 44).length,
    under24: all.filter(e => Math.min(box(e).w, box(e).h) < 24).length,
    outside: all.filter(e => { const b = box(e); return b.x < 0 || b.x + b.w > innerWidth; }).map(name),
    font: Math.min(...[...document.querySelectorAll('body *')].filter(e => seen(e) && [...e.childNodes].some(n => n.nodeType == 3 && n.data.trim())).map(e => parseFloat(getComputedStyle(e).fontSize)))};
})()"""


class Browser:
    async def __aenter__(self):
        name = COMMAND.index("--name") + 1
        self.box = f"{COMMAND[name]}-{os.urandom(4).hex()}"  # there may be two at once: two phones
        self.p = await asyncio.create_subprocess_exec(*COMMAND[:name], self.box, *COMMAND[name + 1:], stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=1 << 26)
        self.n, self.waiting, self.errors = 0, {}, []
        self.reader = asyncio.create_task(self.read())
        target = (await self.call("Target.createTarget", url="about:blank"))["targetId"]
        self.session = (await self.call("Target.attachToTarget", targetId=target, flatten=True))["sessionId"]
        await self.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT, deviceScaleFactor=2, mobile=True)
        await self.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
        await self.call("Emulation.setUserAgentOverride", platform="iPhone",
                        userAgent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1")
        await self.call("Runtime.enable")
        return self

    async def __aexit__(self, *_):
        self.p.stdin.close()
        self.reader.cancel()
        if self.p.returncode is None:
            self.p.terminate()
            await self.p.wait()

    async def read(self):
        while True:
            message = json.loads((await self.p.stdout.readuntil(b"\0"))[:-1])
            if "id" in message:
                self.waiting.pop(message["id"]).set_result(message)
            elif message["method"] == "Runtime.exceptionThrown":
                d = message["params"]["exceptionDetails"]
                self.errors.append(d.get("exception", {}).get("description", d["text"]).split("\n")[0])

    async def call(self, method, **params):
        self.n += 1
        message = {"id": self.n, "method": method, "params": params}
        if hasattr(self, "session"):
            message["sessionId"] = self.session
        self.waiting[self.n] = answer = asyncio.get_running_loop().create_future()
        self.p.stdin.write(json.dumps(message).encode() + b"\0")
        await self.p.stdin.drain()
        got = await asyncio.wait_for(answer, 30)
        if "error" in got:
            raise RuntimeError(f"{method}: {got['error']}")
        return got["result"]

    async def js(self, code):
        r = await self.call("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"]["exception"].get("description"))
        return r["result"].get("value")

    async def open(self, page):
        self.errors.clear()
        await self.call("Page.navigate", url=f"{SITE}/{page}.html")
        await asyncio.sleep(4)

    async def tap(self, x, y, hold=0.05):
        await self.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
        await asyncio.sleep(hold)
        await self.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])

    async def tap_on(self, code, hold=0.05):
        """Taps the middle of the element that the JavaScript gives, after scrolling to it.

        The pages scroll smoothly by default: without "instant" the finger lands where the button was.
        """
        at = await self.js(f"(() => {{ const e = {code}; if (!e) return null; e.scrollIntoView({{block: 'center', behavior: 'instant'}});"
                           " const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height}; })()")
        if at:
            await asyncio.sleep(0.3)
            await self.tap(at["x"], at["y"], hold)
        return at

    async def picture(self, name):
        data = await self.call("Page.captureScreenshot", format="jpeg", quality=80)
        with open(os.path.join(OUT, name + ".jpg"), "wb") as f:
            f.write(base64.b64decode(data["data"]))


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with Browser() as b:
        for page in sys.argv[1:] or PAGES:
            await b.open(page)
            m = await b.js(MEASURE)
            await b.picture(page)
            print(f"{page}.html: {m['title']!r}, viewport {m['viewport']!r}, {m['width']}x{m['height']} in {m['inner']} wide, "
                  f"{m['controls']} controls, {m['under44']} under 44, {m['under24']} under 24, smallest text {m['font']} px, "
                  f"outside {m['outside'][:6]}, errors {b.errors[:3]}")


if __name__ == "__main__":
    asyncio.run(main())
