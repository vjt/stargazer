"""usage: denoise.py once   all that waits in the work folder, then the end: for a machine whose GPU is shared, where another script knows when it is free
       denoise.py loop   the same, for ever

A picture waits as <work>/<name>/linear.fit; it comes back as clean.fit next to it, or as `failed` with the reason.
The network is the denoise model 3.0.2 of GraXpert (github.com/Steffenhir/GraXpert), at whole strength: the same tiles, sums and blend as its denoising.py at 3.1.0rc2,
only the engine is torch, which knows more GPUs. The model is not ours: CC BY-NC-SA 4.0, by the GraXpert team. It is downloaded at the first start, or put there by hand."""
import fcntl
import hashlib
import os
import sys
import time
import urllib.request
import warnings

import numpy as np

import fits

WORK, MODEL = os.environ.get("WORK", "/work"), os.environ.get("MODEL", "/model/model.onnx")
# GraXpert's own programs fetch it with a key of theirs; this is a copy that says where it comes from, with its licence. The sum is what counts.
URL = os.environ.get("MODEL_URL", "https://huggingface.co/jromanghf/graxpert-models/resolve/c018ff6011ebf8c338cbf1a7c2154c2bf7ee2689/graxpert-denoise-3.0.2.onnx")
SHA256 = "e61c880e7fb955917e91141660e66801c9de5c4f3d9946dc449e5a7dd7346563"
T, S, O, LIMIT = 256, 128, 64, 10.0  # tile, step, border thrown away, brightest thing the network has learnt
BATCH = int(os.environ.get("BATCH", 8))  # tiles at a time. Measured on a GPU of 32 GB: 8 take 2.9 GB and 14.4 s, 32 take 10.6 GB and 19.5 s, 1 takes 0.8 GB and 31 s
# What the network answers to a tile that everybody can make again, by onnxruntime, at four points.
KNOWN = [[4.8941e-06, 1.694862e-03, 2.844336e-03], [-1.241408e-03, 6.363474e-03, 5.265705e-03], [-1.482564e-03, -4.865290e-04, -3.771169e-03], [4.739268e-03, 4.896794e-03, -4.949048e-04]]


def waiting():
    """The oldest first. A folder that may not be read is an error, not a folder where nothing waits."""
    found = []
    for d in os.scandir(WORK):
        if d.is_dir() and "linear.fit" in (names := os.listdir(d)) and not {"clean.fit", "failed"} & set(names):
            found.append(d.path + "/linear.fit")
    return sorted(found, key=os.path.getmtime)


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def model():
    if not os.path.exists(MODEL):
        print("downloading the model (478 MB)", URL, flush=True)
        urllib.request.urlretrieve(URL, MODEL + ".new")
        if sha256(MODEL + ".new") != SHA256:
            os.remove(MODEL + ".new")
            sys.exit("what came is not the model")
        os.rename(MODEL + ".new", MODEL)
    if sha256(MODEL) != SHA256:
        sys.exit(f"{MODEL} is not the model that the recipe was made with: SHA-256 {SHA256}")
    import onnx
    import onnx2torch
    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("denoise on", torch.cuda.get_device_name() if device == "cuda" else f"the processor, {torch.get_num_threads()} threads", flush=True)
    warnings.filterwarnings("ignore", module="onnx2torch")
    net = onnx2torch.convert(onnx.load(MODEL)).eval().to(device)

    def run(x):
        with torch.inference_mode():
            return net(torch.from_numpy(x).to(device)).float().cpu().numpy()
    off = float(np.abs(run(np.random.RandomState(1).standard_normal((1, T, T, 3)).astype("f4") * 0.05)[0, 64:192:32, 128] - KNOWN).max())
    print(f"the known tile: {off:.1e} off", flush=True)
    if not off < 1e-4:  # one level of a picture of 8 bits is 4e-3; right ones were 1e-7 off
        sys.exit("this torch, or this GPU, does not calculate the network as it was meant")
    return run


def quiet(first, run):
    """rows, columns, layers -> the same without the noise."""
    h, w, _ = first.shape
    median = np.median(first[::4, ::4], axis=[0, 1]).astype("f4")
    mad = np.median(np.abs(first[::4, ::4] - median), axis=[0, 1]).astype("f4")
    ni, nj = h // S + 1, w // S + 1
    im = np.concatenate((first, first[h - (ni * S - h):]), 0)
    im = np.concatenate((im, im[:, w - (nj * S - w):]), 1)
    im = np.concatenate((im[:O], im, im[im.shape[0] - O:]), 0)
    im = np.concatenate((im[:, :O], im, im[:, im.shape[1] - O:]), 1)
    out, spots = im.copy(), [(S * i, S * j) for j in range(nj) for i in range(ni)]
    for k in range(0, len(spots), BATCH):
        some = spots[k:k + BATCH]
        x = np.stack([(im[y:y + T, z:z + T] - median) / mad * 0.04 for y, z in some]).astype("f4")
        r = run(np.clip(x, -LIMIT, LIMIT))
        r = np.where(x < LIMIT, r, x) / 0.04 * mad + median
        for (y, z), tile in zip(some, r):
            out[y + O:y + O + S, z + O:z + O + S] = tile[O:O + S, O:O + S]
    return np.clip(np.where(first < LIMIT / 0.04 * mad + median, out[O:h + O, O:w + O], first), 0, 1)


def one(source, run):
    """What is wrong with the picture is written next to it. What is wrong with the machine is not the picture's fault: it goes up, and the picture still waits."""
    folder, began, lock = os.path.dirname(source), time.time(), None
    new = f"{folder}/clean.{os.getpid()}"
    try:
        lock = open(source, "rb")
        fcntl.flock(lock, fcntl.LOCK_EX)  # how Darkroom sees that somebody is at it; whoever dies loses it
        head, a = fits.read(source)
        a = np.moveaxis(a, 0, -1)
        if min(a.shape[:2]) < T or not np.isfinite(a).all():
            raise ValueError("too small, or not all of it are numbers")
        out = quiet(a, run)
        if not np.isfinite(out).all():
            raise ValueError("what came out are not all numbers")
        fits.write(new, np.moveaxis(out, -1, 0), head)
        os.rename(new, folder + "/clean.fit")
        print("done", os.path.basename(folder)[:12], round(time.time() - began), "s", flush=True)
    except ValueError as e:
        with open(new, "w") as f:
            f.write(str(e))
        os.rename(new, folder + "/failed")
    except FileNotFoundError:
        if os.path.exists(source):
            raise
        print("not wanted any more:", os.path.basename(folder)[:12], flush=True)  # Darkroom took it away: its set of files has changed, or its owner threw it away
    finally:
        lock and lock.close()


def once(run=None):
    while todo := waiting():
        run = run or model()
        one(todo[0], run)
    return run


if __name__ == "__main__":
    if sys.argv[1:] == ["once"]:
        once()
    elif sys.argv[1:] == ["loop"]:
        net = model()  # the download now, not when somebody waits
        while True:
            net = once(net)
            time.sleep(5)
    else:
        sys.exit(__doc__)
