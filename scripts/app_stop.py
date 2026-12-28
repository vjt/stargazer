#!/usr/bin/env python3
"""How long STOP takes, from the finger to INDIGO, while the telescope moves and the sky follows it.

usage: app_stop.py [--times N] [--slow N] [--nosky] [--work PAGE]
       --slow: the page's processor is N times slower; --nosky: without the sky, to compare
       --work guide, --work pictures: the telescope stands on something, it guides and takes a picture every second; the
       page of that name is open, with its pictures and its graph. The devices must be chosen already (app_evening.py)

Every second time another finger drags the sky as well, or the page that is over it. The clock starts when the browser hands the finger on to
the page, and it is the same clock for all (the kernel's):
  sent    WebSocket.send has returned
  frame   the browser says that the frame is out
  answer  another client hears INDIGO's first word about it
Before that the browser's test tool holds the artificial finger until the graphics process has finished a frame,
which without a graphics chip takes up to half a second ("held"): a true finger does not pass there.
"""
import argparse
import asyncio
import os
import statistics

from app_browser import Phone
from indigo import Indigo
from mount import M, STARS, goto, slew_to
from setup import setup

G, I = "Guider Agent", "Imager Agent"

# Added to the page by this test: a mark in the browser's own trace when send() is done.
MARK = """(() => {
  const send = WebSocket.prototype.send;
  WebSocket.prototype.send = function (text) { send.call(this, text); if (text.includes('AGENT_ABORT') && text.includes('Mount Agent')) performance.mark('STOP ' + event.type + ' ' + event.isTrusted); };
  window.long = [];
  new PerformanceObserver(list => window.long.push(...list.getEntries().map(e => [Math.round(e.duration), Math.round(e.startTime / 1000)]))).observe({ type: 'longtask' });
})()"""


async def work(i):
    """Guides and takes pictures, on the thing that it stands on."""
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await i.until(lambda: i.get(M, "MOUNT_TRACKING", "ON") and i.state(M, "MOUNT_TRACKING") == "Ok", 5, "the tracking")
    await i.change(I, "AGENT_IMAGER_BATCH", {"COUNT": 99.0, "EXPOSURE": 1.0, "DELAY": 0.0})
    await i.change(I, "AGENT_START_PROCESS", {"EXPOSURE": True})
    if guides(i):
        await i.change(G, "AGENT_START_PROCESS", {"GUIDING": True})


def guides(i):
    return not i.get(G, "FILTER_CCD_LIST", "NONE")


def row(name, ms):
    print(f"{name:7} median {statistics.median(ms):6.1f} ms, worst {max(ms):6.1f}   {[round(x, 1) for x in ms]}")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--times", type=int, default=10)
    ap.add_argument("--slow", type=float, default=1)
    ap.add_argument("--nosky", action="store_true")
    ap.add_argument("--work", choices=("guide", "pictures"))
    args = ap.parse_args()
    async with Indigo("app-stop") as i, Phone() as b:
        if not args.work:
            await setup(i)
        loop = asyncio.get_running_loop()
        await b.call("Page.addScriptToEvaluateOnNewDocument", source=MARK)
        if args.nosky:
            await b.call("Network.setBlockedURLs", urls=["*sky.js"])
        await b.go(0 if args.nosky else 20)
        await asyncio.sleep(3)
        if args.work:
            if i.get(M, "MOUNT_PARK", "PARKED"):
                await slew_to(i, (i.get(M, "MOUNT_LST_TIME", "TIME") + 2) % 24, 45.0)  # high in the east
            await work(i)
            await b.press({"guide": "Guida", "pictures": "Foto"}[args.work], "#acts")
        await b.call("Emulation.setCPUThrottlingRate", rate=args.slow)
        heard = []
        i.listeners.append(lambda now, kind, body: heard.append(now) if (body.get("device"), body.get("name")) == (M, "AGENT_ABORT_PROCESS") else None)
        x, y = await b.js("(() => { const r = document.getElementById('stop').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        await b.whole("Tracing.start", transferMode="ReportEvents", traceConfig={"includedCategories": ["input", "latency", "latencyInfo", "benchmark", "blink.user_timing"], "excludedCategories": ["*"]})
        answers = []
        busy = ([G, I] if guides(i) else [I]) if args.work else [M]
        for n in range(args.times):
            if args.work:
                await work(i)
            else:
                await goto(i, STARS["Capella"][0], -50.0 if i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC") > 15 else 80.0)
            await i.until(lambda: all(i.state(a, "AGENT_START_PROCESS") == "Busy" for a in busy), 5, "the start")
            if args.work:
                await i.until(lambda: (G not in busy or i.get(G, "AGENT_GUIDER_STATS", "FRAME") > 4) and i.get(I, "AGENT_IMAGER_STATS", "FRAME") > 1, 20, "a few pictures")
            others, end, k = [], loop.time() + 0.8 + 0.13 * n % (1.3 if args.work else 0.5), 0  # not always at the same point of a frame
            if n % 2 and not args.nosky:
                others = [{"x": 200, "y": 200, "id": 1}]
                await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=others)
            else:
                args.work or await b.js("document.getElementById('center').hidden || document.getElementById('center').click()")
            while loop.time() < end:
                k += 1
                others = [{**o, "x": 200 + abs(k % 40 - 20) * 6, "y": 200 + k % 100 * 2} for o in others]
                if others:
                    await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=others)
                await asyncio.sleep(0.02)
            assert all(i.state(a, "AGENT_START_PROCESS") == "Busy" for a in busy), "it ended before the STOP"
            heard.clear()
            await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=others + [{"x": x, "y": y, "id": 2}])
            try:
                await i.until(lambda: heard, 5, "the answer")
            except Exception:
                await b.picture("stop", os.environ["TMPDIR"])
                raise SystemExit(f"no answer to number {n}, with {len(others)} other fingers: {await b.words()}")
            answers.append(heard[0] * 1e6)
            await i.until(lambda: all(i.state(a, "AGENT_START_PROCESS") != "Busy" for a in busy), 5, "the end")
            await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        await b.whole("Tracing.end")
        await asyncio.wait_for(b.traced.wait(), 15)
        marks = sorted((e["ts"], e["name"]) for e in b.trace if e["name"].startswith("STOP "))
        assert len(marks) == args.times and all(name == "STOP touchstart true" for _, name in marks), marks
        frames = sorted(p["timestamp"] * 1e6 for m, p in b.wire if m == "webSocketFrameSent" and all(x in p["response"]["payloadData"] for x in ("AGENT_ABORT", M)))
        handed = [max(e["ts"] for e in b.trace if e["name"] == "InputRouterImpl::FilterAndSendWebInputEvent" and e["args"]["type"] == "TouchStart" and e["ts"] < t) for t, _ in marks]
        born = [max(e["ts"] for e in b.trace if e["name"] == "InputLatency::TouchStart" and e["ph"] == "b" and e["ts"] < t) for t, _ in marks]
        row("sent", [(t - h) / 1000 for (t, _), h in zip(marks, handed)])
        row("frame", [(f - h) / 1000 for f, h in zip(frames, handed)])
        row("answer", [(a - h) / 1000 for a, h in zip(answers, handed)])
        row("(held)", [(h - o) / 1000 for h, o in zip(handed, born)])
        print("the longest pieces of work of the page, over 50 ms [ms, seconds after loading]:", await b.js("window.long.sort((a, b) => b[0] - a[0]).slice(0, 9)"))
        print("errors:", [e for e in b.errors if "sky.js" not in e and "/blob/" not in e])


if __name__ == "__main__":
    asyncio.run(main())
