"""What makes Bolt complete: its own ears and voice, and its brain. The app comes without them, so that it is small enough
to share, and fetches them one after the other when somebody asks for it."""

import threading

from .lang import t
from .voice.packs import download

KINDS = "voices", "brain"  # in this order


def _in_background(job):
    threading.Thread(target=job, daemon=True).start()


class Downloads:
    def __init__(self, missing, is_online, changed, keep, work=_in_background):
        """missing(kind) gives {folder: pack} still to fetch. changed() is called from any thread when there is something new
        to show or to use. keep(kinds) stores what was asked for, because the phone may close the app in the middle of it."""
        self._missing, self._is_online, self._changed, self._keep, self._work = missing, is_online, changed, keep, work
        self._asked = set()
        self.busy, self.part, self.problem = False, 0.0, ""

    def left(self, *kinds):
        return {folder: pack for kind in KINDS if kind in kinds for folder, pack in self._missing(kind).items()}

    def size(self, *kinds):
        """How much is still to come, in short words."""
        size = sum(pack.size for pack in self.left(*kinds).values())
        return f"{size / 1e9:.1f} GB".replace(".0 ", " ") if size >= 950e6 else f"{round(size / 1e6)} MB"

    def is_getting(self, kind):
        return self.busy and kind in self._asked and bool(self._missing(kind))

    def get(self, *kinds):
        """Somebody asked for these."""
        self._asked |= set(kinds)
        self._keep(self._asked)
        if self.busy:
            return
        if self._is_online():
            self.busy, self.part, self.problem = True, 0.0, ""
            self._work(self._fetch)
        else:
            self.problem = t("There is no internet right now. I'll get them when you open the app on Wi-Fi.")
        self._changed()

    def go_on(self, kinds):
        """With what was asked for earlier."""
        if self.left(*kinds):
            self.get(*kinds)

    def _fetch(self):
        try:
            while left := self.left(*self._asked):
                total, done = sum(pack.size for pack in left.values()), 0
                for folder, pack in left.items():
                    download({folder: pack}, lambda part, done=done, size=pack.size: setattr(self, "part", (done + part * size) / total))
                    done += pack.size
                    self._changed()
        except Exception as problem:  # no internet, no space...
            self.problem = t("That didn't work: {problem}", problem=problem)
        self.busy = False
        self._changed()
