"""Voice files that come along inside the app, or are fetched by it."""
import hashlib
import io
import json
import random
import re
import ssl
import tarfile
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from taskmanager.voice.listener import Listener, NoEars
from taskmanager.voice.packs import BANGLA, BANGLA_VOICE, BRAIN, ENGLISH, Pack, Whole, download, place
from taskmanager.voice.speaker import BanglaVoice


def fill(folder, pack):
    folder.mkdir(parents=True)
    for name in pack.files:
        (folder / name).write_text("x")


def with_files(listener):
    """A listener that finds everything it needs, though nothing real is in the files."""
    for folder, pack in listener.packs.items():
        fill(folder, pack)
    return listener


def test_files_that_came_with_the_app_are_used(tmp_path):
    ours, theirs = tmp_path / "app", tmp_path / "phone"
    fill(ours / "english", ENGLISH), fill(theirs / "bangla", BANGLA)
    assert place(theirs, "english", ENGLISH, ours) == ours / "english"
    assert place(theirs, "bangla", BANGLA, ours) == theirs / "bangla"
    assert place(theirs, "speaks", BANGLA, ours) == theirs / "speaks"  # not there yet, so it will be fetched to here


def test_the_app_looks_there_by_itself(tmp_path, monkeypatch):
    monkeypatch.setattr("taskmanager.voice.packs.INSIDE", tmp_path / "app")
    fill(tmp_path / "app" / "english", ENGLISH), fill(tmp_path / "app" / "bangla", BANGLA)
    assert Listener(tmp_path / "phone").ready
    assert not BanglaVoice(tmp_path / "phone" / "speaks-bangla").ready


def test_every_voice_file_is_packed_into_the_app():
    spec = (Path(__file__).resolve().parents[1] / "buildozer.spec").read_text("utf-8")
    packed = set(re.search(r"^source\.include_exts = (.+)$", spec, re.M)[1].split(","))
    needed = {Path(name).suffix[1:] for pack in (ENGLISH, BANGLA, BANGLA_VOICE) for name in pack.files}
    assert needed <= packed


def test_the_ears_find_the_newer_cpp_library_they_were_made_with():
    """Without it the app opens, but the microphone answers "cannot locate symbol __hash_memory"."""
    root = Path(__file__).resolve().parents[1]
    spec = (root / "buildozer.spec").read_text("utf-8")
    pattern = re.search(r"^android\.add_libs_arm64_v8a = (.+)$", spec, re.M)[1]
    assert [b"__hash_memory" in file.read_bytes() for file in root.glob(pattern) if file.name == "libc++_shared.so"] == [True]


# ---------------------------------------------------------------- fetching them on the phone, over a connection that breaks

class Shop(BaseHTTPRequestHandler):
    """Serves one file. cuts: after how many bytes the connection breaks, for each request; None is a good connection."""
    content, cuts, asked, goes_on, tickets = b"", [], [], True, []

    def do_GET(self):
        if self.path == "/ticket":
            self.tickets.append(f"t{len(self.tickets)}")
            return self._say(json.dumps({"token": self.tickets[-1]}).encode())
        if self.path.startswith("/library"):  # like Docker's: it wants a ticket, and sends one on to where the file is
            if self.headers.get("Authorization") != f"Bearer {self.tickets[-1] if self.tickets else ''}":
                return self.send_error(401)
            self.send_response(307)
            self.send_header("Location", "/file")
            return self.end_headers()
        if "Authorization" in self.headers:
            return self.send_error(400)  # that address is a ticket already, and two are too many
        first = int((self.headers.get("Range") or "bytes=0-")[6:].rstrip("-"))
        self.asked.append(first)
        if first and self.goes_on:
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {first}-{len(self.content) - 1}/{len(self.content)}")
        else:
            first = 0
            self.send_response(200)
        self.send_header("Content-Length", str(len(self.content) - first))
        self.end_headers()
        cut = self.cuts.pop(0) if self.cuts else None
        self.wfile.write(self.content[first:] if cut is None else self.content[first:first + cut])

    def _say(self, content):
        self.send_response(200)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *_):
        pass


@pytest.fixture
def shop(monkeypatch):
    voice, box = random.Random(1).randbytes(300_000), io.BytesIO()
    with tarfile.open(fileobj=box, mode="w:bz2") as tar:
        info = tarfile.TarInfo("model/voice.onnx")
        info.size = len(voice)
        tar.addfile(info, io.BytesIO(voice))
    monkeypatch.setattr(Shop, "content", box.getvalue()), monkeypatch.setattr(Shop, "cuts", [])
    monkeypatch.setattr(Shop, "asked", []), monkeypatch.setattr(Shop, "goes_on", True), monkeypatch.setattr(Shop, "tickets", [])
    monkeypatch.setattr("taskmanager.voice.packs.WAIT", 0)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    Shop.address = f"http://127.0.0.1:{server.server_port}"
    Shop.pack = Pack(f"http://127.0.0.1:{server.server_port}/voice.tar.bz2", len(Shop.content), {"voice.onnx": hashlib.sha256(voice).hexdigest()})
    yield Shop
    server.shutdown()


