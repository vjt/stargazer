#!/usr/bin/env python3
"""The app recognises the sky in a picture, in a phone-sized browser, with a finger, against the simulators.

usage: app_solve.py [PART ...]     (all of them if none is given)

  center  a trial picture says how far the telescope is beside the object, "Centra" brings it there, and the next picture shows it; the frame in the sky turns
  lost    the mount is wrong by 25 degrees: the page says how far it has searched, finds the place, and Centra goes to the object
  blind   a dark picture says so; one of no sky at all says what may be wrong while it is looked for, and the next picture ends that
The simulated camera shows no true sky: the pictures are made here, in the page, from the app's own star tiles and from where the mount is, with a mount
that is wrong by a known amount, a camera that is turned, and a focal length that is not the one that is typed. Needs app/stars (docker/stars).
"""
import asyncio
import json
import sys

from app_browser import URL, Phone
from app_walk import FAR, calm, search, up
from indigo import Indigo

I, M = "Imager Agent", "Mount Agent"
# Before the page's own scripts. `error`: degrees by which the mount is wrong, in right ascension (on the sky) and declination. It learns the truth as a
# mount does: with an order to synchronise the place that it is told becomes the one where it looks.
SKY = r"""(() => {
  const sky = globalThis.fake = { error: [0.11, -0.07], turn: 0.6, mirrored: -1, focal: 1.02 * 1140 / 5.2 * 1000, kind: 'stars', at: null, goal: null, synced: 0, made: 0 };
  const D = Math.PI / 180, dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const truth = () => { const dec = sky.at.dec + sky.error[1]; return { ra: sky.at.ra + sky.error[0] / 15 / Math.cos(sky.at.dec * D), dec }; };
  sky.truth = truth;
  const ws = new WebSocket(location.origin.replace('http', 'ws') + '/');
  ws.onopen = () => ws.send(JSON.stringify({ getProperties: { version: 512, client: 'sky', device: 'Mount Agent', name: 'MOUNT_EQUATORIAL_COORDINATES' } }));
  ws.onmessage = ({ data }) => { const [, b] = Object.entries(JSON.parse(data))[0]; if (b.name !== 'MOUNT_EQUATORIAL_COORDINATES' || !b.items) return;
    for (const i of b.items) if (i.value !== undefined && ['RA', 'DEC'].includes(i.name)) sky.at = { ...sky.at, [i.name.toLowerCase()]: i.value }; };  // only what changed is said
  const send = WebSocket.prototype.send;
  WebSocket.prototype.send = function (m) {
    const order = typeof m === 'string' && Object.values(JSON.parse(m))[0], of = n => order.items?.find(i => i.name === n)?.value;
    if (order?.name === 'AGENT_MOUNT_EQUATORIAL_COORDINATES') sky.goal = { ra: of('RA'), dec: of('DEC') };
    if (order?.name === 'AGENT_START_PROCESS' && of('SYNC')) { const t = truth(); sky.synced++; sky.error = [(t.ra - sky.goal.ra) * 15 * Math.cos(t.dec * D), t.dec - sky.goal.dec]; }
    return send.call(this, m);
  };
  async function picture() {
    const { catalogue } = await import('/app/solve.js'), { place, spot } = await import('/app/axis.js'), width = 800, height = 600, { kind, turn, mirrored } = sky;
    const paper = new OffscreenCanvas(width, height), ink = paper.getContext('2d'), dots = ink.createImageData(width, height), light = new Float32Array(width * height), list = [];
    sky.shown = truth();
    if (kind === 'stars') {
      const v = place(sky.shown.ra * 15 * D, sky.shown.dec * D), far = Math.hypot(v[0], v[1]), east = [-v[1] / far, v[0] / far, 0], north = [-v[2] * v[0] / far, -v[2] * v[1] / far, far], c = Math.cos(turn), s = Math.sin(turn);
      const right = v.map((_, i) => s * north[i] - c * east[i]), down = v.map((_, i) => -c * north[i] - s * east[i]);
      const around = catalogue(['/app/sky/data/stars/', '/app/stars/'], async (set, path) => { const a = await fetch(set + path); return a.ok ? new Uint8Array(await a.arrayBuffer()) : null; });
      sky.look = [right, down, v];
      for (const star of await around(v, 1050 / sky.focal, 400)) list.push([...spot([dot(right, star), dot(down, star), dot(v, star)], { focal: sky.focal / 2, mirrored }, { width, height }), star[3]]);  // half as many points as the camera has, as the JPEG of a Canon
    }
    if (kind === 'lamps') for (let n = 0; n < 40; n++) list.push([20 + 760 * Math.random(), 20 + 560 * Math.random(), 11 + 3 * Math.random()]);
    for (const [a, b, mag] of list) if (a > 7 && a < width - 8 && b > 7 && b < height - 8) for (let j = -7; j <= 7; j++) for (let k = -7; k <= 7; k++) {
      const p = Math.round(a) + k, q = Math.round(b) + j;
      light[q * width + p] += 120 * 10 ** (-0.4 * (mag - 13)) * Math.exp(-((p - a) ** 2 + (q - b) ** 2) / 3);
    }
    for (let i = 0; i < light.length; i++) { dots.data[4 * i] = dots.data[4 * i + 1] = dots.data[4 * i + 2] = 20 + 6 * Math.random() + light[i]; dots.data[4 * i + 3] = 255; }
    ink.putImageData(dots, 0, 0);
    sky.made++;
    return paper.convertToBlob({ type: 'image/jpeg', quality: 0.9 });
  }
  const post = Worker.prototype.postMessage;
  Worker.prototype.postMessage = function (m, ...rest) {
    if (!m?.path?.startsWith('/blob')) return post.call(this, m, ...rest);
    picture().then(jpeg => post.call(this, { ...m, jpeg }, ...rest));
  };
})()"""
# And in the thread that reads it: the picture comes with the message, and the tiles from the site.
READER = """(() => { let jpeg; const real = fetch; addEventListener('message', e => { jpeg = e.data.jpeg || jpeg; });
  fetch = async (...what) => { await new Promise(done => setTimeout(done)); return jpeg && String(what[0]).startsWith('/blob') ? new Response(jpeg) : real(...what); }; })()"""


