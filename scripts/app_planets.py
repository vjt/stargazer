#!/usr/bin/env python3
"""The planets from near: are they as large, as lit and as turned as they really are, and are the moons where they are?

usage: app_planets.py [numbers] [sizes] [nearer] [spot] [eclipse] [finger] [pictures] [work]     nothing named: all of them

numbers   what the engine reckons, against JPL Horizons for two evenings
sizes     how wide the globe is in the picture, in points, against the same
nearer    from a dot to a globe: as one looks nearer nothing gets smaller, or darker than the globe
spot      where the Great Red Spot is in the picture, against what observers measured
eclipse   Io goes out when the shadow of Jupiter falls on it
finger    all of a globe can be touched, not only its middle
pictures  docs/screenshots/app-planet-*.jpg
work      time of a frame and memory; say it only of a machine that does nothing else
"""
import asyncio
import base64
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image

from app_browser import Phone
from app_near import LOADED, work
from indigo import Indigo
from setup import setup

# JPL Horizons, asked on 1 January 2027, seen from 0 N 0 E: right ascension and declination (ICRF, astrometric), illuminated part in %, diameter at the equator in seconds of arc,
# latitude in the middle of the disc (planetographic), and the angle of the north pole, from north to east. Quantities 1, 10, 13, 14, 17; TIME_TYPE UT; CENTER coord@399, SITE_COORD 0,0,0.
TRUTH = {
    "2027-01-15T21:00": {
        "Mercury": (306.875188614, -21.251609374, 96.01588, 5.024724, -4.767273, 347.7771), "Venus": (247.474637233, -18.596118311, 56.20221, 21.77928, -2.221041, 9.4047),
        "Moon": (20.933376105, 14.374748101, 49.78724, 1896.098, -6.524194, 338.8760), "Mars": (162.863734039, 11.381374117, 95.38597, 11.63287, 22.451046, 16.1747),
        "Jupiter": (147.466406891, 14.169403038, 99.79051, 44.16526, -0.555996, 21.8423), "Saturn": (8.936436717, 1.246038376, 99.74767, 17.25369, -8.268602, 3.4319),
        "Io": (147.500596660, 14.156111909), "Europa": (147.514323993, 14.151478293), "Ganymede": (147.399605962, 14.195846277), "Callisto": (147.372524531, 14.206632627),
        "Titan": (8.888599218, 1.249186950), "Rhea": (8.915983089, 1.247845552)},
    "2027-03-20T20:00": {
        "Mercury": (334.773854661, -11.991199688, 59.57010, 6.911505, -5.413523, 337.1222), "Venus": (325.470408955, -14.237493614, 78.81692, 13.69779, -0.073489, 341.9227),
        "Moon": (159.930171497, 7.037071821, 96.75109, 1973.034, 1.874528, 20.5736), "Mars": (145.035118354, 17.852381878, 96.43172, 12.24364, 19.198071, 4.8020),
        "Jupiter": (140.236618644, 16.614561077, 99.60973, 43.05868, -0.332402, 19.9886), "Saturn": (14.724987577, 3.860433131, 99.97967, 16.07534, -11.828116, 2.8925),
        "Io": (140.257043689, 16.607616128), "Europa": (140.278714789, 16.600532776), "Ganymede": (140.186139271, 16.632422540), "Callisto": (140.279488301, 16.601053249),
        "Titan": (14.680574069, 3.863389940), "Rhea": (14.709773882, 3.859206554)},
}
FLATTENED = {"Mercury": 0.00093, "Mars": 0.00589, "Jupiter": 0.06487, "Saturn": 0.09796}
MOONS = {"Io": "Jupiter", "Europa": "Jupiter", "Ganymede": "Jupiter", "Callisto": "Jupiter", "Titan": "Saturn", "Rhea": "Saturn"}


async def clock(b, utc):
    """The sky's clock stands still at this time."""
    await b.worker(f"(() => {{ const now = Date.parse('{utc}Z'); Date.now = () => now; core.observer.utc = stel.date2MJD(now); return 1; }})()")


async def place(b, lat, lon):
    await b.worker(f"Object.assign(core.observer, {{ latitude: {lat} * D, longitude: {lon} * D, elevation: 0 }}), 1")


