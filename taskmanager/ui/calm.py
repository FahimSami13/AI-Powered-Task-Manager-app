"""Work that can wait until nobody is waiting: the app does one thing at a time, and stands still meanwhile.

Most of it is Python's own tidying up. A page is made of a hundred thousand little things that hold on to each other, and
Python looks through every one of them to find those that nobody needs any more. By itself it does that whenever many new
ones were made, which is just when somebody has tapped something and waits for the next page.
"""

import gc
import time
import traceback

LOOK_EVERY = .25     # seconds
QUIET = .8           # seconds after the last touch
WORTH_IT = 12_000    # things made since the last time: less than one page. The more there are, the longer it takes
TOO_MUCH = 200_000   # so many cannot wait: a few pages. All at once later would take longer than anybody wants to wait


class Calm:
    def __init__(self, is_busy, clock=time.monotonic, collector=gc):
        """is_busy(): is something moving on the screen, or being worked out?"""
        self._is_busy, self._clock, self._gc = is_busy, clock, collector
        self._last, self._finger, self._jobs = clock(), False, []

    def begin(self):
        """When the first page is there. What was made until now stays for good, so it is never looked through again."""
        self._gc.collect()
        self._gc.freeze()
        self._gc.disable()

    def end(self):
        """Leave Python as it was."""
        gc.unfreeze()
        gc.enable()

    def later(self, steps):
        """Do these one after the other, each in a calm moment."""
        self._jobs.extend(steps)

    def touched(self, *_):
        self._last = self._clock()

    def down(self, *_):
        self._finger = True
        self.touched()

    def up(self, *_):
        self._finger = False
        self.touched()

    def look(self, *_):
        new = self._gc.get_count()[0]
        if new > TOO_MUCH:
            self._gc.collect()
        elif self._finger or self._clock() - self._last < QUIET or self._is_busy():
            return
        elif new > WORTH_IT:
            self._gc.collect()
        elif self._jobs:
            try:
                self._jobs.pop(0)()
            except Exception:  # nobody asked for it, so nobody needs to hear of it
                traceback.print_exc()