KEPT = "if (location.protocol.startsWith('http')) localStorage.stargazer = JSON.stringify({ pictures: { count: 2, seconds: 1 } });"


async def begin(i, b, focal=1140):
    await calm(i)
    await i.change(I, "CCD_LENS", {"FOCAL_LENGTH": focal / 10})
    await b.call("Page.addScriptToEvaluateOnNewDocument", source=KEPT + SKY)
    await b.call("Page.navigate", url=URL)
    await b.until("document.querySelector('#words h1')", 10)
    await b.js(f"fake.focal *= {focal} / 1140; 0")
    await asyncio.sleep(1)
    for reader in b.readers:
        await b.worker(READER, reader)
    target = next(n for n, h in await up(b) if h > 25 and n in FAR)
    await search(b, target.split()[-1].upper()[:5], target)
    await b.vai()
    await b.until("document.querySelector('#words p')?.innerText === 'Puntato su'", 60)
    await b.press("Foto", "#acts")
    return target


async def trial(b):
    before = await b.js("fake.made")
    await b.press("Prova", ".verdict")
    await b.until(f"fake.made > {before}", 30)


BESIDE = "document.querySelector('.verdict')?.innerText.split('\\n').find(l => l.includes('dal centro della foto'))"


async def centers(b):
    """Centra, and what the next picture says."""
    made = await b.js("fake.made")
    await b.press("Centra", ".verdict")
    await b.until(f"fake.made > {made} && {BESIDE}", 90)
    said, error = await b.js(BESIDE), await b.js("Math.hypot(...fake.error) * 3600")
    print(f"after Centra: {said}; the mount is wrong by {error:.1f} seconds of arc")
    assert await b.js("fake.synced") == 1 and error < 2 and "″" in said, said


