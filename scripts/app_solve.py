#!/usr/bin/env python3
"""The app recognises the sky in a picture, in a phone-sized browser, with a finger, against the simulators.

usage: app_solve.py [PART ...]     (all of them if none is given)

  center  a trial picture says how far the telescope is beside the object, "Centra" brings it there, and the next picture shows it; the frame in the sky turns
  lost    the mount is wrong by 25 degrees: the page says how far it has searched, finds the place, and Centra goes to the object
  steps   the same with an error so small that the mount is there already for INDIGO: the picture waits for the goto; a STOP in the middle ends all of it
  stale   a picture from before the telescope moved, or that this phone has not seen come, teaches the mount nothing
  shapes  a JPEG with as many points as the camera, one with the words "hold me upright" in it, a camera with binning
  blind   a dark picture says so, and one with too few stars, at once; one of no sky at all says what may be wrong while it is looked for, and the next picture ends that
  tiles   star tiles that do not come, or come late
  rest    who leaves the page, or puts the phone away, ends the search of the whole sky, and a series never begins one
  poor    without the faint stars the page says what is missing, and nothing else changes
  own     true pictures, from a folder that is not in here: PICTURES=folder with list.json and the JPEGs; skipped without it
The simulated camera shows no true sky: the pictures are made here, in the page, from the app's own star tiles and from where the mount is, with a mount
that is wrong by a known amount, a camera that is turned, and a focal length that is not the one that is typed. Needs app/stars (docker/stars).
"""
import asyncio
import base64
import json
import math
import os
import pathlib
import sys

from app_browser import URL, Phone
from app_walk import FAR, calm, search, up
from indigo import Indigo