async def over(b, name):
    """The place on Earth, 30 degrees north, where this body stands highest: nothing is below the ground there."""
    await b.worker(f"""(() => {{
        let best = [-9];
        for (let lon = -180; lon < 180; lon += 5) {{
            Object.assign(core.observer, {{ latitude: 30 * D, longitude: lon * D, elevation: 0 }});
            const seen = stel.getObj('NAME {name}').getInfo('radec').slice(0, 3), far = Math.hypot(...seen);
            best = [best, [stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', [...seen.map(v => v / far), 0])[2], lon]].sort((a, b) => b[0] - a[0])[0];
        }}
        core.observer.longitude = best[1] * D;
        tick();  // what he has chosen moves in the view when the place does, as the Moon: now, and not a second later
        return best;
    }})()""")


async def look(b, name, fov, before=""):
    """Comes back when all is loaded and drawn."""
    await b.worker(f"""(() => {{
        performance.setResourceTimingBufferSize(20000);
        setFollow(false);
        {before}
        const seen = stel.getObj('NAME {name}').getInfo('radec').slice(0, 3), far = Math.hypot(...seen);
        const at = stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', [...seen.map(v => v / far), 0]);
        stel.lookAt(at, 0);
        core.fov = {fov} * D;
        draw();
        stel.lookAt(at, 0);  // the middle of the view depends on the field of the last frame
        wake(1000);
    }})()""")
    loaded = -1
    while loaded != (now := await b.worker(LOADED)):
        loaded = now
        await asyncio.sleep(1)
    await b.worker("draw(), stel.canvas.getContext('webgl').readPixels(0, 0, 1, 1, 6408, 5121, new Uint8Array(4))")


async def photo(b):
    """The sky alone, and its middle in it, in dots. Without what lies over it: a high card covers half a planet, and its red button passes for the Red Spot."""
    hide = "for (const e of document.querySelectorAll('body > :not(canvas)')) e.style.visibility = %s; 1"
    await b.js("{ " + hide % "'hidden'" + " }")
    shot = await b.call("Page.captureScreenshot", format="png")
    await b.js("{ " + hide % "''" + " }")
    a = np.asarray(Image.open(io.BytesIO(base64.b64decode(shot["data"]))).convert("RGB")).astype(float)
    x, y = await b.worker("[size.width / 2, size.height / 2 - size.width / 5]")
    return a, 2 * x, 2 * y


def apart(a, b):
    """From b to a in seconds of arc: to the east and to the north."""
    return (a[0] - b[0]) * math.cos(math.radians(b[1])) * 3600, (a[1] - b[1]) * 3600


async def numbers(b):
    await place(b, 0, 0)
    for utc, truth in TRUTH.items():
        await clock(b, utc)
        says = {}
        for name, true in truth.items():
            s = await b.worker(f"""(() => {{ const unit = v => v.map(c => c / Math.hypot(...v)), o = stel.getObj('NAME {name}'), [x, y, z] = o.getInfo('radec'), far = Math.hypot(x, y, z), [ra, dec] = stel.c2s([x / far, y / far, z / far]);
                return [stel.anp(ra) / D, dec / D, o.getInfo('phase') * 100, 2 * o.getInfo('radius') / D * 3600, [x / far, y / far, z / far], unit(o.getInfo('pole'))]; }})()""")
            says[name] = s
            if name in MOONS:
                ours, theirs = apart(s, says[MOONS[name]]), apart(true, truth[MOONS[name]])
                off = math.dist(ours, theirs)
                print(f"{utc} {name:9} {ours[0]:+8.1f} {ours[1]:+7.1f} seconds of arc from {MOONS[name]}, Horizons {theirs[0]:+8.1f} {theirs[1]:+7.1f}: {off:.2f} apart")
                assert off < 1, name
                continue
            at, pole = np.array(s[4]), np.array(s[5])
            centric = math.asin(-at @ pole)  # of the middle of the disc, from the centre of the planet; Horizons gives the slope of the ground there
            lat = math.degrees(math.atan(math.tan(centric) / (1 - FLATTENED.get(name, 0)) ** 2))
            east = np.cross([0, 0, 1], at) / np.linalg.norm(np.cross([0, 0, 1], at))
            angle = math.degrees(math.atan2(pole @ east, pole @ np.cross(at, east))) % 360
            print(f"{utc} {name:9} {s[3]:8.2f} seconds of arc (Horizons {true[3]:8.2f}), lit {s[2]:5.1f}% ({true[2]:5.1f}), middle at latitude {lat:+6.2f} ({true[4]:+6.2f}), pole at {angle:6.2f} ({true[5]:6.2f})")
            # The pole is turned against the meridian of the day, ours against the one of 2000: 0.15 degrees at most.
            assert abs(s[3] / true[3] - 1) < 0.002 and abs(s[2] - true[2]) < 0.3 and abs(lat - true[4]) < 0.1 and abs((angle - true[5] + 180) % 360 - 180) < 0.3, name
        b_ = math.degrees(math.asin(-np.array(says["Saturn"][4]) @ np.array(says["Saturn"][5])))
        print(f"{utc} the rings are open by {b_:.2f} degrees")


