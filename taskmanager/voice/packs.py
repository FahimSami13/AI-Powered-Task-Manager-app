"""Bolt's ears, voice and brain: one download each, checked, and after that no internet is needed."""

import hashlib
import json
import shutil
import tarfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..lang import t
from ..services import safe_connection
from ..shrink import shrink

INSIDE = Path(__file__).resolve().parents[2] / "voice"  # files that came with the app (see tools/get_voices.py)
_FROM = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
TRIES, WAIT = 5, 2.0  # how often in a row nothing may come, and the seconds before the next try
_FETCHING = .85       # this part of the time goes into the download, the rest into unpacking


@dataclass(frozen=True)
class Pack:
    """An archive with files."""
    url: str
    size: int    # bytes to download
    files: dict  # name: sha256, so a broken or swapped download is never used
    room: int = 0     # bytes that have to be free
    ticket: str = ""  # where to ask for a ticket first

    def ready(self, folder):
        return all((Path(folder) / name).is_file() for name in self.files)

    def unpack(self, box, folder, on_part):
        """Put the files of the download into folder. False if they are not right."""
        done = 0

        def count(size):
            nonlocal done
            done += size
            on_part(done / self.size)

        try:
            with open(box, "rb") as file, tarfile.open(fileobj=_Counting(file, count), mode="r|bz2") as tar:
                for member in tar:
                    name = member.name.rsplit("/", 1)[-1]
                    if name in self.files and member.isfile():
                        with open(folder / name, "wb") as out:
                            shutil.copyfileobj(tar.extractfile(member), out)
        except (tarfile.TarError, EOFError, ValueError):
            return False
        return all((folder / name).exists() and _sha256(folder / name) == expected for name, expected in self.files.items())


@dataclass(frozen=True)
class Whole(Pack):
    """One big file, which the phone makes into another one. files: {its name: its size}."""
    sha256: str = ""  # of the download
    make: object = shrink

    def unpack(self, box, folder, on_part):
        if _sha256(box) != self.sha256:
            return False
        [(name, size)] = self.files.items()
        self.make(box, folder / name, on_part)
        return (folder / name).stat().st_size == size


# Writes down English (NVIDIA's small Parakeet model)
ENGLISH = Pack(_FROM + "asr-models/sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2", 104337827, {
    "model.int8.onnx": "9177a9146cf32ee0cc8152276ef95116f312018d316be37ccf57f7efea81fc1a",
    "tokens.txt": "450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10"})
# Writes down Bangla (Vosk's small Bangla model)
BANGLA = Pack(_FROM + "asr-models/sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09.tar.bz2", 87289525, {
    "encoder.onnx": "779f2412d6fa56f76be9fe71349cdf3edd10434ae9b1fc5e49834fb904320516",
    "decoder.onnx": "fc03e8ca154593b95748198a56de115d4e6048d97c41692f93dfefb05f3693b4",
    "joiner.onnx": "1df7319f4f9c36d7130cacaf629e1d52e904070e7a14bca9d4f209edeb162da6",
    "tokens.txt": "6f3a4d64d7da07e7dd7f3fd679e07607be3ec149d1b807726dbb8bbcc80a9fe1",
    "unigram_500.vocab": "b580649f4edb7f23581a0531db5c95eebf82c7185eabcf3e1f8439204577ad5f"})
# Speaks Bangla, for computers that have no Bangla voice of their own
BANGLA_VOICE = Pack(_FROM + "tts-models/vits-coqui-bn-custom_female.tar.bz2", 108053596, {
    "model.onnx": "8d64b23b4069feded76fda6543849516947d06db8dae3d90109e67d12c402323",
    "tokens.txt": "2509dbac49f4ee52cc9c260f92f8634ce87342d7f3e2cb434b0c3b68c54f7d51"})