I, M = "Imager Agent", "Mount Agent"
# Before the page's own scripts. `error`: degrees by which the mount is wrong, in right ascension (on the sky) and declination. It learns the truth as a
# mount does: with an order to synchronise the place that it is told becomes the one where it looks.
SKY = r"""(() => {
  const sky = globalThis.fake = { error: [0.11, -0.07], turn: 0.6, mirrored: -1, focal: 1.02 * 1140 / 5.2 * 1000, kind: 'stars', wide: 800, held: false, at: null, goal: null, synced: 0, made: 0, seen: 0 };
  const { drawImage, arc } = CanvasRenderingContext2D.prototype;  // whether the picture that is shown has the ring around the object
  CanvasRenderingContext2D.prototype.drawImage = function (...what) { if (this.canvas.className === 'view') sky.ring = false; return drawImage.apply(this, what); };
  CanvasRenderingContext2D.prototype.arc = function (...what) { if (this.canvas.className === 'view') sky.ring = true; return arc.apply(this, what); };
  const D = Math.PI / 180, dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const truth = () => { const dec = sky.at.dec + sky.error[1]; return { ra: sky.at.ra + sky.error[0] / 15 / Math.cos(sky.at.dec * D), dec }; };
  sky.truth = truth;
  const ws = new WebSocket(location.origin.replace('http', 'ws') + '/');
  ws.onopen = () => ws.send(JSON.stringify({ getProperties: { version: 512, client: 'sky', device: 'Mount Agent', name: 'MOUNT_EQUATORIAL_COORDINATES' } }));
  ws.onmessage = ({ data }) => { const [, b] = Object.entries(JSON.parse(data))[0]; if (b.name !== 'MOUNT_EQUATORIAL_COORDINATES' || !b.items) return;
    for (const i of b.items) if (i.value !== undefined && ['RA', 'DEC'].includes(i.name)) sky.at = { ...sky.at, [i.name.toLowerCase()]: i.value }; };  // only what changed is said
  const send = WebSocket.prototype.send;
  WebSocket.prototype.send = function (m) {
    sky.hears = (kind, name, state, items) => this.dispatchEvent(new MessageEvent('message', { data: JSON.stringify({ [`set${kind}Vector`]: { device: 'Imager Agent', name, state, items: Object.entries(items).map(([name, value]) => ({ name, value })) } }) }));
    const order = typeof m === 'string' && Object.values(JSON.parse(m))[0], of = n => order.items?.find(i => i.name === n)?.value;
    if (order?.name === 'AGENT_MOUNT_EQUATORIAL_COORDINATES') sky.goal = { ra: of('RA'), dec: of('DEC') };
    if (order?.name === 'ASK' && sky.slow) return void (sky.late = () => send.call(this, m));  // the keeper is asked before a goto: a line that is slow at that moment
    if (order?.name === 'AGENT_START_PROCESS' && of('SYNC')) { const t = truth(); sky.synced++; sky.error = [(t.ra - sky.goal.ra) * 15 * Math.cos(t.dec * D), t.dec - sky.goal.dec]; }
    return send.call(this, m);
  };
  async function picture() {
    const { catalogue } = await import('/app/solve.js'), { place, spot } = await import('/app/axis.js'), { kind, turn, mirrored, wide: width } = sky, height = width * 3 / 4, size = width / 1600;  // of the camera's 1600 points
    const paper = new OffscreenCanvas(width, height), ink = paper.getContext('2d'), dots = ink.createImageData(width, height), light = new Float32Array(width * height), list = [];
    if (sky.same && sky.last) { sky.made++; return sky.last; }
    sky.shown = truth();
    if (kind === 'stars') {
      const v = place(sky.shown.ra * 15 * D, sky.shown.dec * D), far = Math.hypot(v[0], v[1]), east = [-v[1] / far, v[0] / far, 0], north = [-v[2] * v[0] / far, -v[2] * v[1] / far, far], c = Math.cos(turn), s = Math.sin(turn);
      const right = v.map((_, i) => s * north[i] - c * east[i]), down = v.map((_, i) => -c * north[i] - s * east[i]);
      const around = catalogue(['/app/sky/data/stars/', '/app/stars/'], async (set, path) => { const a = await fetch(set + path); return a.ok ? new Uint8Array(await a.arrayBuffer()) : null; });
      sky.look = [right, down, v];
      for (const star of await around(v, 1050 / sky.focal, 400)) list.push([...spot([dot(right, star), dot(down, star), dot(v, star)], { focal: sky.focal * size, mirrored }, { width, height }), star[3]]);
    }
    if (kind === 'lamps' || kind === 'few') for (let n = 0; n < (kind === 'few' ? 5 : 40); n++) list.push([20 + 760 * Math.random(), 20 + 560 * Math.random(), 11 + 3 * Math.random()]);
    for (const [a, b, mag] of list) if (a > 7 && a < width - 8 && b > 7 && b < height - 8) for (let j = -7; j <= 7; j++) for (let k = -7; k <= 7; k++) {
      const p = Math.round(a) + k, q = Math.round(b) + j;
      light[q * width + p] += 120 * 10 ** (-0.4 * (mag - 13)) * Math.exp(-((p - a) ** 2 + (q - b) ** 2) / 3);
    }
    for (let i = 0; i < light.length; i++) { dots.data[4 * i] = dots.data[4 * i + 1] = dots.data[4 * i + 2] = 20 + 6 * Math.random() + light[i]; dots.data[4 * i + 3] = 255; }
    ink.putImageData(dots, 0, 0);
    sky.made++;
    const jpeg = await paper.convertToBlob({ type: 'image/jpeg', quality: 0.9 });
    // what a camera that hangs on its side writes: whoever looks at the picture has to turn it by a quarter
    const held = [0xff, 0xe1, 0, 34, ...[...'Exif\0\0II*\0'].map(c => c.charCodeAt()), 8, 0, 0, 0, 1, 0, 0x12, 1, 3, 0, 1, 0, 0, 0, 6, 0, 0, 0, 0, 0, 0, 0];
    return sky.last = sky.held ? new Blob([jpeg.slice(0, 2), new Uint8Array(held), jpeg.slice(2)]) : jpeg;
  }
  const post = Worker.prototype.postMessage;
  Worker.prototype.postMessage = function (m, ...rest) {
    if (!m?.path?.startsWith('/blob')) return post.call(this, m, ...rest);
    if (!this.heard) this.heard = this.addEventListener('message', ({ data }) => { if (data.picture) requestAnimationFrame(() => requestAnimationFrame(() => sky.seen++)); }) || true;
    picture().then(jpeg => post.call(this, { ...m, jpeg }, ...rest));
  };
})()"""
# And in the thread that reads it: the picture comes with the message, and the tiles from the site, or not (`tiles`). `searches`: how often it has said how far it is.
# `line`: the picture comes at once, or in ten parts in three seconds ('slow'), or half of it ('breaks').
READER = """(() => { let jpeg; const real = fetch, post = postMessage; addEventListener('message', e => { jpeg = e.data.jpeg || jpeg; });
  Object.assign(globalThis, { line: 'good', tiles: 'come', searches: 0, free: () => {} });
  postMessage = (m, ...rest) => { if ('search' in m) searches++; post(m, ...rest); };
  const drips = () => new Response(new ReadableStream({ async start(out) {
    const bytes = new Uint8Array(3e6), part = 3e5;  // as heavy as a camera's: what follows the end of a JPEG is not looked at
    bytes.set(new Uint8Array(await jpeg.arrayBuffer()));
    for (let at = 0; at < bytes.length; at += part) {
      if (line === 'breaks' && at > bytes.length / 2) return out.error(new TypeError('the line'));
      out.enqueue(bytes.slice(at, at + part));
      await new Promise(done => setTimeout(done, 300));
    }
    out.close();
  } }), { headers: { 'Content-Length': 3e6 } });
  fetch = async (...what) => {
    await new Promise(done => setTimeout(done));
    if (jpeg && String(what[0]).startsWith('/blob')) return line === 'good' ? new Response(jpeg) : drips();
    if (tiles === 'break' && String(what[0]).endsWith('.eph')) throw new TypeError('the line');
    if (tiles === 'wait' && String(what[0]).endsWith('.eph')) await new Promise(done => { const before = free; free = () => { before(); done(); }; });
    return real(...what);
  }; })()"""


