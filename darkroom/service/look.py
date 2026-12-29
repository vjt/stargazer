"""What a raw file says of itself: its header, whether it is whole, and what the preview inside it looks like. Opens it read only."""
import base64
import io
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

FIELDS = {"Model": "camera", "ExposureTime": "exposure", "ISO": "iso", "FocalLength": "lens", "CameraTemperature": "warm"}


def around(e, how):
    return how([np.roll(e, (y, x), (0, 1)) for y in (-1, 0, 1) for x in (-1, 0, 1)])


def kind(image, exposure):
    """Kind and number of bright points. A light has stars, small and round points well above their surroundings; a dark has only lone hot pixels, whose
    neighbours are dark even when the picture is made four times smaller (`wide`: light around the forty brightest points over their own); a flat is
    bright and smooth. The numbers were set on 1900 pictures of one archive, with two cameras."""
    image.draft("L", (image.width // 4, image.height // 4))
    a = np.asarray(image.convert("L"), dtype=np.float32)
    a = a[a.shape[0] // 6:-a.shape[0] // 6, a.shape[1] // 6:-a.shape[1] // 6]
    h, w = (s // 8 * 8 for s in a.shape)
    a = a[:h, :w]
    level, blocks = float(np.median(a)), a.reshape(h // 8, 8, w // 8, 8)
    e = np.pad(a - level, 1)
    near = around(e, sum) - e
    peak = (e >= around(e, np.maximum.reduce)) & (e > 25)
    top = np.argsort(np.where(peak, e, 0), axis=None)[-40:]
    top = top[peak.flat[top]]
    wide = float(np.median(near.flat[top] / e.flat[top])) if len(top) else 0
    points, stars = int(peak.sum()), int((blocks.max(axis=(1, 3)) - blocks.mean(axis=(1, 3)) > 60).sum())
    if exposure < 0.002 and level < 40:
        return "bias", points
    if level > 60 and stars < 5 and exposure < 5:
        return "flat", points
    lit = wide > 0.5 or level >= 4
    if points >= 5 and lit:
        return "light" if points >= 8 else "unsure", points
    return "dark" if level < 4 else "unsure", points


def whole(path):
    """None, or what LibRaw complains about when it reads the picture to its end: half a frame of rubbish spoils a sum. In a process of its own, that a broken file may kill."""
    r = subprocess.run([sys.executable, "-B", __file__, path], capture_output=True, text=True)
    if r.returncode < 0:
        return f"LibRaw died of signal {-r.returncode}"
    r.check_returncode()  # it could not even try: that is not the fault of the picture
    return r.stdout.strip() or None


def look(path):
    r = subprocess.run(["exiftool", "-j", "-n", "-b", "-PreviewImage", "-DateTimeOriginal", *("-" + f for f in FIELDS), path], capture_output=True, text=True)
    head = json.loads(r.stdout)[0] if r.stdout else {}
    out = {name: head.get(field) for field, name in FIELDS.items()} | {"points": 0, "taken": None, "damaged": whole(path)}
    when = str(head.get("DateTimeOriginal", ""))
    if when[:4].isdigit() and when[:4] != "0000":
        out["taken"] = when[:10].replace(":", "-") + "T" + when[11:19]
    if out["damaged"] or "PreviewImage" not in head or out["exposure"] is None:
        return out | {"damaged": out["damaged"] or "no preview or no exposure in it"}, None
    what, out["points"] = kind(Image.open(io.BytesIO(base64.b64decode(head["PreviewImage"].removeprefix("base64:")))), out["exposure"])
    return out, what


def libraw(path):
    import ctypes as c
    lib, bad = c.CDLL("libraw.so.23"), []
    call = c.CFUNCTYPE(None, c.c_void_p, c.c_char_p, c.c_longlong)
    hear = call(lambda data, file, at: bad.append(at))
    lib.libraw_init.restype = c.c_void_p
    h = c.c_void_p(lib.libraw_init(0))
    lib.libraw_set_dataerror_handler.argtypes = [c.c_void_p, call, c.c_void_p]
    lib.libraw_set_dataerror_handler(h, hear, None)
    opened = lib.libraw_open_file(h, os.fsencode(path))
    read = lib.libraw_unpack(h) if opened == 0 else None
    return f"LibRaw: open {opened}, read {read}, damaged at {bad[:1]}" if opened or read or bad else ""


if __name__ == "__main__":
    print(libraw(sys.argv[1]))
