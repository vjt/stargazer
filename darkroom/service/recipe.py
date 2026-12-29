"""From raw pictures to a finished one: what Siril is told, step by step. The recipe is pipeline/night.py of github.com/vjt/astro.sindro.me, where its reasons are.
One thing differs: seqsubsky -nodither. Siril otherwise adds a random dither there, and the same files gave another sum every time (noise up to 1.7% apart, measured);
without it two runs are equal in every pixel, and the noise is between the two of before."""
import fnmatch
import math
import os
import re
import signal
import subprocess
import time

import numpy as np

import fits
from decide import CAMERAS

SIRIL, STARS = os.environ.get("SIRIL", "/opt/siril"), os.environ.get("CATALOGS", "/catalogs") + "/siril_cat_healpix8_astro.dat"
CLIP, SKY = 0.75, 0.07  # how far under the sky black begins, in sigmas of its noise; how bright the sky comes out
MINE = (1, 0.611, 0.783)  # red, green, blue of the 6D under stars, the middle of the 17 sums whose stars agreed best


class Failed(Exception):
    """The step that failed, a colon, and what the program said: the page has words for the step."""


class Killed(Exception):
    """Siril was killed from outside, by the kernel when there is no memory left: that says nothing about the pictures."""


def held():
    """Who else needs the whole machine? HOLD is a name with * in it: while such files exist, nothing new begins. Returns their names.
    A folder that may not be read is an error (glob would say that nothing is there)."""
    folder, name = os.path.split(os.environ.get("HOLD", ""))
    return sorted(fnmatch.filter(os.listdir(folder), name)) if name else []


def wait():
    while held():
        time.sleep(2)


def siril(where, script, log=None):
    """Runs a script in a folder; (went well, what it said). It has its settings and its home to itself: it writes into both, and many run at once."""
    wait()
    os.makedirs(where, exist_ok=True)
    with open(where + "/siril.ini", "w") as f:
        f.write(f"[core]\ncatalogue_gaia_astro={STARS}\nswap_dir={where}\ncheck_updates=false\n")
    with open(where + "/s.ssf", "w") as f:
        f.write("requires 1.4.0\n" + script)
    r = subprocess.run(["nice", SIRIL + "/AppRun", "siril-cli", "-o", "-i", where + "/siril.ini", "-d", where, "-s", where + "/s.ssf"], capture_output=True, text=True, errors="replace",
                       env=os.environ | {"HOME": where, "APPDIR": SIRIL})
    text = "\n".join(line for line in r.stdout.splitlines() if not line.startswith("progress"))
    if r.returncode:
        text += f"\n{r.stderr.strip()[-300:]}\nexit code {r.returncode}"
    if log:
        with open(log, "a") as f:
            f.write(text + "\n")
    if r.returncode == -signal.SIGKILL:
        raise Killed("killed")
    return r.returncode == 0, text


def complaint(text):
    return " / ".join(line.removeprefix("log: ") for line in text.splitlines() if re.search("error|fail|not enough|cannot|no space", line, re.I) and not re.search(r"\b0 failed", line))[-300:] or text[-300:]


def sexagesimal(ra, dec):
    d = abs(dec)
    return f"{int(ra):02d}:{int(ra % 1 * 60):02d}:{int(ra * 3600 % 60):02d},{'-' if dec < 0 else '+'}{int(d):02d}:{int(d % 1 * 60):02d}:00"