KEPT = "if (location.protocol.startsWith('http')) localStorage.stargazer = JSON.stringify({ pictures: { count: 2, seconds: 1 } });"


async def begin(i, b, focal=1140, seconds=1):
    await calm(i)
    await i.change(I, "CCD_LENS", {"FOCAL_LENGTH": focal / 10})
    await b.call("Page.addScriptToEvaluateOnNewDocument", source=KEPT.replace("seconds: 1", f"seconds: {seconds}") + SKY)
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
    """Until the page shows it: as long as it is on its way, what the page says is of the one before."""
    before = await b.js("fake.seen")
    await b.press("Prova", ".verdict")
    await b.until(f"fake.seen > {before}", 30)


SAID = "(document.querySelector('.caption:not([hidden])')?.innerText || '')"  # of the picture
BESIDE = SAID + ".split('\\n').find(l => l.includes('dal centro della foto'))"


async def centers(b, most=2):
    """Centra, and what the next picture says: not more than `most` seconds of arc."""
    made = await b.js("fake.made")
    await b.press("Centra", ".verdict")
    await b.until(f"fake.made > {made} && {BESIDE}", 90)
    said, error = await b.js(BESIDE), await b.js("Math.hypot(...fake.error) * 3600")
    print(f"after Centra: {said}; the mount is wrong by {error:.1f} seconds of arc")
    assert await b.js("fake.synced") == 1 and error < most and "″" in said, said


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


