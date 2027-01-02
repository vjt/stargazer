"""From raw pictures to a finished one: what Siril is told, step by step, and what it cannot do. The recipe is pipeline/night.py of github.com/vjt/astro.sindro.me, where its reasons are.
Six things differ. seqsubsky has -nodither: Siril otherwise adds a random dither there, and the same files gave another sum every time (noise up to 1.7% apart, measured). What the darks leave
of the sensor's own pattern goes too (pattern.py). The frames are made equally bright before they are added up (`together`). Nothing scales the colours by how
far the values of the sky lie apart (-rgb_equal: another factor every night): white is what the stars of each set say (white.py). The colours grow stronger without a border (`develop`). The sky is judged without its stars (`starless`)."""
import fnmatch
import math
import os
import re
import signal
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageCms

import fits
import pattern
import white
from decide import CAMERAS

SIRIL, STARS = os.environ.get("SIRIL", "/opt/siril"), os.environ.get("CATALOGS", "/catalogs") + "/siril_cat_healpix8_astro.dat"
CLIP, SKY = 0.75, 0.07  # how far under the sky black begins, in sigmas of its noise; how bright the sky comes out
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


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


def platesolve(camera, ra, dec, focal, radius):
    return f"platesolve {sexagesimal(ra, dec)} -focal={focal:.0f} -pixelsize={CAMERAS[camera]['pixel']} -downscale -force -catalog=localgaia -radius={radius}\n"


def solve(where, path, camera, ra, dec, focal, radius):
    """Where a picture looks, from the stars in it, when it is near a place: RA in hours, Dec, width of the field in degrees, focal length. Or None."""
    ok, text = siril(where, f'setcpu 1\nload "{path}"\n' + platesolve(camera, ra, dec, focal, radius))
    a = re.search(r"Image center: alpha: +(\d+) +(\d+) +([\d.]+), delta: *([+-])(\d+) +(\d+) +([\d.]+)", text)
    f = re.search(r"Focal length: +([\d.]+)", text)
    if not (ok and a and f):
        return None
    x = a.groups()
    return [int(x[0]) + int(x[1]) / 60 + float(x[2]) / 3600, (-1 if x[3] == "-" else 1) * (int(x[4]) + int(x[5]) / 60 + float(x[6]) / 3600), math.degrees(5.4 * CAMERAS[camera]["pixel"] / float(f[1])), float(f[1])]


def add(w, out, sets, file, log):
    """The sum: darks and flats taken away, then what these leave of the sensor's own pattern (pattern.py), the sky of each frame flattened, aligned on the stars, added up without what is
    in one frame only. file(pic) says where a picture lies. Returns the lights that went in, for each of the sets, and the numbers of the sets whose pattern was found, and of those whose
    stars said what is white: the others have the white of daylight, as the camera writes it into every raw file."""
    s, seqs, process = "", [], w + "/process"
    os.makedirs(process)

    def put(kind, files):
        os.makedirs(f"{w}/{kind}")
        for n, p in enumerate(files):
            os.symlink(file(p), f"{w}/{kind}/{n:04d}.CR2")
        return f"cd {w}/{kind}\nconvert {kind} -out={process}\ncd {process}\n"

    def run(w, script, limit=None, log=log):  # pattern.py gives a limit of time too; here nothing depends on how fast the machine is
        ok, text = siril(w, script, log=log)
        if not ok:
            raise Failed("add: " + complaint(text))
        return ok, text

    def colour(found=()):  # the frames without their pattern, where there is one: in colour, the sky flattened, all in one sequence
        s = f"cd {process}\n"
        for n in range(len(seqs)):
            s += f"calibrate pp_light{n}_" + (f" -dark={w}/pat{n}" if n in found else "") + f" -cfa -debayer -prefix=rgb_\nseqsubsky rgb_pp_light{n}_ 1 -nodither\n"
        return s + ("merge " + " ".join(seqs) + " all_\n" if len(seqs) > 1 else "")

    for n, part in enumerate(sets):
        lights, darks, flats = part["light"], part["dark"], part["flat"]
        offset = f'"-bias=={CAMERAS[lights[0].camera]["offset"]}"'
        if darks:
            s += put(f"dark{n}_", darks) + f"stack dark{n}_ rej 3 3 -nonorm -out={w}/mdark{n}\n"
        if flats:
            s += put(f"flat{n}_", flats) + f"calibrate flat{n}_ {offset}\nstack pp_flat{n}_ rej 3 3 -norm=mul -out={w}/mflat{n}\n"
        how = (f" -dark={w}/mdark{n} -cc=dark" if darks else f" {offset}" if flats else "") + (f" -flat={w}/mflat{n} -equalize_cfa" if flats else "") + " -cfa"
        s += put(f"light{n}_", lights)
        if len(lights) > 1:
            s += f"calibrate light{n}_{how}\n"
            seqs.append(f"bkg_rgb_pp_light{n}_")
        else:  # for Siril one file is no sequence; the sets are then all of one frame, together they are one
            s += f"calibrate_single light{n}_00001{how}\ncalibrate_single light{n}_00001{how} -debayer -prefix=rgb_\nload rgb_light{n}_00001\nsubsky 1\nsave {w}/alone/{n:04d}\n"
            seqs = ["one_"]
            os.makedirs(w + "/alone", exist_ok=True)
    seq, found = "all_" if len(seqs) > 1 else seqs[0], []
    if seq == "one_":
        s += f"cd {w}/alone\nconvert one_ -out={process}\ncd {process}\n"  # only now: every `stack` before it writes down the sequences it sees, short as they are
    else:
        s += colour()
    run(w, s + f"register {seq} -2pass\n")

    def solved(k):
        p = [p for part in sets for p in part["light"]][k]
        return siril(w, f"load {process}/{seq}{k + 1:05d}\n{platesolve(p.camera, *p.at[:2], p.at[3], 5)}save {w}/solved\n", log=log)[0]
    whites = white.find(w, seq, sets, solved, log)
    if seq != "one_":
        with open(f"{process}/{seq}.seq") as f:
            stars = f.read()
        found = pattern.find(w, seq, [len(p["light"]) for p in sets], run, log)
        if found:
            run(w, colour(found))
            with open(f"{process}/{seq}.seq", "w") as f:  # the stars lie where they lay, and the same frames stay: looked for once more, Siril takes another reference and leaves out others
                f.write(stars)
    strict = " -filter-wfwhm=2.5k -filter-round=2.5k" if sum(len(p["light"]) for p in sets) >= 8 else ""
    align = f"cd {process}\nseqapplyreg {seq}{strict} -framing=%s\n"
    ok, text = siril(w, align % "min", log=log)
    if not ok and "The intersection of all images is null or negative" in text:  # Siril's words (applyreg.c). Whatever else went wrong is a failure, not another picture of the same files
        ok, text = siril(w, align % "current", log=log)
    if not ok:
        raise Failed("add: " + complaint(text))
    by = [stars or light(file(part["light"][0]), "Daylight")[1].ravel() for stars, part in zip(whites, sets)]
    return together(w, f"{process}/r_{seq}", sets, by, out + ".fit", log), found, [n for n, stars in enumerate(whites) if stars]


