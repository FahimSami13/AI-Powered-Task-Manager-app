"""The phone makes its small language model by itself, out of the file that Google gives away."""
import bz2
import json

import numpy as np

from taskmanager.shrink import PLAN, shrink, small


def test_numbers_become_small_the_way_llama_does_it():
    rows = np.array([[-1.0, 0.0, 0.5, *[0.25] * 29], [0.0] * 32], np.float16)
    one, two = small(rows)
    assert one[:2].view("<f2")[0] == 0.125 and one[2] == 0 | 10 << 4 and one[3] == 8 | 10 << 4  # -1 -> 0, 0 -> 8, .25 -> 10
    assert two.tolist() == [0, 128] + [8 | 8 << 4] * 16


def test_keeps_only_the_rows_it_needs_and_copies_the_rest(tmp_path):
    table = np.arange(5 * 32, dtype=np.float16).reshape(5, 32)
    (tmp_path / "big").write_bytes(b"old head" + table.tobytes() + b"other numbers")
    how = {"head": 8, "size": 64 + 13 + 3, "table": 8, "width": 32, "copy": [[8, 320, 16], [328, 13, 64]]}
    (tmp_path / "plan").write_bytes(bz2.compress(json.dumps(how).encode() + b"\nnew head" + np.packbits([1, 0, 0, 1, 0, 0, 0, 0]).tobytes()))
    parts = []
    shrink(tmp_path / "big", tmp_path / "small", parts.append, tmp_path / "plan")
    new = (tmp_path / "small").read_bytes()
    assert new[:8] == b"new head" and new[16:52] == small(table[[0, 3]]).tobytes() and new[64:77] == b"other numbers" and len(new) == 80
    assert parts == sorted(parts) and parts[-1] <= 1


def test_the_plan_comes_along_with_the_app():
    spec = (PLAN.parents[1] / "buildozer.spec").read_text("utf-8")
    assert PLAN.is_file() and "bz2" in spec.split("source.include_exts = ")[1].split("\n")[0].split(",")