async def lost(i, b):
    await begin(i, b, 300)  # a short telescope sees more of the sky at once
    await trial(b)  # a good picture: from now on it knows the camera
    await b.until(BESIDE, 30)
    await b.js("fake.error = [3, -25]; 0")
    await trial(b)
    await b.until(f"/Non guarda entro \\d+°/.test({SAID}) && (fake.early ??= String(fake.ring))", 60)
    await b.picture("app-solve-lost")
    assert await b.js("fake.early") == "false", "the ring is where the object was in the picture before"
    began = asyncio.get_event_loop().time()
    while not (said := await b.js(BESIDE)):
        print(await b.js(SAID + ".match(/entro \\d+°/)?.[0]"), flush=True)
        await asyncio.sleep(10)
    print(f"found after {asyncio.get_event_loop().time() - began:.0f} more seconds:", said)
    await centers(b)


WORDS = f"({SAID} + '\\n' + document.querySelector('.verdict').innerText)"
CENTRA = "[...document.querySelectorAll('.verdict button')].some(b => ['Centra', 'Impara da qui'].includes(b.innerText))"
STALE = SAID + ".includes('Per centrare fanne un’altra')"


async def says(b, words, seconds=30):
    await b.until(f"{WORDS}.includes({json.dumps(words)})", seconds)


async def readers(b, code):
    """In each thread that reads pictures; only the one of this page has any."""
    return [await b.worker(code, r) for r in b.readers]


async def steps(i, b):
    log = i.log
    await begin(i, b)
    await b.js("fake.error = [0.03, -0.04]; 0")  # three minutes of arc: nearer than what INDIGO, and "Vai", call being there
    await trial(b)
    await says(b, "a 3′ dal centro")
    del log[:]
    await b.press("Centra", ".verdict")
    await says(b, "Lo porto al centro")  # from the moment that it is drawn
    offers = []
    while BUSY not in [t for _, t in order(log)]:
        offers += await b.js("[...document.querySelectorAll('.verdict button')].filter(b => b.checkVisibility()).map(b => b.innerText)")
        await asyncio.sleep(0.01)
    await b.until(BESIDE, 30)
    print("what INDIGO said, in order:", [t for _, t in order(log)], "; the page:", await b.js(BESIDE))
    said = [t for _, t in order(log)]
    assert said[:said.index(BUSY)].count("mount Ok") == 2 and said[said.index(BUSY) - 1] == "mount Ok", "the picture began before the goto had ended"
    assert not {"Prova", "Inizia", "Centra"} & set(offers), f"on the way it offers {set(offers)}"
    # a STOP while the keeper is asked about the goto: nothing may begin after it
    await b.js("fake.error = [0.11, -0.07]; 0")
    await trial(b)
    await says(b, "a 7,8′ dal centro")
    made = await b.js("fake.slow = true, fake.made")
    await b.press("Centra", ".verdict")
    await b.until("fake.late", 10)
    await b.press("STOP")
    await asyncio.sleep(0.5)
    del log[:]
    await b.js("fake.slow = false; fake.late(); 0")
    await asyncio.sleep(4)
    print("after the STOP:", [t for _, t in order(log)], await b.js("document.querySelector('#state').innerText"))
    assert not [t for _, t in order(log) if "Busy" in t] and await b.js("fake.made") == made, "it went on after the STOP"
    assert not i.get(M, "MOUNT_TRACKING", "ON")


BUSY = "imager Busy"


def order(log):
    """When the mount and the camera began something, and ended it, as INDIGO tells it. Whenever the mount starts, the camera's agent forgets its star: that is no work."""
    out, last = [], {I: "Ok", M: "Ok"}
    for when, way, words in log:
        if way == "<" and '"AGENT_START_PROCESS"' in words:
            (kind, body), = json.loads(words).items()
            if body["device"] in (I, M) and kind.startswith("set"):
                state = "Ok" if any(x["name"] == "CLEAR_SELECTION" and x["value"] for x in body["items"]) else body["state"]
                if last[body["device"]] != state:
                    last[body["device"]] = state
                    out.append((when, ("mount " if body["device"] == M else "imager ") + state))
    return out