async def sizes(b):
    """The globe alone: its width along the equator and its height, by the dots that are lit. Half the field on the screen is half the width of the phone."""
    utc = "2027-01-15T21:00"
    await clock(b, utc)
    for name in ("Jupiter", "Mars", "Venus", "Moon", "Saturn"):
        await over(b, name)
        true = 2 * await b.worker(f"stel.getObj('NAME {name}').getInfo('radius')") / math.pi * 180
        for share in (0.05 if name == "Moon" else 0.25, 0.1, 0.5):  # in a view of more than 13 degrees the engine keeps the Moon 16 points wide; a planet of less than 30 points may still be a dot
            fov = true / share
            # Lit from all sides: the edge that is in the night is an edge too. Without the rings, which are wider.
            await look(b, name, fov, f"""orders.night(false); core.stars.visible = core.dsos.visible = core.constellations.visible = core.milkyway.visible = core.planets.hints_visible = ring.visible = dot.visible = border.visible = false;
                core.planets.special_render_target = stel.getObj('NAME {name}'); core.planets.srt_full_brightness = true;""")
            await asyncio.sleep(1)
            a, x, y = await photo(b)
            r = int(390 * share * 1.3) + 8
            cut = a[int(y) - r:int(y) + r, int(x) - r:int(x) + r].max(2)
            lit = cut > 0.25 * np.percentile(cut[cut > 20], 90) if (cut > 20).any() else cut > 255
            wide = 2 * math.sqrt(lit.sum() / math.pi / (1 - FLATTENED.get(name, 0)))  # of the area, as a flattened disc: it does not matter how the planet is turned
            print(f"{name}, {true * 3600:.1f} seconds of arc, field {fov:.3f} degrees: {wide / 2:.1f} points wide, true {390 * share:.1f}")
            if name != "Saturn":
                assert abs(wide / 2 - 390 * share) < max(1, 0.02 * 390 * share), (name, share)
    await b.worker("core.stars.visible = core.dsos.visible = core.constellations.visible = core.milkyway.visible = core.planets.hints_visible = ring.visible = dot.visible = border.visible = true, core.planets.srt_full_brightness = false, 1")


async def nearer(b, names=("Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus")):
    """On 2 January 2027 Mars went out on vjt's phone between a field of 58 minutes of arc and one of 10: its dot had gone away around a globe of one point."""
    for name in names:
        await clock(b, "2027-03-20T20:00" if name == "Venus" else "2027-01-15T21:00")  # in January the middle of Venus is where its night begins
        await over(b, name)
        true = 2 * await b.worker(f"stel.getObj('NAME {name}').getInfo('radius')") / math.pi * 180
        seen = []
        for k in (0, *range(10)):  # the first one twice: the engine's eye comes from another place
            share = 0.125 / 1.6 ** (9 - k)  # of the width of the phone: from less than a point to fifty
            await look(b, name, true / share, "orders.night(false); core.stars.visible = core.dsos.visible = core.constellations.visible = core.milkyway.visible = core.planets.hints_visible = ring.visible = dot.visible = border.visible = false;")
            a, x, y = await photo(b)
            r = int(390 * share * 2.4) + 40  # with the rings
            cut = a[int(y) - r:int(y) + r, max(0, int(x) - r):int(x) + r].max(2)
            middle, lit = (r, min(r, int(x))), cut > cut.max() / 4  # the glow around a dot is less than that
            edge = [next(k for k in range(r) if not lit[int(middle[0] + k * math.sin(t)), int(middle[1] + k * math.cos(t))]) for t in np.linspace(0, 2 * math.pi, 72, endpoint=False)]
            wide = max(map(sum, zip(edge[:36], edge[36:]))) / 2  # the longest way through the middle: moons do not count, and of a half-lit disc it is the diameter
            if "SHOTS" in os.environ:
                Image.fromarray(a[int(y) - 160:int(y) + 160, int(x) - 160:int(x) + 160].astype("uint8")).save(f"{os.environ['SHOTS']}/{name}-{k}.png")
            seen.append((390 * share, wide, np.median(cut[r - 4:r + 4, middle[1] - 4:middle[1] + 4])))
        print(f"{name}, {true * 3600:.1f} seconds of arc: globe -> seen, points (light in the middle, of 255): " + ", ".join(f"{g:.1f} -> {w:.1f} ({l:.0f})" for g, w, l in seen))
        for (_, before, _), (globe, wide, light) in zip(seen[1:], seen[2:]):  # the engine's eye gets used to the light, and a dot shrinks with it, by less than a third from one step to the next
            assert wide > before * 2 / 3 and wide > globe - 1 and light > 64, (name, globe)
    await b.worker("core.stars.visible = core.dsos.visible = core.constellations.visible = core.milkyway.visible = core.planets.hints_visible = ring.visible = dot.visible = border.visible = true")