def solve(where, path, camera, ra, dec, focal, radius):
    """Where a picture looks, from the stars in it, when it is near a place: RA in hours, Dec, width of the field in degrees, focal length. Or None."""
    pixel = CAMERAS[camera]["pixel"]
    ok, text = siril(where, f'setcpu 1\nload "{path}"\nplatesolve {sexagesimal(ra, dec)} -focal={focal:.0f} -pixelsize={pixel} -downscale -force -catalog=localgaia -radius={radius}\n')
    a = re.search(r"Image center: alpha: +(\d+) +(\d+) +([\d.]+), delta: *([+-])(\d+) +(\d+) +([\d.]+)", text)
    f = re.search(r"Focal length: +([\d.]+)", text)
    if not (ok and a and f):
        return None
    x = a.groups()
    return [int(x[0]) + int(x[1]) / 60 + float(x[2]) / 3600, (-1 if x[3] == "-" else 1) * (int(x[4]) + int(x[5]) / 60 + float(x[6]) / 3600), math.degrees(5.4 * pixel / float(f[1])), float(f[1])]


def add(w, out, sets, file, log):
    """The sum: darks and flats taken away, the sky of each frame flattened, aligned on the stars, added up without what is in one frame only.
    file(pic) says where a picture lies. Returns how many frames went in."""
    s, seqs, process = "", [], w + "/process"
    os.makedirs(process)

    def put(kind, files):
        os.makedirs(f"{w}/{kind}")
        for n, p in enumerate(files):
            os.symlink(file(p), f"{w}/{kind}/{n:04d}.CR2")
        return f"cd {w}/{kind}\nconvert {kind} -out={process}\ncd {process}\n"

    for n, part in enumerate(sets):
        lights, darks, flats = part["light"], part["dark"], part["flat"]
        offset = f'"-bias=={CAMERAS[lights[0].camera]["offset"]}"'
        if darks:
            s += put(f"dark{n}_", darks) + f"stack dark{n}_ rej 3 3 -nonorm -out={w}/mdark{n}\n"
        if flats:
            s += put(f"flat{n}_", flats) + f"calibrate flat{n}_ {offset}\nstack pp_flat{n}_ rej 3 3 -norm=mul -out={w}/mflat{n}\n"
        how = (f" -dark={w}/mdark{n} -cc=dark" if darks else f" {offset}" if flats else "") + (f" -flat={w}/mflat{n} -equalize_cfa" if flats else "") + " -cfa -debayer\n"
        s += put(f"light{n}_", lights)
        if len(lights) > 1:
            s += f"calibrate light{n}_{how}seqsubsky pp_light{n}_ 1 -nodither\n"
            seqs.append(f"bkg_pp_light{n}_")
        else:  # for Siril one file is no sequence; the sets are then all of one frame, together they are one
            s += f"calibrate_single light{n}_00001{how}load pp_light{n}_00001\nsubsky 1\nsave {w}/alone/{n:04d}\n"
            seqs = ["one_"]
            os.makedirs(w + "/alone", exist_ok=True)
    seq = seqs[0]
    if seq == "one_":
        s += f"cd {w}/alone\nconvert one_ -out={process}\ncd {process}\n"  # only now: every `stack` before it writes down the sequences it sees, short as they are
    if len(seqs) > 1:
        s += "merge " + " ".join(seqs) + " all\n"
        seq = "all"
    strict = " -filter-wfwhm=2.5k -filter-round=2.5k" if sum(len(p["light"]) for p in sets) >= 8 else ""
    register = (f"register {seq} -2pass\nseqapplyreg {seq}{strict} -framing=%s\n"
                f"stack r_{seq} rej 3 3 -norm=addscale -output_norm -rgb_equal -weight={'noise' if len(seqs) > 1 else 'wfwhm'} -32b -out={out}\n")
    ok, text = siril(w, s + register % "min", log=log)
    if not ok and "The intersection of all images is null or negative" in text:  # Siril's words (applyreg.c). Whatever else went wrong is a failure, not another picture of the same files
        ok, text = siril(w, f"cd {process}\n" + register % "current", log=log)
    if not ok:
        raise Failed("add: " + complaint(text))
    used = re.findall(r"complete\. (\d+) images", text)
    return int(used[-1]) if used else 0


