"""Makes the language model small and quick enough for a phone.

Google gives Gemma 3 away with its table of word pieces in large numbers, and for every language of the world. This
writes the same model with small numbers there too (Q4_0), and without the pieces that English and Bangla never need.
Half the size is left, and it reads three times as fast. The rest is copied as it is.

assets/brain.bz2 says how, for exactly one source: in its first line which bytes go where, and after that the beginning
of the new file and one bit for every piece that stays (made by tools/make_brain.py).
"""

import bz2
import json
from pathlib import Path

from .voice.later import np

PLAN = Path(__file__).resolve().parents[1] / "assets" / "brain.bz2"
_AT_ONCE = 4096  # rows


def small(rows):
    """Numbers as Q4_0: for every 32 of them one scale, and four bits each."""
    blocks = rows.astype(np.float32).reshape(-1, 32)
    most = np.take_along_axis(blocks, np.abs(blocks).argmax(1)[:, None], 1)
    scale = most / np.float32(-8)
    back = np.divide(np.float32(1), scale, out=np.zeros_like(scale), where=scale != 0)
    bits = np.minimum(15, (blocks * back + np.float32(8.5)).astype(np.int8)).astype(np.uint8)
    out = np.empty((len(blocks), 18), np.uint8)
    out[:, :2] = scale.astype("<f2").view(np.uint8)
    out[:, 2:] = bits[:, :16] | bits[:, 16:] << 4
    return out


def shrink(source, target, on_part=lambda part: None, plan=PLAN):
    """source, target: files. on_part(0 to 1) tells how far it is."""
    first, rest = bz2.decompress(Path(plan).read_bytes()).split(b"\n", 1)
    how = json.loads(first)
    keep = np.flatnonzero(np.unpackbits(np.frombuffer(rest[how["head"]:], np.uint8)))
    with open(source, "rb") as file, open(target, "wb") as out:
        out.write(rest[:how["head"]])
        for old, size, new in how["copy"]:
            out.write(bytes(new - out.tell()))
            if old == how["table"]:
                _fewer_rows(file, out, old, how["width"], keep)
            else:
                file.seek(old)
                out.write(file.read(size))
            on_part(out.tell() / how["size"])
        out.write(bytes(how["size"] - out.tell()))


def _fewer_rows(file, out, begin, width, keep):
    for first in range(0, int(keep[-1]) + 1, _AT_ONCE):
        mine = keep[(keep >= first) & (keep < first + _AT_ONCE)] - first
        if len(mine):
            file.seek(begin + first * width * 2)
            rows = np.frombuffer(file.read((int(mine[-1]) + 1) * width * 2), "<f2").reshape(-1, width)
            out.write(small(rows[mine]).tobytes())
