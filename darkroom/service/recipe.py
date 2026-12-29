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
from PIL import Image, ImageCms

import fits
from decide import CAMERAS

SIRIL, STARS = os.environ.get("SIRIL", "/opt/siril"), os.environ.get("CATALOGS", "/catalogs") + "/siril_cat_healpix8_astro.dat"
CLIP, SKY = 0.75, 0.07  # how far under the sky black begins, in sigmas of its noise; how bright the sky comes out
PEDESTAL = 2048 / 65535  # added to the frame that Siril makes the others like, so that the noise of a dark sky does not end at 0: what the camera itself does, and what the darks take away
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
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
        s += "merge " + " ".join(seqs) + " all_\n"
        seq = "all_"
    strict = " -filter-wfwhm=2.5k -filter-round=2.5k" if sum(len(p["light"]) for p in sets) >= 8 else ""
    register = f"cd {process}\nregister {seq} -2pass\nseqapplyreg {seq}{strict} -framing=%s\n"
    ok, text = siril(w, s + register % "min", log=log)
    if not ok and "The intersection of all images is null or negative" in text:  # Siril's words (applyreg.c). Whatever else went wrong is a failure, not another picture of the same files
        ok, text = siril(w, register % "current", log=log)
    if not ok:
        raise Failed("add: " + complaint(text))
    return together(w, f"{process}/r_{seq}", sets, out + ".fit", log)