def balance(path, by):
    """Each colour from its own dark sky, by its factor."""
    head, a = fits.read(path)
    for c in range(3):
        a[c] = np.clip((a[c] - np.median(a[c])) * by[c] + 0.01, 0, 1)
    fits.write(path, a, head)


def linear(w, total, at, camera, cut, log):
    """From the sum to w/linear.fit: straight sky, right colours, the noise still there. Returns what is to be said about it."""
    width, height = fits.size(total)
    out, by, notes = w + "/linear", (1, 1, 1), []
    crop = f"crop {int(width * cut)} {int(height * cut)} {int(width * (1 - 2 * cut))} {int(height * (1 - 2 * cut))}\n"
    sky = "subsky -rbf -samples=40 -tolerance=2.0 -smooth=0.15\n"
    begin = (f"load {total}\nplatesolve {sexagesimal(*at[:2])} -focal={at[3]:.0f} -pixelsize={CAMERAS[camera]['pixel']} -downscale -force -catalog=localgaia -radius=5\n" + crop + sky)
    ok, text = siril(w, begin + f"pcc -catalog=localgaia\nsave {out}\n")
    if not ok or "imprecise solution" in text:  # Siril says itself when the stars do not agree about the colours
        by, notes = MINE, ["camera colours"]
        ok, text = siril(w, begin + f"save {out}\n", log=log)
        if not ok:
            ok, text = siril(w, f"load {total}\n{crop}{sky}save {out}\n", log=log)
    else:
        with open(log, "a") as f:
            f.write(text)
    if not ok:
        raise Failed("sky: " + complaint(text))
    balance(out + ".fit", by)  # both ways the three colours must start from the same dark: pcc leaves them apart, and the stretch, one for all three, then makes the sky grey
    return notes


def before(w, raw, like, out, log):
    """One raw frame as it came from the camera, laid over the finished picture: Siril finds the same stars in both, cuts it and turns it. Its numbers are brought to those of the
    finished one by one straight line, the same for all points and colours: then the same stretch fits, and the light of the sky, the dark corners, the hot pixels and the green of the
    sensor stay as they were."""
    os.makedirs(w + "/raw")
    os.makedirs(w + "/pair")
    os.symlink(raw, w + "/raw/raw.CR2")
    os.symlink(like, w + "/pair/pair_00001.fit")
    ok, text = siril(w, f"cd {w}/raw\nconvert pair_ -debayer -start=2 -out={w}/pair\ncd {w}/pair\nsetref pair_ 1\nregister pair_\n", log=log)
    if not ok or not os.path.exists(w + "/pair/r_pair_00002.fit"):
        raise Failed(complaint(text))
    a, b = fits.read(w + "/pair/r_pair_00002.fit")[1], fits.read(like)[1]
    some = a[:, ::4, ::4].astype("f8"), b[:, ::4, ::4].astype("f8")
    inside = some[0] > 0  # what the frame does not reach is 0; the camera adds 2048 to every point
    slope, sky = np.polyfit(some[1][inside], some[0][inside], 1)
    fits.write16(out, np.where(a > 0, np.clip((a - sky) / slope, 0, 1), 0))


def stretch(path):
    """Black and middle: Siril's linked autostretch, measured before the denoise. How bright the picture comes must not depend on how clean it is."""
    _, a = fits.read(path)
    m = [float(np.median(c)) for c in a]
    low = max(sum(x - CLIP * 1.4826 * float(np.median(np.abs(c - x))) for c, x in zip(a, m)) / len(m), 0)
    x = sum(m) / len(m) - low
    return low, (SKY - 1) * x / ((2 * SKY - 1) * x - SKY)  # the middle that brings the sky to SKY


def develop(w, clean, low, mid, out, log):
    ok, text = siril(w, f"load {clean}\nmtf {low:.6f} {mid:.6f} 1.0\nsatu 1.0 1\nsavejpg {out} 95\n", log=log)
    if not ok:
        raise Failed("develop: " + complaint(text))
