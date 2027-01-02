"""FITS as Siril writes it, one layer or three of 32 bits, or 16 as write16 does. read(path) -> header, array (layers, rows, columns); write(path, array, header); size(path) -> width, height.
What came from the camera needs no more than 16 bits: write16(path, array). seen(path, ...) gives a part of either as the page wants it."""
import re

import numpy as np

END = b"END" + b" " * 77


def card(head, key):
    return int(re.search(rb"%s *= *(-?\d+)" % key, head)[1])


def header(f):
    head = b""
    while END not in head[-2880:]:
        block = f.read(2880)
        if len(block) < 2880:
            raise ValueError("not a FITS file, or not all of it")
        head += block
    return head


def size(path):
    with open(path, "rb") as f:
        head = header(f)
    return card(head, b"NAXIS1"), card(head, b"NAXIS2")


def read(path):
    with open(path, "rb") as f:
        head = header(f)
        n = [card(head, b"NAXIS%d" % k) for k in range(card(head, b"NAXIS"), 0, -1)]
        bits = card(head, b"BITPIX")
        if bits not in (-32, 16) or len(n) not in (2, 3):
            raise ValueError("not a picture")
        n = [1] * (3 - len(n)) + n
        a = np.fromfile(f, ">f4" if bits == -32 else ">i2", n[0] * n[1] * n[2]).reshape(n).astype("f4")
        return head, a if bits == -32 else (a + 32768) / 65535


def write16(path, a):
    """0 to 1, in 65535 steps."""
    cards = ["SIMPLE  =                    T"] + [f"{k:8}= {v:20d}" for k, v in (("BITPIX", 16), ("NAXIS", 3), ("NAXIS1", a.shape[2]), ("NAXIS2", a.shape[1]), ("NAXIS3", 3), ("BZERO", 32768), ("BSCALE", 1))]
    write(path, np.round(a * 65535) - 32768, "".join(c.ljust(80) for c in cards).encode().ljust(2800) + END, ">i2")


def codes(path, layers=slice(None), rows=slice(None), columns=slice(None)):
    """For the page: the colours of each point one after the other, the first row on top as on a screen, each number as its square root in 65535 steps. So the steps are finest in the
    dark, where the stretch pulls most: at the sky (0.01) half a step is 0.12 of a level of the finished picture with the strongest stretch seen so far (middle 0.0032), 0.02 with 0.02."""
    with open(path, "rb") as f:
        head = header(f)
    short = card(head, b"BITPIX") == 16
    a = np.memmap(path, ">i2" if short else ">f4", "r", len(head), (3, card(head, b"NAXIS2"), card(head, b"NAXIS1")))[layers, ::-1][:, rows, columns]
    a = (a.astype("f4") + 32768) / 65535 if short else a
    return np.moveaxis(np.sqrt(a) * 65535 + 0.5, 0, -1).astype("<u2")


def write(path, a, head, kind=">f4"):
    b = a.astype(kind).tobytes()
    with open(path, "wb") as f:
        f.write(head + b + b"\0" * (-len(b) % 2880))