async def arrow(i, rate):
    """Somebody else's finger, for a second: what nobody watches the brake ends at once."""
    was = i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")
    await i.change(M, "MOUNT_SLEW_RATE", {rate: True})
    await i.change("Brake", "BRAKE", {"SECONDS": 2, "STOPS": i.get("Brake", "STOPS", "COUNT")})
    await i.change(M, "MOUNT_MOTION_DEC", {"NORTH": True})
    await asyncio.sleep(1)
    await i.change(M, "MOUNT_MOTION_DEC", {"NORTH": False})
    await i.change("Brake", "BRAKE", {"SECONDS": 0})
    await asyncio.sleep(0.5)
    print(f"the arrow: {(i.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC') - was) * 60:.1f} minutes of arc")


async def stale(i, b):
    await begin(i, b)
    await trial(b)
    await b.until(f"{BESIDE} && {CENTRA}", 30)
    # the phone was away: INDIGO offers its last picture again. It is the one that this phone has seen come, or another
    for same in (True, False):
        await b.js(f"fake.same = {json.dumps(same)}; Object.defineProperty(document, 'hidden', {{ configurable: true, get: () => window.away }}); window.away = true; document.dispatchEvent(new Event('visibilitychange'))")
        await asyncio.sleep(1)
        made = await b.js("fake.made")
        await b.js("window.away = false; document.dispatchEvent(new Event('visibilitychange'))")
        await b.until(f"fake.made > {made} && {BESIDE} && ({CENTRA} || {STALE})", 30)
        print("the phone was away, and there is", "the same picture:" if same else "another one:", await b.js(WORDS + ".split('\\n').slice(0, 3)"))
        assert await b.js(CENTRA) == same, "what it would teach the mount is of who knows when"
    # the mount goes elsewhere, by somebody else's hand
    await trial(b)
    await b.until(f"{BESIDE} && {CENTRA}", 30)
    await arrow(i, "MAX")
    await b.until(STALE, 10)
    print("after an arrow:", await b.js(WORDS + ".split('\\n').slice(0, 3)"))
    assert not await b.js(CENTRA), "the picture is of where it was before"
    # it does not follow the stars, and waits: what it learns is where it looks now, not where the picture was taken
    await b.js("fake.error = [0.11, -0.07]; 0")
    await i.change(M, "MOUNT_TRACKING", {"OFF": True})
    await says(b, 'Il telescopio non segue le ste')  # a line more, above the buttons
    await trial(b)
    await b.until(f"{BESIDE} && {CENTRA}", 30)
    await asyncio.sleep(25)  # 6 minutes of arc
    assert await b.js(CENTRA), "it has not been moved"
    await centers(b, 15)  # the sky goes on by that much in the second that the order may take


async def nudged(i, b):
    """An arrow while the picture is being taken: it is of before, or of a line."""
    await begin(i, b, seconds=6)
    del i.log[:]
    made = await b.js("fake.made")
    await b.press("Prova", ".verdict")
    await asyncio.sleep(2)
    await arrow(i, "CENTERING")
    await b.until(f"fake.made > {made} && {BESIDE} && ({CENTRA} || {STALE})", 30)
    told, before = [], {}
    for when, way, words in i.log:
        for name in ("CCD_EXPOSURE", "MOUNT_MOTION_DEC", "CCD_PREVIEW_IMAGE"):
            if way == "<" and f'"{name}"' in words:
                (kind, body), = json.loads(words).items()
                if body["device"] in (I, M) and before.get(name) != body.get("state"):
                    before[name] = body.get("state")
                    told.append(f"{when - i.log[0][0]:.1f} {name} {body.get('state')}")
    print(told)
    print("an arrow while it was taken:", await b.js(WORDS + ".split('\\n').slice(0, 3)"))
    assert not await b.js(CENTRA), "the picture is of where it was before"
    await trial(b)
    await b.until(f"{BESIDE} && {CENTRA}", 30)


