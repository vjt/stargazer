#!/usr/bin/env python3
"""The screen stays on when he wants it, on a browser that refuses what an iPhone refuses.

The browser's own lock is taken out for one that follows WebKit's WakeLock.cpp (READ, 1 January 2027): refused to a page that is hidden,
refused until the first time it is asked for after a tap, gone when the page is hidden. Whether a real screen stays on is not proved here.
"""
import asyncio

from app_browser import Phone
from indigo import Indigo
from setup import setup

LOCK = """(() => {
  let allowed = false;
  const held = window.held = new Set();
  const lock = { async request() {
    if (document.hidden) throw new DOMException('hidden', 'InvalidStateError');
    if (!(allowed ||= navigator.userActivation.isActive)) throw new DOMException('denied', 'NotAllowedError');
    const one = new EventTarget();
    one.release = async () => { if (held.delete(one)) one.dispatchEvent(new Event('release')); };
    held.add(one);
    return one;
  } };
  Object.defineProperty(navigator, 'wakeLock', { get: () => lock });
  document.addEventListener('visibilitychange', () => { if (document.hidden) held.forEach(one => one.release()); }, true);
})()"""
HIDE = "Object.defineProperty(document, 'hidden', {{ configurable: true, get: () => {} }}); document.dispatchEvent(new Event('visibilitychange'))"


async def main():
    async with Indigo("awake") as i, Phone() as b:
        await setup(i)
        await b.call("Page.addScriptToEvaluateOnNewDocument", source=LOCK)

        async def held(n, when):
            await asyncio.sleep(1.5)  # the page draws once a second
            now = await b.js("held.size")
            print(f"{when}: {now}")
            assert now == n, when

        await b.go()
        await b.press("Altro")
        await held(0, "nothing chosen")
        await b.press("Resta acceso", "#page")
        await held(1, "chosen")
        await b.js(HIDE.format("true"))
        await held(0, "in the background")
        await b.js(HIDE.format("false"))
        await held(1, "back, without a tap")
        await b.js("held.forEach(one => one.release())")
        await b.press("Chiudi")
        await held(1, "taken away by the phone, then a tap")
        await asyncio.sleep(5)  # the last tap does not count any more
        await b.go()
        await held(0, "opened again, no tap yet")
        await b.press("Cerca")
        await held(1, "the first tap")
        await b.press("Altro")
        await b.press("Si spegne", "#page")
        await held(0, "not wanted any more")
        print("errors:", b.errors)


asyncio.run(asyncio.wait_for(main(), 58))
