"""Writes assets/brain.bz2, which tells the app how to make its small language model out of Google's file (see
taskmanager/shrink.py):

    python tools/make_brain.py google.gguf words.gguf assets/brain.bz2

google.gguf: Gemma 3 1B, trained for small numbers (ai/gemma3-qat:1B-Q4_K_M in Docker's library). Some facts and kinds of
word pieces in it are wrong, so those come from words.gguf (ai/gemma3:1B-Q4_K_M). It needs "pip install gguf numpy".
"""

import bz2
import json
import re
import sys
import tempfile
from pathlib import Path

import numpy as np
from gguf import GGUFReader, GGUFValueType, GGUFWriter, GGMLQuantizationType

PIECES, TABLE = "tokenizer.ggml.", "token_embd.weight"
NORMAL, SPECIAL = 1, 3
OURS = re.compile("[ -~▁\n\t\u0980-\u09ff।\u200c\u200d‘’“”–—…°৳]+")
STAY = {"<pad>", "<eos>", "<bos>", "<unk>", "<start_of_turn>", "<end_of_turn>"}
LEAVE_OUT = "general.architecture", "general.file_type", "general.quantization_version", "tokenizer.chat_template"


def make(google, words, plan):
    source, facts = GGUFReader(google), GGUFReader(words).fields
    pieces, kinds = (facts[PIECES + name].contents() for name in ("tokens", "token_type"))
    keep = [n for n, (piece, kind) in enumerate(zip(pieces, kinds))
            if (piece in STAY if kind == SPECIAL else kind != NORMAL or OURS.fullmatch(piece))]
    now = {old: new for new, old in enumerate(keep)}
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "small.gguf"
        out = GGUFWriter(file, "gemma3")
        for name, field in facts.items():
            if name.startswith("GGUF.") or name in LEAVE_OUT:
                continue
            value = field.contents()
            if name in (PIECES + "tokens", PIECES + "token_type", PIECES + "scores"):
                value = [value[n] for n in keep]
            elif name.startswith(PIECES) and name.endswith("_id"):
                value = now[value]
            out.add_key_value(name, value, field.types[0], field.types[-1] if field.types[0] == GGUFValueType.ARRAY else None)
        out.add_quantization_version(2)
        out.add_file_type(2)
        for table in source.tensors:  # only the places matter here, so the numbers can be anything
            data = np.zeros((len(keep), table.shape[0] // 32 * 18), np.uint8) if table.name == TABLE else table.data
            out.add_tensor(table.name, data, raw_dtype=GGMLQuantizationType.Q4_0 if table.name == TABLE else table.tensor_type)
        out.write_header_to_file()
        out.write_kv_data_to_file()
        out.write_tensors_to_file()
        out.close()
        new = {table.name: table for table in GGUFReader(file).tensors}
        head = min(table.data_offset for table in new.values())
        begin, table = file.read_bytes()[:head], next(x for x in source.tensors if x.name == TABLE)
        how = {"head": head, "size": file.stat().st_size, "table": int(table.data_offset), "width": int(table.shape[0]),
               "copy": [[int(x.data_offset), int(x.n_bytes), int(new[x.name].data_offset)] for x in source.tensors]}
    stays = np.zeros(-(-len(pieces) // 8) * 8, np.uint8)
    stays[keep] = 1
    Path(plan).write_bytes(bz2.compress(json.dumps(how).encode() + b"\n" + begin + np.packbits(stays).tobytes()))


if __name__ == "__main__":
    make(*sys.argv[1:])