async def shapes(i, b):
    """Binned: the keeper lets nobody change that, so only the page hears of it, as from a camera that was so already."""
    await begin(i, b)
    for name, change, bin in (("as many points as the camera", "fake.wide = 1600", 1), ("held on its side", "fake.wide = 800, fake.held = true", 1), ("binned", "fake.held = false", 2)):
        await b.js(f"{change}, fake.hears('Number', 'CCD_BIN', 'Ok', {{ HORIZONTAL: {bin}, VERTICAL: {bin} }}), 0")
        await asyncio.sleep(0.5)
        await trial(b)
        await b.until(BESIDE, 30)
        said, kept = await b.js(BESIDE), await b.js("JSON.parse(localStorage.stargazer).lens")
        true = await b.js("fake.focal") / bin
        print(f"{name}: {said} The lens {kept['lens']:.0f} points, {true:.0f}; turned by {kept['turn']:.4f}")
        assert "7,8′" in said and abs(kept["lens"] / true - 1) < 2e-3 and abs(kept["turn"] - 0.6) < 2e-3


async def blind(i, b):
    await begin(i, b)
    for kind, why, seconds in (("dark", "vedo solo buio", 10), ("few", "vedo 5 stelle", 10), ("lamps", "se non è a fuoco", 90)):
        await b.js(f"fake.kind = {json.dumps(kind)}; 0")
        await trial(b)
        await says(b, why, seconds)
        assert not await b.js(CENTRA)
        print(kind + ":", await b.js(WORDS + ".split('\\n').find(l => l.includes('dove guarda') || l.includes('Non guarda'))"))
    await b.js("fake.kind = 'stars'; 0")
    await trial(b)
    await b.until(BESIDE, 30)
    print("stars again:", await b.js(BESIDE))


async def tiles(i, b):
    await begin(i, b)
    await readers(b, "tiles = 'break'; 0")
    await trial(b)
    await says(b, "non mi dà le stelle", 20)
    print("the tiles do not come:", await b.js(WORDS + ".split('\\n').slice(0, 3)"))
    # the stars of the first picture come after the second one is there
    await readers(b, "tiles = 'wait'; 0")
    await trial(b)
    await asyncio.sleep(2)
    made = await b.js("fake.made")
    await trial(b)
    await asyncio.sleep(2)
    assert await b.js("fake.made") > made
    await readers(b, "tiles = 'come'; free(); 0")
    seen = []
    while not await b.js(BESIDE):
        seen.append(await b.js(WORDS + ".includes('Cerco dove guarda')"))
        assert len(seen) < 300, await b.words()
        await asyncio.sleep(0.05)
    print("they come late:", await b.js(BESIDE))
    assert all(seen), "the answer about an older picture was taken for one about this"


async def rest(i, b):
    await begin(i, b)
    await b.js("fake.kind = 'lamps'; 0")
    await trial(b)
    await says(b, "Non guarda entro", 90)
    many = lambda: readers(b, "searches")

    async def moves():
        before = sum(await many())
        await asyncio.sleep(4)
        return sum(await many()) - before
    print("on the page it says how far it is", await moves(), "times in 4 s")
    await b.press("Chiudi")
    await asyncio.sleep(1)
    closed = await moves()
    print("the page closed:", closed)
    await b.press("Altro")
    await b.press("Foto", "#page")
    await asyncio.sleep(1)
    again = await moves()
    print("open again:", again)
    await b.js("Object.defineProperty(document, 'hidden', { configurable: true, get: () => window.away }); window.away = true; document.dispatchEvent(new Event('visibilitychange'))")
    await asyncio.sleep(1)
    away = await moves()
    print("the phone away:", away)
    assert closed == 0 and again > 0 and away == 0
    await b.js("window.away = false; document.dispatchEvent(new Event('visibilitychange'))")
    await b.until("[...document.querySelectorAll('.verdict button')].some(b => b.innerText === 'Inizia')", 20)  # the line is there again. What is said of the picture changes now, and must not move the button
    await b.press("Inizia", ".verdict")
    await b.until("/Foto finite: 2/.test(document.querySelector('.verdict').innerText)", 60)
    await says(b, "Fai una prova", 60)
    print("a series:", await b.js(WORDS + ".split('\\n').slice(0, 2)"), await moves())