# Seven pictures by T. Akutsu and P. Casquinha on ALPO-Japan Latest, with the time and the central meridian (System II) written on them; the longitude of the spot is measured on them, like here.
SEEN = {"2026-12-20T17:53:54": (105.6, 99.6), "2026-12-25T16:54:54": (101.7, 100.0), "2026-12-26T03:00:42": (107.9, 100.3), "2026-12-27T18:43:18": (108.0, 101.1), "2026-12-30T15:52:48": (95.9, 99.3)}


async def spot(b):
    off = []
    for utc, (meridian, there) in SEEN.items():
        await clock(b, utc)
        await over(b, "Jupiter")
        diameter = 2 * await b.worker("stel.getObj('NAME Jupiter').getInfo('radius')") / math.pi * 180
        await look(b, "Jupiter", diameter / 0.9, "orders.night(false); core.planets.hints_visible = ring.visible = dot.visible = border.visible = false;")
        a, x, y = await photo(b)
        pole = await b.worker("""(() => { const o = stel.getObj('NAME Jupiter'), p = o.getInfo('radec').slice(0, 3), far = Math.hypot(...p), at = p.map(v => v / far), q = o.getInfo('pole').map((v, i, all) => v / Math.hypot(...all));
            const [a, b] = [at, at.map((v, i) => v + 1e-5 * q[i])].map(v => stel.c2s(stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', [...v, 0]))); return Math.atan2(stel.anpm(b[0] - a[0]) * Math.cos(a[1]), b[1] - a[1]); })()""")
        radius = 780 * 0.45
        turned = np.asarray(Image.fromarray(a[int(y) - 400:int(y) + 400, :780].astype("uint8")).rotate(math.degrees(pole), Image.BICUBIC)).astype(float)  # its north up
        yy, xx = np.mgrid[:800, :780]
        u, v = (xx - 390 - (x - 390)) / radius, (yy - 400) / radius / 0.93513
        red = np.where((u * u + v * v < 0.8) & (v > 0.22) & (v < 0.52), turned[..., 0] - turned[..., 2], 0)
        weight = np.maximum(red - 0.72 * np.percentile(red[red > 0], 99.5), 0)
        right, down = (weight * u).sum() / weight.sum(), (weight * v).sum() / weight.sum()
        ours = meridian - math.degrees(math.asin(right / math.sqrt(1 - down * down)))
        off.append(ours - there)
        print(f"{utc}: the spot is at {ours:.1f} degrees of System II, in the observer's picture at {there}: {off[-1]:+.1f}, {abs(off[-1]) / 360 * 595.7:.0f} minutes")
    assert abs(np.mean(off)) < 2, off


# The telescope looks at Jupiter with an eyepiece that shows a quarter of a degree; from here on the sky does not hear that the mount is parked.
IN_EYEPIECE = """{ const seen = stel.getObj('NAME Jupiter').getInfo('radec').slice(0, 3), far = Math.hypot(...seen), [ra, dec] = stel.c2s(stel.convertFrame(core.observer, 'ICRF', 'ASTROM', [...seen.map(v => v / far), 0]));
    orders.telescope({ ra: stel.anp(ra) / H, dec: dec / D }); orders.frame({ width: 15, height: 15, round: true });
    orders.telescope = () => 0; }"""


