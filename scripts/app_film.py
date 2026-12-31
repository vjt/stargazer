#!/usr/bin/env python3
"""A short film of the choice of an object, in a phone-sized browser, against the simulators: the sky under a finger, a name, Vai, the way there.

usage: app_film.py OUT     writes OUT.mp4 and OUT.gif; needs ffmpeg. The finger is drawn by this script, the app has none.
The browser draws without a graphics chip: a machine that is too slow for it makes the gestures slow too, and the first line that is printed says so.
"""
import asyncio
import base64
import os
import subprocess
import sys
import tempfile

from app_browser import Phone
from app_walk import calm
from indigo import Indigo


FINGER = """addEventListener('DOMContentLoaded', () => { const dots = [0, 1].map(() => { const e = document.createElement('i');
  e.style.cssText = 'position:fixed;z-index:9999;width:44px;height:44px;margin:-22px;border-radius:50%;background:#f43a;border:2px solid #f86;pointer-events:none;opacity:0;transition:opacity .25s';
  document.body.append(e); return e; });
  for (const kind of ['touchstart', 'touchmove', 'touchend']) addEventListener(kind, e => dots.forEach((d, i) => { const t = e.touches[i];
    d.style.opacity = t ? 1 : 0; if (t) { d.style.left = t.clientX + 'px'; d.style.top = t.clientY + 'px'; } }), { capture: true, passive: true }); });"""


async def fingers(b, ways, seconds):
    """One or two fingers, each from a point to another, slower at both ends."""
    steps = max(2, round(seconds * 30))
    at = lambda s: [{"x": x + (u - x) * s, "y": y + (v - y) * s, "id": n} for n, (x, y, u, v) in enumerate(ways)]
    clock = asyncio.get_running_loop().time
    start = clock()
    await b.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=at(0))
    for k in range(1, steps + 1):
        await asyncio.sleep(max(0, start + seconds * k / steps - clock()))
        s = k / steps
        await b.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=at(s * s * (3 - 2 * s)))
    await b.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])


async def main(out):
    async with Indigo("film") as i, Phone() as b:
        await calm(i)

        await b.call("Page.addScriptToEvaluateOnNewDocument", source=FINGER)
        await b.go()
        await asyncio.sleep(4)
        frames = []

        def frame(m):
            frames.append((m["params"]["metadata"]["timestamp"], m["params"]["data"]))
            b.p.stdin.write(b'{"id": %d, "method": "Page.screencastFrameAck", "params": {"sessionId": %d}, "sessionId": "%s"}\0' % (3 * 10 ** 6 + len(frames), m["params"]["sessionId"], b.session.encode()))
        b.hears["Page.screencastFrame"] = frame
        await b.call("Page.startScreencast", format="jpeg", quality=92, everyNthFrame=1)
        await asyncio.sleep(1)
        await fingers(b, [(320, 380, 90, 250)], 1.6)
        await asyncio.sleep(0.6)
        await fingers(b, [(90, 200, 300, 340)], 1.6)
        await asyncio.sleep(0.6)
        await b.press("Cerca")
        await asyncio.sleep(1)
        for k in "PLEIA":
            await b.press(k, "#page")
            await asyncio.sleep(0.15)
        await asyncio.sleep(0.8)
        await b.press("Pleiadi", "#page")
        await asyncio.sleep(2)
        await fingers(b, [(185, 260, 90, 260), (205, 260, 300, 260)], 1.4)
        await asyncio.sleep(1.5)
        await b.press("Togli dal parcheggio", "#acts")
        await asyncio.sleep(1.8)
        await b.press("Sì, è al polo", "#acts")
        await b.until("[...document.querySelectorAll('#acts button')].some(b => b.innerText === 'Vai')", 10)
        await asyncio.sleep(1)
        await b.vai()
        await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 60)
        await asyncio.sleep(2)
        await b.call("Page.stopScreencast")
    long = frames[-1][0] - frames[0][0]
    print(f"{len(frames)} frames in {long:.1f} s: {len(frames) / long:.1f} each second; the longest gap {max(b[0] - a[0] for a, b in zip(frames, frames[1:])):.2f} s")
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(out))) as d:
        with open(d + "/list", "w") as f:
            for n, (t, data) in enumerate(frames):
                with open(f"{d}/{n}.jpg", "wb") as p:
                    p.write(base64.b64decode(data))
                f.write(f"file {n}.jpg\nduration {(frames[n + 1][0] if n + 1 < len(frames) else t + 0.04) - t:.4f}\n")
        film = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", d + "/list"]
        subprocess.run(film + ["-vf", "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out + ".mp4"], check=True)
        # GitHub shows a film of the repository in a page only as a GIF: small, because every reader of the front page loads it
        subprocess.run(film + ["-filter_complex", "fps=10,scale=300:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=48:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", out + ".gif"], check=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