async def poor(i, b):
    missing = []
    b.hears["Fetch.requestPaused"] = lambda m: (missing.append(m["params"]["request"]["url"]), asyncio.ensure_future(absent(b, m)))
    await b.call("Fetch.enable", patterns=[{"urlPattern": "*/app/stars/*"}])
    await begin(i, b)
    await trial(b)
    await says(b, "stargazer-stars", 20)
    print("without the faint stars:", await b.js(WORDS + ".split('\\n').slice(0, 3)"), len(missing), "asked for")
    assert not await b.js(CENTRA)
    await b.press("Chiudi")
    await b.worker("core.fov = 2 * D; wake(); 0")
    await asyncio.sleep(3)
    print("in the console:", sorted(set(b.errors)))
    assert all("404" in e and "/app/stars/" in e for e in b.errors)
    b.errors.clear()


async def absent(b, message):
    page, b.session = b.session, message.get("sessionId", b.session)
    try:
        await b.call("Fetch.fulfillRequest", requestId=message["params"]["requestId"], responseCode=404)
    finally:
        b.session = page


COMES = "(document.querySelector('.eye.old .caption')?.innerText || '')"
TOP = "[...document.querySelectorAll('.verdict button')].find(b => b.innerText === 'Inizia')?.getBoundingClientRect().top"
MOVES = "Boolean(document.querySelector('.caption:not([hidden]) i')?.getAnimations({ subtree: true }).some(a => a.playState === 'running'))"


async def comes(i, b):
    """What is seen from the end of the exposure until the picture is there. The camera's own wait is short here: the page is told of a longer one."""
    await begin(i, b)
    await trial(b)
    await b.until(BESIDE, 30)
    await b.js("fake.hears('Number', 'AGENT_IMAGER_STATS', 'Busy', { EXPOSURE: 0 }), fake.hears('Switch', 'AGENT_START_PROCESS', 'Busy', { EXPOSURE: true }), 0")
    await asyncio.sleep(0.5)
    print("the camera gives it away:", await b.js(COMES), "; something moves:", await b.js(MOVES))
    assert "dalla camera" in await b.js(COMES) and await b.js(MOVES)
    await b.js("fake.hears('Switch', 'AGENT_START_PROCESS', 'Ok', { EXPOSURE: false }), 0")
    await readers(b, "line = 'slow'; 0")
    await b.js(f"""(() => {{ fake.said = [];
      new MutationObserver(() => {{ const says = {COMES}; if (says && says !== fake.said.at(-1)?.[0]) fake.said.push([says, {BESIDE} || '']); }})
        .observe(document.querySelector('.caption'), {{ attributes: true, childList: true, subtree: true }}); return 0; }})()""")
    shown = await b.js("fake.seen")
    await b.press("Prova", ".verdict")
    await b.until(f"{COMES}.includes(' di ')", 30)
    await b.picture("app-solve-comes")
    places = []  # of a button: what comes and goes above it must not push it away from under a finger
    while await b.js("fake.seen") == shown:
        places.append(await b.js(TOP))
        await asyncio.sleep(0.1)
    places.append(await b.js(TOP))
    print("the place of \"Inizia\", in points:", set(places))
    assert len(set(places) - {None}) == 1  # None: INDIGO has not yet said that the trial is over
    said = await b.js("fake.said")
    assert not any(beside for words, beside in said if "Scarico" in words), "the distance of the picture before"
    said = [words for words, _ in said]
    print("on its way:", said)
    assert len([w for w in said if " di " in w]) >= 3 and not await b.js(COMES)
    await readers(b, "line = 'breaks'; 0")
    await b.press("Prova", ".verdict")
    await b.until(f"{COMES}.includes('non è arrivata')", 30)
    print("the line breaks:", await b.js(COMES), "; something moves:", await b.js(MOVES))
    assert not await b.js("Boolean(document.querySelector('.caption i'))")


