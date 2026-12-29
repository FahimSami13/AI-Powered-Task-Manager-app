"""One tap makes Bolt complete: its ears, its voice and its brain, one after the other."""
import pytest

from taskmanager import downloads
from taskmanager.downloads import Downloads
from taskmanager.voice.packs import Pack

VOICES, BRAIN = Pack("voices", 100, {}), Pack("brain", 300, {})


class Phone:
    """Fetches at once, and remembers what."""

    def __init__(self, monkeypatch):
        self.left, self.fetched, self.online, self.breaks_at, self.changes = {"voices": {"v": VOICES}, "brain": {"b": BRAIN}}, [], True, None, 0
        self.jobs, self.parts, self.kept = [], [], set()
        monkeypatch.setattr(downloads, "download", self.download)
        self.it = Downloads(lambda kind: self.left[kind], lambda: self.online, self.changed, self.keep, self.jobs.append)

    def keep(self, kinds):
        self.kept = set(kinds)

    def changed(self):
        self.changes += 1

    def download(self, packs, on_progress):
        for folder, pack in packs.items():
            on_progress(.5)
            self.parts.append(self.it.part)
            if folder == self.breaks_at:
                raise OSError("The connection broke.")
            self.fetched.append(folder)
            for some in self.left.values():
                some.pop(folder, None)

    def work(self):
        while self.jobs:
            self.jobs.pop(0)()


@pytest.fixture
def phone(monkeypatch):
    return Phone(monkeypatch)


def test_gets_everything_with_one_tap(phone):
    phone.it.get("voices", "brain")
    assert phone.it.busy and phone.it.is_getting("brain")
    phone.work()
    assert phone.fetched == ["v", "b"] and phone.parts == [50 / 400, 250 / 400] and not phone.it.busy and not phone.it.problem


def test_only_what_was_asked_for(phone):
    phone.it.get("voices")
    assert not phone.it.is_getting("brain")
    phone.work()
    assert phone.fetched == ["v"] and phone.kept == {"voices"}


def test_what_is_asked_for_meanwhile_comes_after_it(phone):
    phone.it.get("voices")
    phone.it.get("brain")
    assert len(phone.jobs) == 1
    phone.work()
    assert phone.fetched == ["v", "b"]


def test_each_one_can_be_used_as_soon_as_it_is_there(phone):
    phone.it.get("voices", "brain")
    before = phone.changes
    phone.work()
    assert phone.changes - before == 3  # after the ears, after the brain, and when all is done


def test_a_lost_connection_is_told_and_it_goes_on_later(phone):
    phone.breaks_at = "b"
    phone.it.get("voices", "brain")
    phone.work()
    assert phone.fetched == ["v"] and "The connection broke." in phone.it.problem and not phone.it.busy
    phone.breaks_at = None
    phone.it.go_on(phone.kept)
    phone.work()
    assert phone.fetched == ["v", "b"] and not phone.it.problem


def test_nothing_goes_on_that_nobody_asked_for(phone):
    phone.it.go_on(set())
    assert not phone.jobs and not phone.it.busy
    phone.left["voices"].clear()
    phone.it.go_on({"voices"})
    assert not phone.jobs


def test_without_internet_it_says_when_it_will_come(phone):
    phone.online = False
    phone.it.get("brain")
    assert not phone.jobs and "Wi-Fi" in phone.it.problem and phone.kept == {"brain"}


def test_how_much_is_still_to_come(phone):
    assert phone.it.size("voices", "brain") == "0 MB"


@pytest.mark.parametrize("size, words", [(299_681_000, "300 MB"), (1_003_541_152, "1 GB"), (1_303_222_000, "1.3 GB")])
def test_sizes_in_short_words(phone, size, words):
    phone.left["brain"] = {"b": Pack("", size, {})}
    assert phone.it.size("brain") == words
