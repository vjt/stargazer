"""FITS as Siril writes it, 32 bits and three layers. read(path) -> header, array (layers, rows, columns); write(path, array, header); size(path) -> width, height."""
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
        if card(head, b"BITPIX") != -32 or len(n) != 3:
            raise ValueError("not a FITS file of three layers and 32 bits")
        return head, np.fromfile(f, ">f4", n[0] * n[1] * n[2]).reshape(n).astype("f4")


def write(path, a, head):
    b = a.astype(">f4").tobytes()
    with open(path, "wb") as f:
        f.write(head + b + b"\0" * (-len(b) % 2880))