OWN = os.environ.get("PICTURES")


async def own(i, b):
    """list.json: [{ n: name of the JPEG, ra, dec: degrees, scale: seconds of arc for each of its points, full: how many points wide }]. The mount is wrong by a degree each way, the lens by 2%."""
    folder, times = pathlib.Path(OWN), []
    await b.call("Page.navigate", url=URL + "manifest.json")  # the same site without the app: nothing else works meanwhile
    await asyncio.sleep(1)
    await b.js("""(() => { const reader = globalThis.reader = new Worker('/app/picture-worker.js', { type: 'module' }); let began, came;
      reader.onmessage = ({ data }) => { if (data.picture) came = performance.now(); if (data.why) globalThis.answer = data; if (data.where) globalThis.answer = { ...data.where, reads: came - began, looks: performance.now() - came }; };
      globalThis.ask = (jpeg, sky, when) => { const picture = new Blob([Uint8Array.from(atob(jpeg), c => c.charCodeAt())]); globalThis.answer = null; began = performance.now(); reader.postMessage({ path: '/blob/' + when, when, wide: 780, look: true, sky, jpeg: picture }); return 0; }; return 0; })()""")
    for _ in range(200):
        if b.readers:
            break
        await asyncio.sleep(0.05)
    await b.worker(READER, b.readers[-1])
    many = json.loads((folder / "list.json").read_text())
    for when, one in enumerate(many):
        far = math.cos(math.radians(one["dec"]))
        sky = {"at": {"ra": (one["ra"] + 1 / far) % 360 / 15, "dec": one["dec"] - 1}, "width": one["full"],
               "tries": [{"lens": 206265 / one["scale"] * 1.02, "far": math.radians(away), "thorough": thorough} for away, thorough in ((5, False), (1, True))]}
        await b.js(f"ask('{base64.b64encode((folder / (one['n'] + '.jpg')).read_bytes()).decode()}', {json.dumps(sky)}, {when + 1})")
        await b.until("answer", 60)
        got = await b.js("answer")
        assert got.get("look"), f"{one['n']}: {got}"
        beside = math.hypot(((got["ra"] * 15 - one["ra"] + 180) % 360 - 180) * far, got["dec"] - one["dec"]) * 60
        scale = 206265 / got["lens"]
        times.append((got["reads"], got["looks"], beside))
        print(f"{one['n']:26} read in {got['reads']:.0f} ms, found in {got['looks']:.0f} ms; {beside:.1f}′ from where it should be, {scale:.3f}″ for each point ({one['scale']})", flush=True)
        # a list may have the scale of a focal length that somebody typed, and the place of the object instead of the picture's
        assert abs(scale / one["scale"] - 1) < 0.05 and beside < one["full"] * one["scale"] / 60 / 3
    for what, all in zip(("read, ms", "found, ms", "from where it should be, minutes of arc"), zip(*times)):
        all = sorted(all)
        print(f"{what}: {all[len(all) // 2]:.1f} in the middle, {all[-1]:.1f} at most; {len(all)} pictures")


PARTS = {f.__name__: f for f in (center, lost, steps, stale, nudged, shapes, blind, tiles, rest, poor, comes, own)}


async def main():
    async with Indigo("solve", log=[]) as i:
        for name in sys.argv[1:] or PARTS:
            if name == "own" and not OWN:
                print("== own: skipped, PICTURES is not set")
                continue
            async with Phone() as b:
                await PARTS[name](i, b)
                assert not b.errors, b.errors
                print(f"== {name}: good")


if __name__ == "__main__":
    asyncio.run(main())