def blocks(path):
    """The green of an aligned frame in blocks of 16 x 16: how bright over the sky (not a number where the frame does not reach), and the brightest point in each."""
    c = fits.read(path)[1][1]
    c = c[:c.shape[0] // 16 * 16, :c.shape[1] // 16 * 16].reshape(c.shape[0] // 16, 16, -1, 16)
    mean = np.where(c.min((1, 3)) == 0, np.nan, c.mean((1, 3)))
    return mean - np.nanmedian(mean), c.max((1, 3))


def together(w, aligned, sets, out, log):
    """The sum of the aligned frames. They are first made equally bright, by the light that they have got: the middle of the ratios in the brightest thousandth of the picture. Siril can
    only make their noise equal, and a brighter sky has more noise and often less light: then what is bright is at another height in every frame, and what is to be left out for being in
    one frame only is taken out of the nebula, here from these frames and there from those: it was full of dots. Each exposure is added up for itself, because in the longer ones the
    stars are full; then the mean of these sums has the same weights at every point."""
    with open(aligned + ".seq") as f:
        frames = [int(n) for n in re.findall(r"^I (\d+)", f.read(), re.M)]  # the filters have taken some out, the others keep their numbers
    exposures = [(n, p) for n, part in enumerate(sets) for p in part["light"]]
    paths, first, light = [f"{aligned}{n:05d}.fit" for n in frames], None, []
    for n, path in zip(frames, paths):
        mean, top = blocks(path)
        first = first or (mean, top, exposures[n - 1][1])
        both = mean + first[0]
        both[(top > top.max() / 2) | (first[1] > first[1].max() / 2)] = np.nan  # a star that is full says nothing; half is a guess on the safe side
        there = np.isfinite(both)
        best = there & (both > np.quantile(both[there], .999)) if there.any() else there
        p, q = exposures[n - 1][1], first[2]
        light.append(float(np.median(mean[best] / first[0][best])) if best.any() else p.exposure * p.iso / (q.exposure * q.iso))
    with open(log, "a") as f:
        f.write("light: " + " ".join(f"{x:.3f}" for x in light) + "\n")
    for path, x in zip(paths, light):
        head, a = fits.read(path)
        fits.write(path, np.where(a, a * (min(light) / x) + PEDESTAL, 0).astype("f4"), head)
    seq, s, sums = os.path.basename(aligned), f"cd {os.path.dirname(aligned)}\n", []
    for n in range(len(sets)):
        here = [k for k, frame in enumerate(frames) if exposures[frame - 1][0] == n]
        if len(here) > 1:
            s += (f"unselect {seq} 1 {len(frames)}\nselect {seq} {here[0] + 1} {here[-1] + 1}\nsetref {seq} {here[0] + 1}\n"
                  f"stack {seq} rej 3 3 -norm=add -weight=wfwhm -filter-incl -32b -out={w}/set{n}\n")
        if here:
            sums.append((f"{w}/set{n}.fit" if len(here) > 1 else paths[here[0]], here))
    ok, text = siril(w, s, log=log)
    if not ok:
        raise Failed("add: " + complaint(text))
    with open(aligned + ".seq") as f:
        spread = {(int(c), int(k)): float(x.split()[9]) for c, k, x in re.findall(r"^M(\d)-(\d+) (.*)$", f.read(), re.M)}
    total, weights, best = 0, 0, 0
    for path, here in sums:
        head, a = fits.read(path)
        noise = float(np.median(np.abs(a[1, :, 8:] - a[1, :, :-8])))  # not how far it is from the median: a large nebula is no noise
        says = (a != 0).any(0) / noise ** 2  # 0 is what no frame reaches
        total, weights = total + (a - np.array([np.median(c[::4, ::4]) for c in a], "f4")[:, None, None]) * says, weights + says
        if 1 / noise > best:
            best, by = 1 / noise, [sum(spread[1, k] for k in here) / sum(spread[c, k] for k in here) for c in range(3)]
    total = total / np.maximum(weights, 1e-30) * np.array(by, "f4")[:, None, None] + PEDESTAL  # the colours as Siril's -rgb_equal makes them: MINE is measured on such sums
    fits.write(out, np.where(weights, np.maximum(total / max(total.max(), 1), 0), 0), head)
    return len(frames)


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


def light(raw):
    """What the camera wrote into the file: the black of red, green and blue, as Siril reads them, and by how much it makes each stronger for its own picture (the white balance)."""
    said = subprocess.run(["exiftool", "-n", "-s3", "-PerChannelBlackLevel", "-WB_RGGBLevelsAsShot", raw], capture_output=True, text=True).stdout.split()
    if len(said) != 8:
        raise Failed("no white balance in it")
    r, g, h, b, *by = map(float, said)
    return [np.array(v, "f4")[:, None, None] for v in ([r / 65535, (g + h) / 2 / 65535, b / 65535], [by[0] / by[1], 1, by[3] / by[2]])]


def before(w, raw, like, out, log):
    """One raw frame as the camera would show it, laid over the finished picture: Siril finds the same stars in both, cuts it and turns it. The camera's own white balance, and nothing
    else. Its numbers are brought to those of the finished one by one straight line, the same for all points and colours: then the same stretch fits, and the light of the sky, the dark
    corners and the hot pixels stay as they were."""
    os.makedirs(w + "/raw")
    os.makedirs(w + "/pair")
    os.symlink(raw, w + "/raw/raw.CR2")
    os.symlink(like, w + "/pair/pair_00001.fit")
    black, by = light(raw)
    ok, text = siril(w, f"cd {w}/raw\nconvert pair_ -debayer -start=2 -out={w}/pair\ncd {w}/pair\nsetref pair_ 1\nregister pair_\n", log=log)
    if not ok or not os.path.exists(w + "/pair/r_pair_00002.fit"):
        raise Failed(complaint(text))
    a, b = fits.read(w + "/pair/r_pair_00002.fit")[1], fits.read(like)[1]
    there = a > 0  # what the frame does not reach is 0; the camera adds its black to every point
    a = (a - black) * by
    some = np.s_[:, ::4, ::4]
    slope, sky = np.polyfit(b[some][there[some]].astype("f8"), a[some][there[some]].astype("f8"), 1)
    fits.write16(out, np.where(there, np.clip((a - sky) / slope, 0, 1), 0))


def stretch(path):
    """Black and middle: Siril's linked autostretch, measured before the denoise. How bright the picture comes must not depend on how clean it is."""
    _, a = fits.read(path)
    m = [float(np.median(c)) for c in a]
    low = max(sum(x - CLIP * 1.4826 * float(np.median(np.abs(c - x))) for c, x in zip(a, m)) / len(m), 0)
    x = sum(m) / len(m) - low
    return low, (SKY - 1) * x / ((2 * SKY - 1) * x - SKY)  # the middle that brings the sky to SKY


def develop(source, low, mid, out):
    """The finished picture: the stretch (Siril's mtf), and stronger colours: hue and lightness stay, the saturation of HSL grows up to twice, and ends at 1. Siril's satu doubles it above
    a lightness, the sky plus sigma, and leaves it below: where a nebula crosses that line, noise and all, its border is frayed. Here it grows from the sky up, half of it at the same line.
    The page does the same while a slider moves (page/stretch.js)."""
    a = np.clip((fits.read(source)[1][:, ::-1] - low) / (1 - low), 0, 1)
    a = (mid - 1) * a / ((2 * mid - 1) * a - mid)
    lit = a[1][a[1] > 0]
    sky, sigma = np.median(lit), lit.std(dtype="f8")
    most, least = a.max(0), a.min(0)
    light = (most + least) / 2
    over = np.maximum(light - sky, 0) ** 2
    more = np.minimum(1 + over / (over + sigma ** 2), np.minimum(light, 1 - light) * 2 / np.maximum(most - least, 1e-9))
    a = light + (a - light) * more
    image = Image.fromarray(np.moveaxis(a * 255 + 0.5, 0, -1).astype("u1"))
    image.save(out, quality=95, icc_profile=SRGB)
    return image