def test_a_broken_download_goes_on_where_it_stopped(shop, tmp_path):
    shop.cuts[:] = [100_000, 50_000]
    seen = []
    download({tmp_path / "voice": shop.pack}, seen.append)
    assert shop.pack.ready(tmp_path / "voice") and shop.asked == [0, 100_000, 150_000]
    assert seen == sorted(seen) and seen[-1] == 1.0
    assert [p.name for p in tmp_path.iterdir()] == ["voice"], "nothing is left behind"


def test_after_the_app_was_closed_it_goes_on_too(shop, tmp_path):
    shop.cuts[:] = [100_000] + [0] * 9
    with pytest.raises(OSError):
        download({tmp_path / "voice": shop.pack}, lambda part: None)
    assert not shop.pack.ready(tmp_path / "voice")
    shop.cuts.clear(), shop.asked.clear()
    seen = []
    download({tmp_path / "voice": shop.pack}, seen.append)
    assert shop.asked == [100_000] and shop.pack.ready(tmp_path / "voice") and seen[0] > .2


def test_a_server_that_can_only_start_over(shop, tmp_path):
    shop.goes_on, shop.cuts[:] = False, [100_000]
    download({tmp_path / "voice": shop.pack}, lambda part: None)
    assert shop.pack.ready(tmp_path / "voice")


def test_what_came_damaged_is_fetched_anew_the_next_time(shop, tmp_path):
    right, shop.content = shop.content, shop.content[:1000] + b"x" * 1000 + shop.content[2000:]
    with pytest.raises(OSError, match="damaged"):
        download({tmp_path / "voice": shop.pack}, lambda part: None)
    shop.content = right
    download({tmp_path / "voice": shop.pack}, lambda part: None)
    assert shop.pack.ready(tmp_path / "voice")


def test_the_phone_gets_its_list_of_trusted_servers(monkeypatch, tmp_path):
    """Android's Python has none of its own: without it every download fails there."""
    used = []

    def urlopen(request, timeout, context):
        used.append(context)
        raise OSError("enough")

    monkeypatch.setattr("taskmanager.voice.packs.WAIT", 0), monkeypatch.setattr("urllib.request.urlopen", urlopen)
    with pytest.raises(OSError, match="enough"):
        download({tmp_path / "voice": ENGLISH}, lambda part: None)
    assert used[0].verify_mode == ssl.CERT_REQUIRED and len(used[0].get_ca_certs()) > 50


def test_a_full_phone_is_told_before_anything_is_fetched(shop, tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.disk_usage", lambda folder: SimpleNamespace(free=100_000))
    with pytest.raises(OSError, match="0.1 GB"):
        download({tmp_path / "voice": replace(shop.pack, room=120_000_000)}, lambda part: None)
    assert shop.asked == []


# ---------------------------------------------------------------- Bolt's brain: one big file from Docker's library

@pytest.fixture
def library(shop, monkeypatch):
    """It has a file of 300 000 letters, and the phone makes a smaller one of it."""
    shop.content = random.Random(2).randbytes(300_000)

    def half(source, target, on_part):
        Path(target).write_bytes(Path(source).read_bytes()[:150_000])
        on_part(1)

    shop.brain = Whole(shop.address + "/library", 300_000, {"model.gguf": 150_000}, room=500_000, ticket=shop.address + "/ticket",
                       sha256=hashlib.sha256(shop.content).hexdigest(), make=half)
    return shop


def test_the_brain_is_fetched_with_a_ticket_and_made_small(library, tmp_path):
    seen = []
    download({tmp_path / "brain": library.brain}, seen.append)
    assert (tmp_path / "brain" / "model.gguf").read_bytes() == library.content[:150_000]
    assert seen == sorted(seen) and seen[-1] == 1 and [p.name for p in tmp_path.iterdir()] == ["brain"]


def test_every_new_try_gets_a_new_ticket(library, tmp_path):
    """One is good for five minutes, and the file is a gigabyte."""
    library.cuts[:] = [100_000, 100_000]
    download({tmp_path / "brain": library.brain}, lambda part: None)
    assert library.asked == [0, 100_000, 200_000] and library.tickets == ["t0", "t1", "t2"]


def test_a_brain_that_came_damaged_is_not_used(library, tmp_path):
    library.content = library.content[:-1] + b"x"
    with pytest.raises(OSError, match="damaged"):
        download({tmp_path / "brain": library.brain}, lambda part: None)
    assert not [*tmp_path.iterdir()]


def test_a_brain_that_was_not_made_whole_is_not_used(library, tmp_path):
    def cut(source, target, on_part):
        Path(target).write_bytes(b"x")

    with pytest.raises(OSError, match="damaged"):
        download({tmp_path / "brain": replace(library.brain, make=cut)}, lambda part: None)
    assert not library.brain.ready(tmp_path / "brain")


def test_where_the_brain_comes_from_and_how_much_room_it_needs():
    assert BRAIN.url.startswith("https://registry-1.docker.io/v2/ai/gemma3-qat/blobs/sha256:" + BRAIN.sha256)
    assert BRAIN.ticket.startswith("https://auth.docker.io/") and BRAIN.room > BRAIN.size + BRAIN.files["model.gguf"]


# ---------------------------------------------------------------- before they are there

def test_somebody_else_can_hear_for_it(tmp_path):
    listener = Listener(tmp_path)
    assert not listener.ready and not listener.has_files
    listener.helped = lambda: True  # the phone's speech service, or the online AI
    assert listener.ready and not listener.has_files
    with pytest.raises(NoEars):
        listener.write_down(np.ones(1000, np.float32))
