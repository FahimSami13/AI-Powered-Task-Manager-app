"""Scrolling on a phone that draws slowly."""

import os

import pytest

os.environ.setdefault("KIVY_NO_ARGS", "1")
pytest.importorskip("kivy")
from taskmanager.ui.spring import Spring  # noqa: E402


@pytest.mark.parametrize("dt", [1 / 60, .1, .7, 1.5, 4])
def test_it_comes_to_rest_however_slowly_the_phone_draws(dt):
    spring = Spring(min=0, max=0)  # all there is fits on the screen
    spring.trigger_velocity_update = lambda *_: None
    spring.value, spring.velocity = -40, 300
    for _ in range(600):
        spring.update_velocity(dt)
        assert abs(spring.value) < 400
    assert abs(spring.value) < 1
