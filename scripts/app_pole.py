#!/usr/bin/env python3
"""The axis brought to the pole, in a phone-sized browser, with a finger, against the simulators.

usage: app_pole.py [PART ...]     (all of them if none is given)

  whole   it turns by itself and says what is wrong; the knobs are turned; clouds; the end, and again without turning
  stops   a dark sky does not move the mount; STOP, and another page, end the turning
  forget  INDIGO makes the camera's agent Busy for some milliseconds when the mount starts: that ends nothing
The simulated cameras know nothing of the pole: the pictures are made here, in the page, from the same stars and from where the mount is,
with an axis that is wrong by a known amount. Pictures go to docs/screenshots/app-*.jpg.
"""
import asyncio
import sys

from app_browser import SITE, URL, Phone
from app_walk import SMALL, STOP_ON_TOP, calm, not_red
from indigo import Indigo
from mount import M

CAMERA = "CCD Bahtinov Mask Simulator"  # one that neither guides nor takes the pictures
# Before the page's own scripts: what INDIGO's camera shows is changed on its way to the thread that reads it.
SKY = """(() => {
  delete HTMLCanvasElement.prototype.transferControlToOffscreen;  // no sky behind the page: drawn without a graphics chip it takes all the time that there is
  const sky = globalThis.fake = { up: 12, right: 5, clouds: false, turned: [], ra: null, lon: null, readers: 0 };
  globalThis.Worker = class extends Worker { constructor(url, how) { super(url, how); if (String(url).includes('picture-worker')) sky.readers++; } };
  const ws = new WebSocket(location.origin.replace('http', 'ws') + '/');
  ws.onopen = () => ws.send(JSON.stringify({ getProperties: { version: 512, client: 'sky', device: 'Mount Agent' } }));
  ws.onmessage = ({ data }) => { const [, b] = Object.entries(JSON.parse(data))[0];
    for (const i of b?.items || []) { if (b.name === 'MOUNT_EQUATORIAL_COORDINATES' && i.name === 'RA') sky.ra = i.value * 15; if (b.name === 'GEOGRAPHIC_COORDINATES' && i.name === 'LONGITUDE') sky.lon = i.value; } };
  const RAD = Math.PI / 180, dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], flip = m => [0, 1, 2].map(i => m.map(r => r[i])), times = (a, b) => a.map(r => flip(b).map(c => dot(r, c)));
  const about = ([x, y, z], angle) => { const c = Math.cos(angle), s = Math.sin(angle), t = 1 - c;
    return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y], [t * x * y + s * z, t * y * y + c, t * y * z - s * x], [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]; };
  async function picture() {
    const { sky: stars, earth, spot } = await import('/app/axis.js'), { STARS } = await import('/app/pole-stars.js'), when = Date.now() - 500, ground = earth(when, sky.lon);
    const star = Math.atan2(-ground[0][1], ground[0][0]) / RAD, angle = sky.ra + star;   // to the east of the meridian
    sky.turned.push(((angle % 360) + 540) % 360 - 180);
    const x = -Math.sin(sky.up / 60 * RAD), y = -Math.sin(sky.right / 60 * RAD), far = Math.hypot(x, y) || 1e-9;
    const sits = times(about([0, 0, 1], 0.7), times(about([1, 0, 0], 2 * RAD), about([0, 1, 0], -RAD)));
    const look = flip(times(flip(ground), times(about([-y / far, x / far, 0], Math.asin(far)), times(about([0, 0, 1], angle * RAD), sits))));
    const paper = new OffscreenCanvas(1280, 960), ink = paper.getContext('2d'), dots = ink.createImageData(1280, 960), light = new Float32Array(1280 * 960);
    if (!sky.clouds) stars(when).forEach((v, i) => {
      const at = look.map(r => dot(r, v)), [a, b] = spot(at, { focal: 6700, mirrored: 1 }, { width: 1280, height: 960 }), much = 200 * 10 ** (-0.4 * (STARS[i][2] - 5));
      if (at[2] > 0.9 && a > 5 && a < 1274 && b > 5 && b < 954) for (let j = -4; j <= 4; j++) for (let k = -4; k <= 4; k++) {
        const p = Math.round(a) + k, q = Math.round(b) + j;
        light[q * 1280 + p] += much * Math.exp(-((p - a) ** 2 + (q - b) ** 2) / 2);
      }
    });
    for (let i = 0; i < light.length; i++) { dots.data[4 * i] = dots.data[4 * i + 1] = dots.data[4 * i + 2] = 20 + 6 * Math.random() + light[i]; dots.data[4 * i + 3] = 255; }
    ink.putImageData(dots, 0, 0);
    return paper.convertToBlob({ type: 'image/jpeg', quality: 0.9 });
  }
  const post = Worker.prototype.postMessage;
  Worker.prototype.postMessage = function (m, ...rest) {
    if (!m?.path?.startsWith('/blob')) return post.call(this, m, ...rest);
    picture().then(jpeg => post.call(this, { ...m, jpeg }, ...rest));
  };
})()"""
# And in that thread: the site lets it fetch from nowhere else, so the picture comes with the message.
READER = """(() => { let jpeg; const real = fetch; addEventListener('message', e => { jpeg = e.data.jpeg; });
  fetch = async (...what) => { await new Promise(done => setTimeout(done)); return jpeg ? new Response(jpeg) : real(...what); }; })()"""

