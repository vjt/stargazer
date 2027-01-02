#!/usr/bin/env python3
"""The sky from near: the pictures of the objects, the faint stars, and what a finger finds among them.

usage: app_near.py [pictures] [stars] [finger]     nothing named: all of them

It needs the two packages in app/: pictures (docker/pictures/recipe.py) and stars (docker/stars/recipe.py).
"""
import asyncio
import base64
import io
import sys

import numpy as np
from PIL import Image

from app_browser import Phone
from indigo import Indigo
from setup import setup

LOADED = "performance.getEntriesByType('resource').length"


async def look(b, at, fov, before=""):
    """at: the key of a picture, or hours and degrees. The place on Earth is the one that has it on the meridian now, 30 degrees from overhead: nothing is below the ground, and the picture is turned the same way at any hour. Comes back when all is loaded and drawn."""
    where = f"pictures.find(p => p.url.endsWith('/{at}-sky.webp'))" if isinstance(at, str) else f"{{ ra: {at[0]}, dec: {at[1]} }}"
    await b.worker(f"""(() => {{
        performance.setResourceTimingBufferSize(20000);
        const at = {where}, [x, y, z] = stel.convertFrame(core.observer, 'ICRF', 'CIRS', stel.s2c(at.ra * 15 * D, at.dec * D));
        const turned = 2 * Math.PI * ((0.7790572732640 + 1.00273781191135448 * (core.observer.utc - 51544.5)) % 1);  // the Earth, since 2000
        core.observer.latitude = Math.asin(z) + (z < Math.SQRT1_2 ? 30 : -30) * D;
        core.observer.longitude = Math.atan2(Math.sin(Math.atan2(y, x) - turned), Math.cos(Math.atan2(y, x) - turned));
        setFollow(false);
        {before}
        look(at, 0);
        core.fov = {fov} * D;
        draw();
        look(at, 0);  // the middle of the view depends on the field of the last frame
        wake(1000);
    }})()""")
    loaded = -1
    while loaded != (now := await b.worker(LOADED)):
        loaded = now
        await asyncio.sleep(1)
    await b.worker("wake(1000)")  # what came last still fades in
    await asyncio.sleep(1)
    await b.worker("draw(), stel.canvas.getContext('webgl').readPixels(0, 0, 1, 1, 6408, 5121, new Uint8Array(4))")  # without a graphics chip the frames wait in a line: now it is empty


async def work(b):
    """Milliseconds for a frame, the middle one of nine."""
    return await b.worker("(() => { const ms = []; for (let n = 0; n < 9; n++) { const from = performance.now(); draw(); ms.push(performance.now() - from); } return ms.sort((a, b) => a - b)[4]; })()")


async def gray(b):
    data = (await b.call("Page.captureScreenshot", format="png"))["data"]
    return np.minimum(np.asarray(Image.open(io.BytesIO(base64.b64decode(data))).convert("L").crop((0, 130, 780, 900))).astype(float), 200)


async def pictures(b):
    shown = "pictures.filter(p => p.photo).map(p => [p.url.replace(/.*\\/|-sky.*/g, ''), Math.round(p.photo.opacity * 100)])"
    size = await b.worker("pictures.find(p => p.url.endsWith('/ngc5194-sky.webp')).size") / 60
    for share, least, most in ((0.01, 0, 0), (0.09, 0, 0), (0.15, 5, 15), (0.225, 45, 55), (0.35, 99, 100), (0.9, 100, 100)):
        await look(b, "ngc5194", size / share)
        is_there = dict(await b.worker(shown)).get("ngc5194", 0)
        assert least <= is_there <= most, (share, is_there)
        print(f"M 51 takes {share:.0%} of the field: its picture is there by {is_there}%")
    await look(b, (1, 89), 60)
    assert not await b.worker(shown), "what he left is still there"
    for night in ("true", "false"):
        for key, fov in (("ngc1976", 1.2), ("m45", 1.4), ("ngc224", 3)):
            await look(b, key, fov, f"night = {night};")
            await b.picture(f"app-near-{key}-{'night' if night == 'true' else 'day'}")


