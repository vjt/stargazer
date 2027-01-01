#!/usr/bin/env python3
"""The sky comes back by itself when the browser takes the graphics away, as a phone does to an app in the background.

Three times: with a name chosen, while the sky follows the telescope, and while the page is hidden: there it must wait until somebody looks.
The loss is the one of WEBGL_lose_context: what a phone does to a hidden app is only imitated.
"""
import asyncio

from app_browser import Phone
from indigo import Indigo
from setup import setup

LOSE = "stel.canvas.getContext('webgl').getExtension('WEBGL_lose_context').loseContext(); frames = []; 1"
# Points that are not black, in the picture that the engine has just drawn.
LIT = """(() => { const gl = stel.canvas.getContext('webgl'), { width: w, height: h } = stel.canvas, dots = new Uint8Array(w * h * 4);
  draw(); gl.readPixels(0, 0, w, h, 6408, 5121, dots); return gl.isContextLost() ? -1 : dots.filter((v, i) => i % 4 === 0 && v > 60).length; })()"""
HIDE = "Object.defineProperty(document, 'hidden', {{ configurable: true, get: () => {} }}); document.dispatchEvent(new Event('visibilitychange'))"


async def back(b, old, seconds=15):
    """Until another worker draws a sky with something in it. Returns how long it took."""
    clock = asyncio.get_running_loop().time
    start = clock()
    while clock() - start < seconds:
        if b.workers and b.workers[-1] != old and await b.worker("(() => { try { return Boolean(core && telescope); } catch { return false; } })()"):
            if await b.worker(LIT) > 500:
                return clock() - start
        await asyncio.sleep(0.1)
    raise TimeoutError(f"no sky after {seconds} s; workers: {len(b.workers)}, lit points: {await b.worker(LIT)}")


async def main():
    async with Indigo("sky-back") as i, Phone() as b:
        await setup(i)
        await b.go()
        await b.until("!document.querySelector('#sky').classList.contains('nowhere')", 10)
        await asyncio.sleep(3)
        print("lit points at the start:", await b.worker(LIT))

        old = b.workers[-1]
        await b.worker(LOSE)
        print(f"following: back after {await back(b, old):.1f} s, follows: {await b.worker('follow')}")
        assert await b.worker("follow")

        await b.press("Cerca")
        await b.js("[...document.querySelectorAll('#page button')].find(e => /Giove|Saturno|Luna/.test(e.innerText)).click()")
        await b.until("/Giove|Saturno|Luna/.test(document.querySelector('#card h1').innerText)", 5)
        name = await b.js("document.querySelector('#card h1').innerText")
        old = b.workers[-1]
        await b.worker(LOSE)
        took = await back(b, old)
        await asyncio.sleep(1.5)
        after = await b.js("document.querySelector('#card h1').innerText")
        print(f"with a name: back after {took:.1f} s, {name} -> {after}, chosen in the sky: {await b.worker('Boolean(core.selection)')}, follows: {await b.worker('follow')}")
        assert after == name and await b.worker("Boolean(core.selection) && !follow")

        old = b.workers[-1]
        await b.js(HIDE.format("true"))
        await b.worker(LOSE)
        await asyncio.sleep(3)
        assert b.workers == [old], "a new sky while nobody looks"
        await b.js(HIDE.format("false"))
        print(f"hidden: nothing new for 3 s, back {await back(b, old):.1f} s after it is looked at")

        assert await b.js("document.querySelectorAll('canvas#sky').length") == 1 and len(b.workers) == 1, b.workers
        await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": 100, "y": 250}])
        await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": 200, "y": 300}])
        await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        before = await b.worker("size.height")
        await b.call("Emulation.setDeviceMetricsOverride", width=390, height=700, deviceScaleFactor=2, mobile=True)
        await asyncio.sleep(1)
        print("the new sky knows a new size:", before, "->", await b.worker("size.height"))
        assert await b.worker("size.height") == 700
        print("errors:", b.errors)


asyncio.run(asyncio.wait_for(main(), 100))