# The end of those milliseconds comes late: what the page saw once in twenty times it sees every time.
LATE = r"""(() => { const real = Object.getOwnPropertyDescriptor(WebSocket.prototype, 'onmessage');
  const late = m => /^\s*\{\s*"set/.test(m) && ['"Imager Agent"', '"AGENT_START_PROCESS"', '"Ok"'].every(w => m.includes(w));
  globalThis.lates = 0;
  Object.defineProperty(WebSocket.prototype, 'onmessage', { ...real, set(hear) { real.set.call(this, e => { late(e.data) ? (lates++, setTimeout(hear, 300, e)) : hear(e); }); } });
})()"""


async def begin(b, **how):
    """The app, with the axis wrong by so much, at its page for the pole."""
    # Before the page's own scripts: a page that runs writes its memory again, and the camera would be forgotten.
    kept = f"if (location.protocol.startsWith('http')) localStorage.stargazer = JSON.stringify({{ ...JSON.parse(localStorage.stargazer || '{{}}'), pole: {CAMERA!r} }});"
    await b.call("Page.addScriptToEvaluateOnNewDocument", source=kept + SKY)
    await b.call("Page.navigate", url=URL)
    await b.until("document.readyState === 'complete' && globalThis.fake?.lon && document.querySelector('#menu').innerText", 20)
    for _ in range(50):  # the page has several readers of pictures, and the browser tells of each a moment later: one that is missed here reads what the camera really shows
        if b.readers and len(b.readers) == await b.js("fake.readers"):
            break
        await asyncio.sleep(0.1)
    else:
        raise TimeoutError(f"{len(b.readers)} readers of pictures")
    for reader in b.readers:
        await b.worker(READER, reader)
    for name, value in how.items():
        await b.js(f"fake.{name} = {str(value).lower()}; 0")
    await b.press("Altro")
    await b.press("L’asse al polo", "#page")


async def says(b, words, seconds):
    broken = "Il giro si è interrotto"
    await b.until(f"[{words!r}, {broken!r}].some(w => document.querySelector('.verdict')?.innerText.includes(w))", seconds)
    said = (await b.js("document.querySelector('.verdict').innerText")).replace("\n", " / ")
    assert words in said, said
    return said


async def ready(i):
    await calm(i)
    if i.get(M, "MOUNT_PARK", "PARKED"):
        await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
        await i.until(lambda: i.get(M, "MOUNT_PARK", "UNPARKED") and i.state(M, "MOUNT_PARK") == "Ok", 10, "the mount to leave its park")
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await i.until(lambda: i.get(M, "MOUNT_TRACKING", "ON"), 5, "the mount to follow")