async def stars(b):
    """Do the stars lie where the pictures have them? The same view with the one alone and with the other alone."""
    await b.worker("(() => { const now = Date.now(); Date.now = () => now; })()")  # or the sky turns between the one and the other, 15 seconds of arc in each second
    bare = "night = false; core.dsos.visible = core.constellations.visible = core.stars.hints_visible = ring.visible = dot.visible = border.visible = false;"
    for key in ("ngc2168", "ngc2099", "ngc2682"):
        fov = await b.worker(f"pictures.find(p => p.url.endsWith('/{key}-sky.webp')).size") / 60 / 0.8  # from near, where a star is beside its place by more points
        sees = []
        for which in ("core.stars", "photos"):
            await look(b, key, fov, bare + f"core.stars.visible = photos.visible = false; {which}.visible = true;")
            sees.append(await gray(b))
        drawn, seen = sees
        small = Image.fromarray(seen.astype("uint8")).resize((48, 48)).resize(seen.shape[::-1])
        seen = np.maximum(seen - np.asarray(small).astype(float) - 10, 0)  # without the glow between the stars
        fits = np.fft.irfft2(np.conj(np.fft.rfft2(drawn - drawn.mean())) * np.fft.rfft2(seen - seen.mean()), drawn.shape)
        y, x = np.unravel_index(fits.argmax(), fits.shape)
        off = [int((n + s // 2) % s - s // 2) for n, s in zip((x, y), fits.shape[::-1])]
        height = (fits.max() - fits.mean()) / fits.std()
        print(f"{key}: the picture is {off} half points beside the stars, {max(map(abs, off)) * fov * 3600 / 780:.1f} seconds of arc; the fit stands {height:.0f} times above the noise")
        assert max(map(abs, off)) <= 2, off  # of 600000 places the best one is the right one: no noise does that
    await b.worker("core.dsos.visible = core.constellations.visible = core.stars.hints_visible = ring.visible = dot.visible = border.visible = core.stars.visible = photos.visible = true")
    for name, at in (("Cygnus, in the Milky Way", (20.3, 38)), ("Leo", (11, 15))):
        for fov in (75, 30, 10, 3, 1):
            await look(b, at, fov)
            print(f"{name}, {fov} degrees: {await work(b):.0f} ms of work for a frame")
            if name != "Leo" and fov in (30, 3):
                await b.picture(f"app-near-milky-way-{fov}")


async def finger(b):
    for key, fov, name, aside in (("ngc5194", 0.2, "M 51", 0), ("ngc1976", 1, "Theta", 0), ("ngc1976", 1, "M 42", 80), ("ngc224", 2, "M 31", 40), ("ngc6720", 0.03, "M 57", 0)):
        await look(b, key, fov)
        x, y = await b.worker("[size.width / 2, size.height / 2 - size.width / 5]")  # the middle of what the card leaves free
        await b.tap(x + aside, y)
        await asyncio.sleep(1)
        says = (await b.js("document.querySelector('#card').innerText")).replace("\n", " / ")
        print(f"a finger {aside} points beside the middle of {key}: {says[:90]}")
        assert name in says, says


async def fingers(b):
    """Two fingers that close, again and again, until nothing wider comes: the sky still fills the screen."""
    async def touch(kind, half=None):
        await b.call("Input.dispatchTouchEvent", type=kind, touchPoints=[] if half is None else [{"x": 195, "y": 260 - half}, {"x": 195, "y": 260 + half}])
    widest = []
    for _ in range(6):
        await touch("touchStart", 130)
        for half in range(120, 20, -10):
            await touch("touchMove", half)
            await asyncio.sleep(0.03)
        await touch("touchEnd")
        await asyncio.sleep(0.3)
        widest.append(round(await b.worker("core.fov / D"), 1))
    print("two fingers, one pinch after the other, degrees:", widest)
    await b.picture("app-near-widest")
    assert widest[-1] == widest[-2] == 185, widest


async def main():
    wanted = sys.argv[1:] or ["pictures", "stars", "finger", "fingers"]
    async with Indigo("app-near") as i, Phone() as b:
        await setup(i)
        await b.go()
        await b.placed(i)
        while not await b.worker("pictures.length"):
            await asyncio.sleep(0.2)
        for name in wanted:
            print(f"--- {name}")
            await {"pictures": pictures, "stars": stars, "finger": finger, "fingers": fingers}[name](b)
        assert not b.errors, b.errors


if __name__ == "__main__":
    asyncio.run(main())
