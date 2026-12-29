"""The spring that lists come to rest with."""

from kivy.effects.dampedscroll import DampedScrollEffect

LONGEST_STEP = 1 / 20  # seconds


class Spring(DampedScrollEffect):
    """Kivy's own spring overshoots more with every picture when a phone draws less than two in a second, until the list
    is far off the screen. This one takes small steps, however long a picture took."""

    def update_velocity(self, dt):
        super().update_velocity(min(dt, LONGEST_STEP))