async def pictures(b):
    for name, body, utc, fov in (("jupiter", "Jupiter", "2026-12-26T03:00:42", 0.03), ("jupiter-moons", "Jupiter", "2027-01-15T21:00", 0.3), ("saturn", "Saturn", "2027-01-15T18:00", 0.02),
                                 ("mars", "Mars", "2027-01-15T23:00", 0.008), ("venus", "Venus", "2027-01-15T06:00", 0.015), ("moon", "Moon", "2027-01-15T19:00", 0.65), ("moon-near", "Moon", "2027-01-15T19:00", 0.2),
                                 ("jupiter-eyepiece", "Jupiter", "2026-12-26T03:00:42", 0.27)):
        await clock(b, utc)
        await over(b, body)
        await b.worker(IN_EYEPIECE if name == "jupiter-eyepiece" else "orders.telescope(null), orders.frame(null), 1")
        for night in ("false", "true") if name in ("jupiter", "moon") else ("false",):
            await look(b, body, fov, f"orders.night({night});")
            await b.picture(f"app-planet-{name}{'-night' if night == 'true' else ''}")


async def eclipse(b):
    """Horizons (quantity 12): on 4 January 2027 Io goes into the shadow of Jupiter between 18:46 and 18:50, then behind it, and comes out at 21:58."""
    for utc, there in (("2027-01-04T18:40", True), ("2027-01-04T18:54", False), ("2027-01-04T22:04", True)):
        await clock(b, utc)
        await over(b, "Io")
        await look(b, "Io", 0.05, "orders.night(false); orders.telescope(null); core.stars.visible = core.planets.hints_visible = false;")
        a, x, y = await photo(b)
        light = a[int(y) - 4:int(y) + 4, int(x) - 4:int(x) + 4].max()
        print(f"{utc}: where Io is there is {'a' if light > 100 else 'no'} light ({light:.0f} of 255)")
        assert (light > 100) == there
    await b.worker("core.stars.visible = core.planets.hints_visible = true")


async def finger(b):
    await clock(b, "2027-01-15T19:00")
    for body, fov, aside, says in (("Jupiter", 0.03, 60, "Giove"), ("Saturn", 0.02, 30, "Saturno"), ("Moon", 0.65, 130, "Luna"), ("Jupiter", 0.5, 0, "Giove")):
        await over(b, body)
        await look(b, body, fov)
        await b.tap(195 + aside, await b.worker("size.height / 2 - size.width / 5"))
        await asyncio.sleep(1)
        card = (await b.js("document.querySelector('#card').innerText")).replace("\n", " / ")
        print(f"a finger {aside} points beside the middle of {body}, field {fov} degrees: {card[:90]}")
        assert says in card, card
        await b.js("document.querySelector('#shut').click()")  # not under the pictures that come after it


async def work_(b):
    await clock(b, "2026-12-26T03:00:42")
    memory = "[stel.HEAPU8.length / 2 ** 20, performance.memory?.usedJSHeapSize / 2 ** 20].map(Math.round)"
    for body, fovs in (("Jupiter", (30, 1, 0.1, 0.03, 0.01)), ("Saturn", (0.03,)), ("Moon", (30, 1, 0.5, 0.2, 0.05))):
        await over(b, body)
        for fov in fovs:
            await look(b, body, fov, "performance.clearResourceTimings();")
            came = await b.worker("performance.getEntriesByType('resource').reduce((a, e) => [a[0] + 1, a[1] + e.encodedBodySize / 1000], [0, 0]).map(Math.round)")
            print(f"{body}, {fov} degrees: {await work(b):.0f} ms of work for a frame, the engine has {await b.worker(memory)} MB, {came[0]} files came, {came[1]} kB")


async def main():
    wanted = sys.argv[1:] or ["numbers", "sizes", "nearer", "spot", "eclipse", "finger", "pictures", "work"]
    async with Indigo("app-planets") as i, Phone() as b:
        await setup(i)
        await b.go()
        await b.placed(i)
        for name in wanted:
            print(f"--- {name}")
            await {"numbers": numbers, "sizes": sizes, "nearer": nearer, "spot": spot, "pictures": pictures, "eclipse": eclipse, "finger": finger, "work": work_}[name](b)
        print("errors:", json.dumps(b.errors))


if __name__ == "__main__":
    asyncio.run(main())