async def whole(i, b):
    await begin(b)
    await b.picture("app-90-pole")
    from_here = i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA")
    await b.press("Comincia", ".verdict")
    print(" ", await says(b, "Gira: 1 di 3", 30))
    await b.picture("app-91-turns")
    await b.tap(200, 500)  # a finger somewhere else does not end it
    said = await says(b, "Manca", 45)
    print(" ", said)
    turned = [round(x) for x in await b.js("fake.turned")]
    print("  pictures at", turned)
    assert ("Alza 12′" in said) and any(f"Verso destra {x}′" in said for x in ("4,8", "4,9", "5,0", "5,1", "5,2")), said
    assert max(turned) - min(turned) > 45, turned
    assert abs((i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA") - from_here + 12) % 24 - 12) * 15 < 10, "it did not come back"
    await b.picture("app-92-live")
    assert not not_red((await b.call("Page.captureScreenshot", format="png"))["data"]) > 70, "at night only red"
    assert await b.js(STOP_ON_TOP), "STOP is covered"
    assert not [x for x in await b.js(SMALL) if x], "small buttons"
    await b.js("fake.up = -3; fake.right = -40; 0")
    print(" ", await says(b, "Verso sinistra 40′", 15))
    said = await says(b, "Manca", 1)
    assert any(f"Abbassa {x}′" in said for x in ("2,8", "2,9", "3,0", "3,1", "3,2")), said
    await b.js("fake.clouds = true; 0")
    print(" ", await says(b, "Non vedo il polo", 20))
    await b.js("fake.clouds = false; fake.up = 0.4; fake.right = -0.3; 0")
    print(" ", await says(b, "Ci sei", 20))
    await b.picture("app-93-there")
    await b.press("Basta", ".verdict")
    await i.until(lambda: i.get(CAMERA, "CONNECTION", "DISCONNECTED"), 10, "the camera to be let go")
    before = len(await b.js("fake.turned"))
    await b.press("Riprendi", ".verdict")
    print(" ", await says(b, "Ci sei", 20))
    turned = (await b.js("fake.turned"))[before:]
    assert max(turned) - min(turned) < 1, turned
    await b.press("STOP", "nav")
    print(" ", await says(b, "So già", 5))
    await i.until(lambda: not i.get(M, "MOUNT_TRACKING", "ON"), 5, "STOP")


async def stops(i, b):
    # Its Busy lasts for some milliseconds at the beginning and at the end of a movement: which way it turns is said all the while.
    turns = lambda: i.get(M, "MOUNT_MOTION_RA", "WEST") or i.get(M, "MOUNT_MOTION_RA", "EAST")
    ra = lambda: i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA") * 15
    await begin(b, clouds=True)
    moved = []
    i.listeners.append(lambda *a: moved.append(1) if turns() else None)
    await b.press("Comincia", ".verdict")
    print(" ", await says(b, "Non riconosco", 60))
    assert not moved, "it moved without seeing the stars"
    await b.js("fake.clouds = false; 0")
    for end in ("STOP", "Chiudi"):
        await b.press("Comincia", ".verdict")
        from_here = ra()
        await i.until(turns, 30, "the turning")
        await b.press(end, "nav")
        await i.until(lambda: not turns(), 2, f"{end} to end the turning")
        turned = abs((ra() - from_here + 180) % 360 - 180)
        assert turned < 25, f"it had turned all of its 25 degrees before {end}: {turned:.1f}"
        await i.until(lambda: i.get(CAMERA, "CONNECTION", "DISCONNECTED"), 10, "the camera to be let go")
        print(f"  ended by {end} after {turned:.1f} degrees")


async def forget(i, b):
    await b.call("Page.addScriptToEvaluateOnNewDocument", source=LATE)
    await begin(b)
    await b.press("Comincia", ".verdict")
    await says(b, "Gira: 1 di 3", 30)
    await asyncio.sleep(1.2)
    assert await b.js("lates"), "nothing came late: this proves nothing"
    print(" ", await says(b, "Gira: 1 di 3", 1))
    await b.press("STOP", "nav")


PARTS = {"whole": whole, "stops": stops, "forget": forget}


async def main():
    async with Indigo("pole") as i:
        for name in sys.argv[1:] or PARTS:
            await ready(i)
            async with Phone() as b:
                try:
                    await PARTS[name](i, b)
                except Exception:
                    await b.press("Chiudi", "nav")
                    await b.press("Altro", "nav")
                    print("  the last movement:", [w for w in (await b.js("document.querySelector('#sheet').innerText")).split("\n") if "Finito" in w])
                    raise
                assert not b.errors, b.errors
                print(f"== {name}: good\n", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