# Talks freely: Google's Gemma 3 with one billion numbers, from Docker's library. The phone makes it half as big (see shrink.py)
_BRAIN, _BRAIN_SUM = "ai/gemma3-qat", "cd2a46a3581fd385ee72688490370ef3e025b7e2daf016615593241b18bd6166"
MODEL = "model.gguf"
BRAIN = Whole(f"https://registry-1.docker.io/v2/{_BRAIN}/blobs/sha256:{_BRAIN_SUM}", 1003541152, {MODEL: 496942144}, room=1_700_000_000,
              ticket=f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{_BRAIN}:pull", sha256=_BRAIN_SUM)


def brain_in(files):
    """The folder of the language model, in the folder of the app."""
    return Path(files) / "brain"


def place(folder, name, pack, inside=None):
    """Where a pack is: with the app if it came along, otherwise in the folder it is fetched to."""
    ours = Path(inside or INSIDE) / name
    return ours if pack.ready(ours) else Path(folder) / name


def missing(packs):
    """Those that are still to be fetched, of {folder: pack}."""
    return {folder: pack for folder, pack in packs.items() if not pack.ready(folder)}


def megabytes(packs):
    return round(sum(p.size for p in packs) / 1e6)


class _Counting:
    """Passes a download through while reporting how much has arrived."""

    def __init__(self, source, on_bytes):
        self.source, self.on_bytes = source, on_bytes

    def read(self, size=-1):
        data = self.source.read(size)
        self.on_bytes(len(data))
        return data


def download(packs, on_progress):
    """Fetch {folder: pack}. A pack's files only appear in its folder once all are complete and correct.
    When the connection breaks or the app is closed, the next try goes on where this one stopped."""
    packs = {Path(folder): pack for folder, pack in packs.items() if not pack.ready(folder)}
    total, seen = sum(p.size for p in packs.values()), 0

    def count(size):
        nonlocal seen
        seen += size
        on_progress(max(0, min(seen / total, .99)))

    for folder, pack in packs.items():
        _fetch(folder, pack, count)
    on_progress(1.0)


def _fetch(folder, pack, on_bytes):
    unfinished, box = folder.with_name(folder.name + ".part"), folder.with_name(folder.name + ".download")
    shutil.rmtree(unfinished, ignore_errors=True)
    unfinished.mkdir(parents=True)
    done = 0

    def unpacked(part):
        nonlocal done
        on_bytes((part - done) * pack.size * (1 - _FETCHING))
        done = part

    try:
        have = box.stat().st_size if box.exists() else 0
        if shutil.disk_usage(unfinished).free < pack.room - have:
            raise OSError(t("There is not enough free space on this phone. I need {n} GB.", n=f"{pack.room / 1e9:.1f}"))
        _get(pack, box, lambda size: on_bytes(size * _FETCHING))
        if not pack.unpack(box, unfinished, unpacked):
            box.unlink()
            raise OSError(t("The download was damaged. Please try again."))
        shutil.rmtree(folder, ignore_errors=True)
        unfinished.rename(folder)
        box.unlink()
    finally:
        shutil.rmtree(unfinished, ignore_errors=True)


def _asks_for(pack, have):
    """The request for a pack, from where the last one stopped. Docker's library wants a ticket with it, which anybody gets.
    The ticket must not travel on to the place where the file is, and is good for a few minutes only."""
    request = urllib.request.Request(pack.url, headers={"User-Agent": "TaskManager", **({"Range": f"bytes={have}-"} if have else {})})
    if pack.ticket:
        with urllib.request.urlopen(pack.ticket, timeout=30, context=safe_connection()) as response:
            request.add_unredirected_header("Authorization", f"Bearer {json.load(response)['token']}")
    return request


def _get(pack, box, on_bytes):
    """Fetch one file. What is there already is not fetched again."""
    trusted, tries = safe_connection(), 0
    have = box.stat().st_size if box.exists() else 0
    on_bytes(have)
    while True:
        before = have
        try:
            with urllib.request.urlopen(_asks_for(pack, have), timeout=30, context=trusted) as response:
                if have and response.status != 206:  # it can only start over
                    on_bytes(-have)
                    have = before = 0
                whole = have + int(response.headers["Content-Length"])
                with open(box, "ab" if have else "wb") as out:
                    while piece := response.read(1 << 16):
                        out.write(piece)
                        have += len(piece)
                        on_bytes(len(piece))
            if have == whole:
                return
            problem = OSError(t("The connection broke."))
        except urllib.error.HTTPError as wrong:
            if wrong.code == 416:  # nothing is missing any more
                return
            problem = wrong
        except OSError as wrong:
            problem = wrong
        tries = 0 if have > before else tries + 1
        if tries == TRIES:
            raise problem
        time.sleep(WAIT * tries)


def _sha256(path):
    total = hashlib.sha256()
    with open(path, "rb") as f:
        while piece := f.read(1 << 20):
            total.update(piece)
    return total.hexdigest()