def measured(path):
    """Of an aligned frame: the sky of each colour, the noise of the green, how much light over the sky each block of 16 x 16 has got in the green (not a
    number where the frame does not reach), and in which a star may be full: half as high as the highest point of all. Half is a guess on the safe side."""
    a = fits.read(path)[1]
    some = a[:, ::4, ::4][:, a[1, ::4, ::4] != 0]
    sky = np.median(some, 1)
    c = a[1]
    apart = (c[:, 8:] - c[:, :-8])[(c[:, 8:] != 0) & (c[:, :-8] != 0)]  # not how far the sky's own values lie apart: a large nebula is no noise
    c = c[:c.shape[0] // 16 * 16, :c.shape[1] // 16 * 16].reshape(c.shape[0] // 16, 16, -1, 16)
    top = c.max((1, 3)) - sky[1]
    return sky, float(np.median(np.abs(apart))), np.where(c.min((1, 3)) == 0, np.nan, c.mean((1, 3)) - sky[1]), top > top.max() / 2


def lights(blocks, full, guess):
    """How much light each frame has got, against the mean of them all: in the brightest hundredth of that, every block votes for the ratio that it has, with as many votes as it has light.
    So a nebula has more to say than the stars in front of it, and where there is none the stars say it. With a filter in front of the camera the two are not of one mind: then the nebula
    is what the picture is made for. The guess is for frames that have nothing in common."""
    mean = np.mean(blocks, 0)  # not a number where one of them does not reach
    there = np.isfinite(mean) & ~np.any(full, 0)
    if not there.any():
        return guess
    best = there & (mean >= np.quantile(mean[there], 0.99)) & (mean > 0)
    votes, out = mean[best], []
    for b in blocks:
        ratio = b[best] / votes
        order = np.argsort(ratio)
        out.append(float(ratio[order][np.searchsorted(np.cumsum(votes[order]), votes.sum() / 2)]))
    return out


def together(w, aligned, sets, by, out, log):
    """The sum of the aligned frames, made equally bright by the light that they have got, and with the weights that make a star stand out most from the noise. Siril can only make their
    noise equal, and a brighter sky has more noise and often less light: then what is bright is at another height in every frame, and what is to be left out for being in one frame only is
    taken out of the nebula, here from these frames and there from those: it was full of dots. Each exposure is added up for itself, because in the longer ones the stars are full; then the
    mean of these sums has the same weights at every point. Before that each has its own white (by: how much stronger its red, green and blue become), for one may have had a filter.
    What Siril has measured of a frame stands in the .seq file, and it does not measure again: so our numbers stand there instead (its imstats: number of points twice, mean, median, sigma,
    avgdev, mad, sqrtbwmv, location, scale, min, max, highest value, noise)."""
    with open(aligned + ".seq") as f:
        text = f.read()
    frames = [int(n) for n in re.findall(r"^I (\d+)", text, re.M)]  # the filters have taken some out, the others keep their numbers
    width = [float(x) for x in re.findall(r"^R\d (\S+)", text, re.M)]  # of the stars
    went = [(n, p) for n, part in enumerate(sets) for p in part["light"]]
    went = [went[n - 1] for n in frames]
    paths = [f"{aligned}{n:05d}.fit" for n in frames]
    with ThreadPoolExecutor(4) as pool:  # each holds a frame or two, 250 MB with 20 megapixels
        sky, noise, blocks, full = zip(*pool.map(measured, paths))
    light = lights(blocks, full, [p.exposure * p.iso for _, p in went])
    with open(aligned + ".seq", "a") as f:
        for k in range(len(frames)):
            for c in range(3):
                m, s = sky[k][c], light[k]  # the same for the three colours: these stay as the camera saw them, until the sets come together
                f.write(f"M{c}-{k} 1 1 {m} {m} {s} {s} {s} {s} {m} {s} 0 1 1 {noise[k] * width[k]}\n")
    with open(log, "a") as f:
        f.write("light: " + " ".join(f"{x:.3f}" for x in light) + "\nnoise: " + " ".join(f"{n / x:.2e}" for n, x in zip(noise, light)) + "\nwidth: " + " ".join(f"{x:.2f}" for x in width) + "\n")
    seq, s, sums = os.path.basename(aligned), f"cd {os.path.dirname(aligned)}\n", []
    for n in range(len(sets)):
        here = [k for k, (m, _) in enumerate(went) if m == n]
        weight = sum((light[k] / noise[k] / width[k]) ** 2 for k in here)
        if len(here) > 1:
            s += (f"unselect {seq} 1 {len(frames)}\nselect {seq} {here[0] + 1} {here[-1] + 1}\nsetref {seq} {here[0] + 1}\n"
                  f"stack {seq} rej 3 3 -norm=addscale -output_norm -weight=noise -filter-incl -32b -out={w}/set{n}\n")
            sums.append((f"{w}/set{n}.fit", weight, by[n]))
        elif here:
            sums.append((paths[here[0]], weight, by[n]))
    ok, text = siril(w, s, log=log)
    if not ok:
        raise Failed("add: " + complaint(text))
    went = [[p for m, p in went if m == n] for n in range(len(sets))]
    sky, _, blocks, full = zip(*(measured(path) for path, *_ in sums))
    total, weights = 0, 0
    for (path, weight, strong), dark, x in zip(sums, sky, lights(blocks, full, [1] * len(sums))):
        head, a = fits.read(path)
        there = weight * (a != 0).any(0)  # 0 is what no frame reaches
        total, weights = total + (a - dark[:, None, None]) * np.array(strong, "f4")[:, None, None] / x * there, weights + there
    total = np.where(weights, total / np.maximum(weights, 1e-30), 0)
    fits.write(out, np.where(weights, (total - total.min()) / (total.max() - total.min()), 0), head)
    return went


CELLS = 40  # in a row: as many squares as Siril looks at


def starless(a):
    """What Siril judges the sky by. It looks at squares of 25 points, and leaves out those that are brighter than a limit, one for the whole picture. A star is larger than such a square, and where the sky is
    darker than elsewhere, in a corner without a flat, a star is still below the limit: it passed for sky, and was taken away with a dark spot around it, 400 points wide (M 2 and M 53 of 2019). So whatever
    stands out of the sky of its cell by three sigmas is made as dark as that sky. A nebula or a galaxy fills its cells, and stays what it was."""
    a, n = a.copy(), a.shape[2] // CELLS + 1
    for c in a:
        for y in range(0, c.shape[0], n):
            for x in range(0, c.shape[1], n):
                cell = c[y:y + n, x:x + n]
                sky = np.median(cell)
                cell[cell > sky + 3 * 1.4826 * np.median(np.abs(cell - sky))] = sky
    return a


def linear(w, total, cut, log):
    """From the sum to w/linear.fit: the edges cut, a straight and grey sky, the noise still there."""
    width, height = fits.size(total)
    ok, text = siril(w, f"load {total}\ncrop {int(width * cut)} {int(height * cut)} {int(width * (1 - 2 * cut))} {int(height * (1 - 2 * cut))}\nsave {w}/cut\n", log=log)
    if ok:
        head, a = fits.read(w + "/cut.fit")
        bare = starless(a)
        fits.write(w + "/bare.fit", bare, head)
        ok, text = siril(w, f"load {w}/bare\nsubsky -rbf -samples={CELLS} -tolerance=2.0 -smooth=0.15\nsave {w}/flat\n", log=log)
    if not ok:
        raise Failed("sky: " + complaint(text))
    a += fits.read(w + "/flat.fit")[1] - bare
    # all three start from the same dark: the stretch is one for them all, and the sky would not be grey
    fits.write(w + "/linear.fit", np.clip(a - np.median(a, (1, 2), keepdims=True) + 0.01, 0, 1), head)


def light(raw, white="AsShot"):
    """What the camera wrote into the file: the black of red, green and blue, as Siril reads them, and by how much it makes each stronger for a picture (the white balance)."""
    said = subprocess.run(["exiftool", "-n", "-s3", "-PerChannelBlackLevel", "-WB_RGGBLevels" + white, raw], capture_output=True, text=True).stdout.split()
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
