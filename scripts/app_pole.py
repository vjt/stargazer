#!/usr/bin/env python3
"""The axis brought to the pole, in a phone-sized browser, with a finger, against the simulators.

usage: app_pole.py [PART ...]     (all of them if none is given)

  whole   it turns by itself and says what is wrong; the knobs are turned; a slow phone; clouds; the end, and again without turning, also after the page was closed
  stops   under clouds the pictures go on and the mount stands still; when the stars come late it asks; STOP, and another page, end the turning
  twice   clouds after the first turn: it waits there; he ends it, closes the page and begins again: it goes back first, and the turns do not add up
  mute    the camera gives no picture, at the start and after a turn: it is asked again, and nobody speaks of clouds; then the sky closes after two pictures
  forget  INDIGO makes the camera's agent Busy for some milliseconds when the mount starts: that ends nothing
The simulated cameras know nothing of the pole: the pictures are made here, in the page, from the same stars and from where the mount is,
with an axis that is wrong by a known amount. Pictures go to docs/screenshots/app-*.jpg.
"""
import asyncio
import json
import sys

from app_browser import SITE, URL, Phone
from app_walk import SMALL, STOP_ON_TOP, calm, not_red
from indigo import Indigo
from mount import M

CAMERA = "CCD Bahtinov Mask Simulator"  # one that neither guides nor takes the pictures
# Before the page's own scripts: what INDIGO's camera shows is changed on its way to the thread that reads it.
SKY = """(() => {
  delete HTMLCanvasElement.prototype.transferControlToOffscreen;  // no sky behind the page: drawn without a graphics chip it takes all the time that there is
  const sky = globalThis.fake = { up: 12, right: 5, clouds: false, turned: [], ra: null, lon: null, readers: 0, mute: 0, slow: 0, rings: [], offers: 0, old: 0, path: null, titles: [] };
  setInterval(() => { const now = document.querySelector('.verdict h1')?.innerText; if (now && now !== sky.titles.at(-1)) sky.titles.push(now); }, 50);
  globalThis.Worker = class extends Worker { constructor(url, how) { super(url, how); if (String(url).includes('picture-worker')) sky.readers++; } };
  const ws = new WebSocket(location.origin.replace('http', 'ws') + '/');
  ws.onopen = () => ws.send(JSON.stringify({ getProperties: { version: 512, client: 'sky', device: 'Mount Agent' } }));
  ws.onmessage = ({ data }) => { const [, b] = Object.entries(JSON.parse(data))[0];
    for (const i of b?.items || []) { if (b.name === 'MOUNT_EQUATORIAL_COORDINATES' && i.name === 'RA') sky.ra = i.value * 15; if (b.name === 'GEOGRAPHIC_COORDINATES' && i.name === 'LONGITUDE') sky.lon = i.value; } };
  // What the camera says on its way to the page. `mute`: so many exposures end without a picture, as the true one does now and then. A picture that
  // the page takes before the camera has offered a new one is `old`. `slow`: so many seconds until a picture has come to the phone.
  const real = Object.getOwnPropertyDescriptor(WebSocket.prototype, 'onmessage');
  function pass(hear, e) {
    const [kind, body] = Object.entries(JSON.parse(e.data))[0];
    if (body?.device === 'CCD Bahtinov Mask Simulator' && body.name === 'CCD_PREVIEW_IMAGE') sky.path = body.items?.find(i => i.name === 'IMAGE')?.value ?? sky.path;
    // The picture of the time before, offered again after the order for the first exposure, as the true camera's was (MEASURED).
    if (body?.device === 'CCD Bahtinov Mask Simulator' && kind.startsWith('def') && body.name === 'CCD_PREVIEW_IMAGE') return setTimeout(hear, 300, e);
    if (body?.device !== 'CCD Bahtinov Mask Simulator' || !kind.startsWith('set') || body.state !== 'Ok') return hear(e);
    if (body.name === 'CCD_PREVIEW_IMAGE') { if (sky.mute) return; sky.offers++; }
    if (body.name !== 'CCD_EXPOSURE' || !sky.mute) return hear(e);
    sky.mute--;
    hear({ data: JSON.stringify({ [kind]: { ...body, state: 'Alert', message: 'The camera gave no whole picture' } }) });
  }
  Object.defineProperty(WebSocket.prototype, 'onmessage', { ...real, set(hear) { real.set.call(this, e => pass(hear, e)); } });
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
  const write = CanvasRenderingContext2D.prototype.fillText;  // the rings of the target: what is written on them, and how far from the pole
  CanvasRenderingContext2D.prototype.fillText = function (words, x, y) { sky.rings.push([words, Math.round(-y)]); return write.call(this, words, x, y); };
  const post = Worker.prototype.postMessage;
  Worker.prototype.postMessage = function (m, ...rest) {
    if (!sky.path || m?.path?.split('?')[0] !== sky.path) return post.call(this, m, ...rest);  // the main camera may have a picture from before, and the page shows that one too
    if (sky.turned.length >= sky.offers) sky.old++;
    picture().then(jpeg => setTimeout(() => post.call(this, { ...m, jpeg }, ...rest), sky.slow * 1000));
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
    await opened(b, **how)


async def opened(b, **how):
    await b.call("Page.navigate", url=URL)
    await b.until("document.readyState === 'complete' && (globalThis.fake?.lon ?? null) !== null && document.querySelector('#menu').innerText", 20)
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
    await b.press("Menu")
    await b.press("L’asse al polo", "#page")


async def says(b, words, seconds):
    broken = "Il giro si è interrotto"
    await b.until(f"[{words!r}, {broken!r}].some(w => document.querySelector('.verdict')?.innerText.includes(w))", seconds)
    said = (await b.js("document.querySelector('.verdict').innerText")).replace("\n", " / ")
    assert words in said, said
    return said


def from_home(i):
    """Degrees of the right ascension axis from home to the west, as the keeper counts them, or nothing on the pole."""
    at = i.get("Keeper", "AXES", "AT")
    return json.loads(at)["ra"] if at else None


def farthest(i):
    """The list of all of them from now on, the one of now first."""
    seen = [from_home(i) or 0]
    i.listeners.append(lambda now, kind, body: seen.append(from_home(i) or 0) if body.get("name") == "AXES" else None)
    return seen


def near(seen):
    # 25 degrees, and the simulated mount tells of its place only each 7.5: what it still goes after that is less than twice as much.
    return max(map(abs, seen)) < 25 + 2 * 7.5


async def ready(i):
    """At home and out of the park: the pole, with the weights down."""
    await calm(i)
    await i.change(M, "MOUNT_PARK", {"UNPARKED": True})
    await i.until(lambda: i.get(M, "MOUNT_PARK", "UNPARKED") and i.state(M, "MOUNT_PARK") == "Ok", 10, "the mount to leave its park")
    await i.change(M, "MOUNT_TRACKING", {"ON": True})
    await i.until(lambda: i.get(M, "MOUNT_TRACKING", "ON"), 5, "the mount to follow")


async def whole(i, b):
    await begin(b)
    await b.picture("app-90-pole")
    seen = farthest(i)
    await b.press("Comincia", ".verdict")
    print(" ", await says(b, "Gira: 1 di 3", 30))
    await b.picture("app-91-turns")
    await b.tap(200, 500)  # a finger somewhere else does not end it
    print(" ", await says(b, "Per ora: alza 12′, verso destra", 30))
    said = await says(b, "Manca", 45)
    print(" ", said)
    turned = [round(x) for x in await b.js("fake.turned")]
    print("  pictures at", turned, "from home at most", max(seen, key=abs))
    assert ("Alza 12′" in said) and any(f"Verso destra {x}′" in said for x in ("4,8", "4,9", "5,0", "5,1", "5,2")), said
    assert max(turned) - min(turned) > 2 * 20 and near(seen), (turned, seen)
    assert abs(from_home(i)) < 10, f"it did not come back: {from_home(i)}"
    await b.picture("app-92-live")
    assert not not_red((await b.call("Page.captureScreenshot", format="png"))["data"]) > 70, "at night only red"
    assert await b.js(STOP_ON_TOP), "STOP is covered"
    assert not [x for x in await b.js(SMALL) if x], "small buttons"
    await b.js("fake.rings = []; fake.up = -3; fake.right = -40; 0")
    print(" ", await says(b, "Si muove", 15))
    print(" ", await says(b, "È fermo", 15))
    assert "Verso sinistra 40′" in await says(b, "Manca", 1)
    places = sorted({far for words, far in await b.js("fake.rings") if words == "20′"})
    print("  the ring of 20′, from the pole:", places)
    assert len(places) > 4, "another scale, and nobody saw it come"
    said = await says(b, "Manca", 1)
    assert any(f"Abbassa {x}′" in said for x in ("2,8", "2,9", "3,0", "3,1", "3,2")), said
    counts = "[fake.offers, fake.turned.length]"
    for slow in (0, 3):  # a phone that is slower than the camera leaves pictures out, and the camera does not wait for it
        await b.js(f"fake.slow = {slow}; 0")
        taken, read = await b.js(counts)
        await asyncio.sleep(15)
        taken, read = [now - then for now, then in zip(await b.js(counts), (taken, read))]
        print(f"  {slow} s for a picture on its way: in 15 s the camera gave {taken}, and {read} were read")
    assert read <= 6 and taken > read + 2, (taken, read)
    await b.js("fake.slow = 0; fake.clouds = true; 0")
    said = await says(b, "Non riconosco", 20)
    print(" ", said)
    assert "L’ultima volta che le ho viste" in said and "verso sinistra 40′" in said, said
    await b.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    await b.js("fake.rings = []; fake.clouds = false; fake.up = 0.4; fake.right = -0.3; 0")
    await says(b, "Ci sei", 20)
    print(" ", await says(b, "È fermo", 10))
    edge = await b.js("document.querySelector('canvas.view').clientHeight / 2")
    written = {words for words, far in await b.js("fake.rings") if far < edge}
    assert "2′" in written and written <= {"20′", "50′", "2′"}, f"he wants no movements: {written}"
    await b.picture("app-93-there")
    await b.press("Basta", ".verdict")
    await i.until(lambda: i.get(CAMERA, "CONNECTION", "DISCONNECTED"), 10, "the camera to be let go")
    await opened(b, up=0.4, right=-0.3)
    print(" ", await says(b, "So già", 5))
    await b.picture("app-94-again")
    await b.press("Riprendi", ".verdict")
    print(" ", await says(b, "Ci sei", 20))
    turned = await b.js("fake.turned")
    assert max(turned) - min(turned) < 1, turned
    await b.press("STOP", "nav")
    print(" ", await says(b, "So già", 5))
    await i.until(lambda: not i.get(M, "MOUNT_TRACKING", "ON"), 5, "STOP")


async def stops(i, b):
    # Its Busy lasts for some milliseconds at the beginning and at the end of a movement: which way it turns is said all the while.
    turns = lambda: i.get(M, "MOUNT_MOTION_RA", "WEST") or i.get(M, "MOUNT_MOTION_RA", "EAST")
    ra = lambda: i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "RA") * 15
    # Somebody else has connected the camera already, and wants no pictures for a phone.
    await i.change(CAMERA, "CONNECTION", {"CONNECTED": True})
    await i.until(lambda: i.state(CAMERA, "CCD_PREVIEW"), 10, "the camera")
    await i.change(CAMERA, "CCD_PREVIEW", {"DISABLED": True})
    await begin(b, clouds=True)
    moved = []
    i.listeners.append(lambda *a: moved.append(1) if turns() else None)
    await b.press("Comincia", ".verdict")
    print(" ", await says(b, "Non riconosco", 60))
    await b.until("fake.turned.length > 4", 60)
    await b.picture("app-95-clouds")
    await b.js("fake.clouds = false; 0")
    print(" ", await says(b, "Vedo le stelle", 20))
    shown = await b.js("fake.turned.length")
    await b.until(f"fake.turned.length > {shown + 1}", 20)
    await b.picture("app-96-stars")
    assert not moved and i.get(CAMERA, "CONNECTION", "CONNECTED"), "it moved and nobody had asked"
    for end in ("STOP", "Indietro"):  # the page before it is the menu
        from_here = ra()
        await b.press("Gira" if end == "STOP" else "Comincia", ".verdict")
        await i.until(turns, 30, "the turning")
        await b.press(end, "nav")
        await i.until(lambda: not turns(), 2, f"{end} to end the turning")
        turned = abs((ra() - from_here + 180) % 360 - 180)
        assert turned < 25, f"it had turned all of its 25 degrees before {end}: {turned:.1f}"
        await i.until(lambda: i.get(CAMERA, "CONNECTION", "DISCONNECTED"), 10, "the camera to be let go")
        print(f"  ended by {end} after {turned:.1f} degrees")


async def twice(i, b):
    await begin(b)
    seen = farthest(i)
    await b.press("Comincia", ".verdict")
    await says(b, "Gira: 1 di 3", 30)
    await b.js("fake.clouds = true; 0")
    print(" ", await says(b, "Non riconosco", 30), "at", from_home(i))
    shown, here = await b.js("fake.turned.length"), from_home(i)
    await b.until(f"fake.turned.length > {shown + 3}", 40)
    assert abs(from_home(i) - here) < 1 and here > 15, f"it did not wait there: {here}, {from_home(i)}"
    await b.press("Basta", ".verdict")
    await i.until(lambda: i.get(CAMERA, "CONNECTION", "DISCONNECTED"), 10, "the camera to be let go")
    await opened(b)
    print(" ", await says(b, "prima torna indietro", 5))
    await b.picture("app-97-back")
    assert abs(from_home(i) - here) < 1, "it moved and nobody had asked"
    await b.press("Comincia", ".verdict")
    print(" ", await says(b, "Torna indietro", 30))
    print(" ", await says(b, "Manca", 90), "from home at most", max(seen, key=abs))
    assert near(seen), f"the turns add up: {seen}"
    assert not await b.js("fake.old"), "a picture of the time before"
    await b.press("Basta", ".verdict")


async def mute(i, b):
    await begin(b, mute=2)
    await b.press("Comincia", ".verdict")
    print(" ", await says(b, "2 foto di fila", 30))
    await b.picture("app-98-mute")
    await says(b, "Gira: 1 di 3", 30)
    await b.js("fake.mute = 1; 0")
    print(" ", await says(b, "Il PoleMaster non risponde", 30))
    print(" ", await says(b, "Per ora: alza 12′", 30))
    await b.js("fake.clouds = true; 0")
    titles = await b.js("fake.titles")
    assert "Non riconosco le stelle" not in titles, titles
    await says(b, "Gira: 3 di 3", 60)
    await says(b, "Non riconosco", 60)
    await b.until("document.querySelector('.verdict').innerText.includes('L’ultima volta')", 60)
    await b.js("fake.clouds = false; 0")
    said = await says(b, "Manca", 20)
    print(" ", said)
    assert "Alza 12′" in said and "due foto sole" in said, said


async def forget(i, b):
    await b.call("Page.addScriptToEvaluateOnNewDocument", source=LATE)
    await begin(b)
    await b.press("Comincia", ".verdict")
    await says(b, "Gira: 1 di 3", 30)
    await asyncio.sleep(1.2)
    assert await b.js("lates"), "nothing came late: this proves nothing"
    print(" ", await says(b, "Gira: 1 di 3", 1))
    await b.press("STOP", "nav")


PARTS = {"whole": whole, "stops": stops, "twice": twice, "mute": mute, "forget": forget}


async def main():
    async with Indigo("pole") as i:
        for name in sys.argv[1:] or PARTS:
            await ready(i)
            async with Phone() as b:
                try:
                    await PARTS[name](i, b)
                except Exception:
                    await b.shut()
                    await b.press("Menu", "nav")
                    print("  the last movement:", [w for w in (await b.js("document.querySelector('#sheet').innerText")).split("\n") if "Finito" in w])
                    raise
                assert not b.errors, b.errors
                print(f"== {name}: good\n", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