async def center(i, b):
    target = await begin(i, b)
    await trial(b)
    await b.until(BESIDE, 30)
    said = await b.js(BESIDE)
    print("the first picture:", said)
    assert said.startswith(target) and "7,8′" in said, said  # 0.11 and 0.07 degrees
    kept = await b.js("JSON.parse(localStorage.stargazer).lens")
    true = await b.js("({ lens: fake.focal, turn: fake.turn, mirrored: fake.mirrored })")
    print("the camera:", kept, true)
    assert abs(kept["lens"] / true["lens"] - 1) < 2e-3 and abs(kept["turn"] - true["turn"]) < 2e-3 and kept["mirrored"] == true["mirrored"]
    await b.picture("app-solve-beside")
    await centers(b)
    await b.picture("app-solve-there")
    await b.press("Chiudi")
    # the frame in the sky lies as the camera does
    await asyncio.sleep(1)
    edge = await b.worker("(() => { const whole = edges.whole[0][0], [x, y] = [whole[0] * D, whole[1] * D]; return [Math.cos(y) * Math.cos(x), Math.cos(y) * Math.sin(x), Math.sin(y)]; })()")  # the corner that is right and up in the picture
    row = await b.js("fake.look")
    x, y, z = (sum(r[k] * edge[k] for k in range(3)) for r in row)
    half = 800 / (true["lens"])
    print(f"the corner of the frame is {x / z / half:.3f} to the right and {-y / z / half * 4 / 3:.3f} up; 1 and 1 are the corner of the picture")
    assert abs(x / z / half - 1) < 0.05 and abs(-y / z / half * 4 / 3 - 1) < 0.05  # 0.02 of it: the focal length that was typed
    await b.picture("app-solve-frame")


async def lost(i, b):
    await begin(i, b, 300)  # a short telescope sees more of the sky at once
    await trial(b)  # a good picture: from now on it knows the camera
    await b.until(BESIDE, 30)
    await b.js("fake.error = [3, -25]; 0")
    await trial(b)
    await b.until("/Non guarda entro \\d+°/.test(document.querySelector('.verdict').innerText)", 60)
    await b.picture("app-solve-lost")
    began = asyncio.get_event_loop().time()
    while not (said := await b.js(BESIDE)):
        print(await b.js("document.querySelector('.verdict').innerText.match(/entro \\d+°/)?.[0]"), flush=True)
        await asyncio.sleep(10)
    print(f"found after {asyncio.get_event_loop().time() - began:.0f} more seconds:", said)
    await centers(b)


async def blind(i, b):
    await begin(i, b)
    for kind, why in (("dark", "vedo solo buio"), ("lamps", "se non è a fuoco")):
        await b.js(f"fake.kind = {json.dumps(kind)}; 0")
        await trial(b)
        await b.until(f"document.querySelector('.verdict').innerText.includes({json.dumps(why)})", 90)
        assert not await b.js("[...document.querySelectorAll('.verdict button')].some(b => b.innerText === 'Centra')")
        print(kind + ":", await b.js("document.querySelector('.verdict').innerText.split('\\n').find(l => l.includes('dove guarda') || l.includes('Non guarda'))"))
    await b.js("fake.kind = 'stars'; 0")
    await trial(b)
    await b.until(BESIDE, 30)
    print("stars again:", await b.js(BESIDE))


PARTS = {"center": center, "lost": lost, "blind": blind}


async def main():
    async with Indigo("solve") as i:
        for name in sys.argv[1:] or PARTS:
            async with Phone() as b:
                await PARTS[name](i, b)
                assert not b.errors, b.errors
                print(f"== {name}: good")


if __name__ == "__main__":
    asyncio.run(main())
