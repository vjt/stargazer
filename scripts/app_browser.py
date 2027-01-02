"""The phone-sized browser of pages.py, for our own app: it can draw the sky, and it shows what goes wrong in the worker too."""
import asyncio
import base64
import json
import os

import pages
from indigo import PHONE, told

SITE = "http://stargazer.localhost:8080"  # the gate, under a name that a browser trusts as it would https: the GPS asks for it
URL = SITE + "/app/"
OUT = pages.OUT
NETWORK = told("PROJECT") + "_closed"
NAME = "browser-" + NETWORK  # one for each stack: two tests on two of them do not stop each other


class Phone(pages.Browser):
    def __init__(self, network=NETWORK, dpr=2, name=NAME):
        # WebGL without a graphics chip
        pages.COMMAND[pages.COMMAND.index("--network") + 1] = network
        pages.COMMAND[pages.COMMAND.index("--name") + 1] = name
        pages.COMMAND[-1] = pages.COMMAND[-1].replace(
            "--disable-gpu", "--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --host-resolver-rules='MAP stargazer.localhost gate'")
        self.workers, self.readers, self.wire, self.trace, self.film, self.traced = [], [], [], [], [], asyncio.Event()
        self.hears = {}  # what a test wants to know besides: method -> function of the whole message

    async def __aenter__(self):
        await super().__aenter__()
        await self.call("Page.enable")
        await self.call("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.phone = '{PHONE}'")
        if "TIMEZONE" in os.environ:  # of the place in setup.py
            await self.call("Emulation.setTimezoneOverride", timezoneId=os.environ["TIMEZONE"])
        await self.call("Log.enable")
        await self.call("Network.enable")
        await self.call("Target.setAutoAttach", autoAttach=True, waitForDebuggerOnStart=False, flatten=True)
        return self

    async def read(self):
        while True:
            m = json.loads((await self.p.stdout.readuntil(b"\0"))[:-1])
            method, params = m.get("method"), m.get("params")
            if "id" in m:
                waiting = self.waiting.pop(m["id"], None)
                if waiting and not waiting.done():
                    waiting.set_result(m)
            elif method == "Target.attachedToTarget" and params["targetInfo"]["type"] == "worker":
                if "sky-worker" in params["targetInfo"]["url"]:
                    self.workers.append(params["sessionId"])
                if "picture-worker" in params["targetInfo"]["url"]:
                    self.readers.append(params["sessionId"])
                for i, domain in enumerate(("Runtime.enable", "Network.enable")):
                    self.n += 1
                    self.p.stdin.write(json.dumps({"id": self.n, "method": domain, "params": {}, "sessionId": params["sessionId"]}).encode() + b"\0")
            elif method == "Target.detachedFromTarget":
                for threads in (self.workers, self.readers):
                    if params["sessionId"] in threads:
                        threads.remove(params["sessionId"])
            elif method == "Runtime.exceptionThrown":
                d = params["exceptionDetails"]
                self.errors.append(d.get("exception", {}).get("description", d["text"])[:400])
            elif method == "Log.entryAdded" and params["entry"].get("url", "").endswith("/off"):
                pass  # the simulators have no button that switches them off
            elif method == "Log.entryAdded" and params["entry"]["level"] == "error":
                self.errors.append(params["entry"]["text"][:300] + " " + params["entry"].get("url", ""))
            elif method == "Runtime.consoleAPICalled" and params["type"] == "error":
                self.errors.append(" ".join(str(a.get("value", a.get("description"))) for a in params["args"])[:300])
            elif method in ("Network.webSocketFrameSent", "Network.requestWillBeSent", "Network.loadingFinished", "Network.responseReceived"):
                self.wire.append((method.split(".")[1], params))
            elif method in self.hears:
                self.hears[method](m)
            elif method == "Page.screencastFrame":
                self.film.append(params["data"])
                self.p.stdin.write(json.dumps({"id": 2 * 10 ** 6 + len(self.film), "method": "Page.screencastFrameAck", "params": {"sessionId": params["sessionId"]}, "sessionId": self.session}).encode() + b"\0")
            elif method == "Tracing.dataCollected":
                self.trace += params["value"]
            elif method == "Tracing.tracingComplete":
                self.traced.set()

    async def whole(self, method, **params):
        """A question to the browser, not to the page."""
        page = self.session
        del self.session
        answer = asyncio.ensure_future(self.call(method, **params))
        await asyncio.sleep(0)
        self.session = page
        return await answer

    async def worker(self, code, session=None):
        page, self.session = self.session, session or self.workers[-1]
        try:
            return await self.js(code)
        finally:
            self.session = page

    async def drawn(self):
        """The sky stops, and all of it is drawn: before every reload.

        Without a graphics chip its frames wait in a line, seconds long on a busy machine, and Chromium draws them all
        before the next page may begin: that is not the time that our page needs. A pixel can be read only when all is drawn.
        """
        for w in self.workers:
            await self.worker("try { ask = () => {}; stel.canvas.getContext('webgl').readPixels(0, 0, 1, 1, 6408, 5121, new Uint8Array(4)); } catch { /* it has not begun yet */ }", w)

    async def go(self, wait=20):
        """Opens the app and waits until the sky is there."""
        await self.drawn()
        self.workers.clear()
        await self.call("Page.navigate", url=URL)
        await self.until("document.querySelector('#words h1')", 10)
        if wait:
            end = asyncio.get_running_loop().time() + wait
            while asyncio.get_running_loop().time() < end:
                if self.workers and await self.worker("(() => { try { return typeof core === 'object' && core !== null; } catch { return false; } })()"):  # asked too soon it throws: its file still loads
                    return
                await asyncio.sleep(0.1)
            raise TimeoutError("the sky")

    async def placed(self, i):
        """The sky stands where INDIGO says. The page tells it a moment after the sky is there, and would undo what a test has moved before."""
        there = i.get("Mount Agent", "GEOGRAPHIC_COORDINATES", "LATITUDE")
        end = asyncio.get_running_loop().time() + 10
        while abs(await self.worker("core.observer.latitude / D") - there) > 1e-6:
            assert asyncio.get_running_loop().time() < end, "the sky was never told where it stands"
            await asyncio.sleep(0.05)

    async def until(self, code, seconds):
        end = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < end:
            if await self.js(f"Boolean({code})"):
                return True
            await asyncio.sleep(0.05)
        raise TimeoutError(f"{code}; the page says: {await self.words()}; errors: {self.errors}")

    async def words(self):
        return (await self.js("[...document.querySelectorAll('header, #alarm:not([hidden]), #card, #page:not([hidden])')].map(e => e.innerText).join(' | ')")).replace("\n", " / ")

    async def vai(self):
        """Vai, and before it the way out of the park when the mount is in it: there the card has no Vai. The darks of the pictures that another test took: later."""
        await self.until("[...document.querySelectorAll('#acts button')].some(b => ['Togli dal parcheggio', 'Vai'].includes(b.innerText))", 5)  # the page may not have drawn what was just chosen
        if await self.js("[...document.querySelectorAll('#acts button')].some(b => b.innerText === 'Togli dal parcheggio')"):
            await self.press("Togli dal parcheggio", "#acts")
            await self.press("Sì, è al polo", "#acts")
        await self.press("Vai", "#acts")
        await self.until("![...document.querySelectorAll('#acts button')].some(b => b.innerText === 'Vai')", 10)  # it asks something, or it goes
        if await self.js("document.querySelector('#card h1')?.innerText === 'I dark per queste foto?'"):
            await self.press("Dopo, a casa", "#acts")

    async def park(self):
        await self.press("Menu")
        await self.press("Parcheggia", "#page")
        await self.press("Sì, parcheggia", "#acts")

    async def shut(self):
        """Back to the sky, also from a page under a page."""
        while await self.js("document.querySelector('#menu').innerText === 'Indietro'"):
            await self.press("Indietro", "nav")
        await self.press("Chiudi", "nav")

    async def press(self, label, within="body"):
        """A finger on the button with this word, when it comes."""
        find = (f"(() => {{ const e = [...document.querySelectorAll({json.dumps(within + ' button')})].find(b => b.checkVisibility() && (b.innerText.trim() === {json.dumps(label)} || b.innerText.split('\\n')[0].trim() === {json.dumps(label)}));"
                           " if (!e) return null; e.scrollIntoView({block: 'nearest', behavior: 'instant'}); const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        for _ in range(30):
            at = await self.js(find)
            if at:
                break
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError(f"no button {label!r}: {await self.words()}")
        await self.tap(*at)
        await asyncio.sleep(0.15)

    async def picture(self, name, out=OUT):
        data = await self.call("Page.captureScreenshot", format="jpeg", quality=85)
        with open(os.path.join(out, name + ".jpg"), "wb") as f:
            f.write(base64.b64decode(data["data"]))
