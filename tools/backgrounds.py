"""Makes the background pictures. Nothing is drawn by hand: cloth, stone, hills and water are
worked out from their shape and the way light falls on them.

    pip install numpy pillow
    python tools/backgrounds.py                     every picture, into assets/backgrounds
    python tools/backgrounds.py silk aurora         only these
    python tools/backgrounds.py silk --draft FOLDER a quick small one, somewhere else
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "assets" / "backgrounds"
WIDE, TALL = 1080, 2340


# ---------------------------------------------------------------- tools

def rgb(code):
    """A hex colour as light, so that mixing two of them looks natural."""
    return (np.array([int(code[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255) ** 2.2


def ramp(value, *stops):
    """Colours along a line: ramp(v, (0, "#000000"), (1, "#FFFFFF"))."""
    at = [a for a, _ in stops]
    colours = np.array([rgb(c) for _, c in stops])
    return np.stack([np.interp(value, at, colours[:, i]) for i in range(3)], -1).astype(np.float32)


def smooth(low, high, value):
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def blend(a, b, amount):
    return a + (b - a) * np.asarray(amount, np.float32)[..., None]


def cloudy(shape, size, rough=2.0, seed=0, stretch=1.0):
    """Natural-looking randomness, about -1 to 1. size: the biggest shapes, as a part of the width.
    rough: 1 is grainy, 3 is very soft. stretch: how much longer the shapes are up and down."""
    tall, wide = shape
    grid = [int(2 ** np.ceil(np.log2(n))) for n in (tall, wide)]
    random = np.random.default_rng(seed)
    fy = np.fft.fftfreq(grid[0])[:, None] * wide * stretch
    fx = np.fft.rfftfreq(grid[1])[None] * wide
    far = np.sqrt(fx ** 2 + fy ** 2)
    weight = 1 / (1 + (far * size) ** 2) ** ((rough + 1) / 2)
    weight[0, 0] = 0
    made = np.fft.irfft2(np.fft.rfft2(random.standard_normal(grid)) * weight, grid)
    return (made / (made.std() * 2.2)).astype(np.float32)[:tall, :wide]


def place(shape):
    """x from 0 to 1, y with the same scale, down the screen."""
    tall, wide = shape
    y, x = np.mgrid[0:tall, 0:wide].astype(np.float32)
    return x / wide, y / wide


def unit(*v):
    v = np.array(v, np.float32)
    return v / np.linalg.norm(v)


def glow(image, part=.35, size=.02):
    """Bright places spill a little light, as in a photo."""
    small = Image.fromarray((np.clip(image, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
    soft = small.filter(ImageFilter.GaussianBlur(size * image.shape[1]))
    soft = (np.asarray(soft, np.float32) / 255) ** 2.2
    return 1 - (1 - np.clip(image, 0, 1)) * (1 - soft * part)


# ---------------------------------------------------------------- cloth

def cloth(shape, dark, middle, light, shine, seed, turn=.9, folds=2.3, deep=1.0):
    x, y = place(shape)
    a = cloudy(shape, 1.1, 3.6, seed) * .3
    b = cloudy(shape, .7, 3.6, seed + 1) * .13
    along = (x + a) * np.cos(turn) + (y + b) * np.sin(turn)
    across = -(x + b) * np.sin(turn) + (y + a) * np.cos(turn)
    height = np.zeros(shape, np.float32)
    for i, (much, size) in enumerate(((1, 1), (.46, 2.1), (.2, 4.1))):
        phase = 2 * np.pi * folds * size * (along + .2 * np.sin(across * 2 * size + i * 2.1) + .1 * i)
        wave = .5 + .5 * np.sin(phase + 1.1 * np.sin(phase * .5 + i + across))
        height += much / size * wave ** 1.5 * (.7 + .3 * np.sin(across * 2.6 + i))
    dy, dx = np.gradient(height, 1 / shape[1])
    steep = .15 * deep
    normal = np.stack([-dx * steep, -dy * steep, np.ones(shape, np.float32)], -1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    sun = unit(-.5, -.6, .62)
    lit = (.5 + .5 * (normal @ sun)) ** 1.7  # light comes round the corners, so no fold goes flat
    lit = lit * (.72 + .28 * smooth(-.1, 1.1, height))
    gleam = np.clip(normal @ unit(*(sun + np.array([0, 0, 1]))), 0, 1)
    image = ramp(lit, (0, dark), (.42, middle), (.95, light))
    image += rgb(shine) * (.6 * gleam ** 34 + .25 * gleam ** 8)[..., None]
    threads = cloudy(shape, .004, 1.5, seed + 5, stretch=.12)
    return image * (1 + .012 * threads)[..., None]


def silk(shape):
    return cloth(shape, "#8F7663", "#DCCBBB", "#F4EADF", "#4A3C30", seed=4, turn=.95, folds=1.2)


def velvet(shape):
    return cloth(shape, "#010706", "#082523", "#15443E", "#306A61", seed=102, turn=.8, folds=1.4)


# ---------------------------------------------------------------- stone

def stone(shape, paper, cloud, vein, seed, gold):
    x, y = place(shape)
    bend = [cloudy(shape, .8, 2.2, seed + i) for i in range(4)]
    slant = x * .8 - y * .62
    image = blend(np.broadcast_to(rgb(paper), (*shape, 3)).copy(), rgb(cloud),
                  smooth(-.1, 1.1, bend[0] + .5 * cloudy(shape, .25, 1.7, seed + 9)))

    def lines(many, wobble, k, fine=.07):
        """How far each point is from the nearest vein."""
        field = slant * many + wobble * bend[k] + fine * cloudy(shape, .14, 1.6, seed + 20 + k) + k * .37
        dy, dx = np.gradient(field, 1 / shape[1])
        return np.abs(field - np.round(field)) / np.maximum(np.hypot(dx, dy), .35 * many)

    for many, wobble, thin, strong, k in ((1.3, .42, .055, .42, 1), (2.7, .75, .012, .6, 2), (5.2, 1.3, .004, .45, 3)):
        width = thin * (.3 + .9 * smooth(-.8, 1, cloudy(shape, .4, 2, seed + 30 + k)))
        image = blend(image, rgb(vein), strong * np.exp(-(lines(many, wobble, k) / width) ** 1.1)
                      * smooth(-.6, .7, bend[(k + 1) % 4]))
    near = lines(.95, .36, 0, .022)
    rich, width = smooth(-.75, .1, bend[2]), .0012 + .0058 * smooth(-.6, 1, cloudy(shape, .22, 1.6, seed + 40))
    leaf = np.exp(-(near / width) ** 2.4) * rich
    metal = ramp(.5 + .3 * cloudy(shape, .02, 1.2, seed + 50) + .3 * cloudy(shape, .2, 2, seed + 51),
                 (0, gold[0]), (.55, gold[1]), (1, gold[2]))
    image = blend(image, rgb(vein) * .8, .4 * np.exp(-(near / (width * 3.5)) ** 2) * rich)
    return blend(image, metal, leaf)


GOLD = ("#8A5F22", "#D3A64E", "#FBE7AE")


def marble(shape):
    return stone(shape, "#F6F4F1", "#DEDCDA", "#A9A8AA", seed=4, gold=GOLD)


def onyx(shape):
    return stone(shape, "#0A0B0E", "#1B1E25", "#48505E", seed=61, gold=GOLD)


# ---------------------------------------------------------------- land

def ground(seed, size=1024, kind="hills"):
    """Heights on a square that repeats, its slopes, and where the sun does not reach."""
    base = cloudy((size, size), .55, 1.55, seed)
    if kind == "hills":
        sharp = 1 - np.abs(cloudy((size, size), .55, 1.75, seed + 1)) * 1.6
        return (.5 * base + .5 * sharp).astype(np.float32)
    if kind == "snow":
        puffs = sum(np.sqrt(cloudy((size, size), .3 / 2 ** i, 2.8, seed + i) ** 2 + .01) / 2.3 ** i for i in range(4))
        return (.35 * cloudy((size, size), .7, 3, seed + 7) + .55 * puffs).astype(np.float32)
    x, y = np.mgrid[0:size, 0:size].astype(np.float32) / size
    warp = cloudy((size, size), .5, 3.2, seed + 2) * .13
    phase = (y * 4 + np.sin(2 * np.pi * x) * .22 + warp * 4 + cloudy((size, size), .3, 3, seed + 3) * .2) % 1
    crest = np.where(phase < .68, (phase / .68) ** 1.35, ((1 - phase) / .32) ** 1.1)  # long back, steep front
    return (crest * (.65 + .4 * cloudy((size, size), .5, 3, seed + 4)) + .2 * cloudy((size, size), .6, 3.4, seed)).astype(np.float32)


def look_up(table, x, y):
    size = table.shape[0]
    x, y = x * size, y * size
    x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - x0).astype(np.float32), (y - y0).astype(np.float32)
    a, b, c, d = (table[(x0 + i) % size, (y0 + j) % size] for i, j in ((0, 0), (1, 0), (0, 1), (1, 1)))
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def shade_of(heights, sun, tall, reach=90):
    """1 where the sun reaches the ground, 0 in shadow, with soft edges."""
    size = heights.shape[0]
    step = np.array(sun[:2]) / max(abs(sun[0]), abs(sun[1]))
    rise = sun[2] / np.hypot(*sun[:2]) * np.hypot(*step) / size / tall
    dark = np.full(heights.shape, -1.0, np.float32)
    for i in range(1, reach):
        moved = np.roll(heights, (-int(round(step[0] * i)), -int(round(step[1] * i))), (0, 1))
        dark = np.maximum(dark, moved - rise * i)
    return 1 - smooth(-.02, .05, dark - heights)


def travel(shape, heights, tall, eye, horizon, zoom, far, steps):
    """Find the ground behind each pixel. The camera is level, so a whole column of pixels looks along one
    line over the land. Returns distance (inf for sky), the place it hits, and how far up each pixel looks."""
    x, y = place(shape)
    end = shape[0] / shape[1]
    side, up = (x - .5) * zoom, (horizon * end - y) * zoom
    ahead = np.geomspace(.02, far, steps).astype(np.float32)
    forward = np.full(shape, np.inf, np.float32)
    for c in range(shape[1]):
        seen = (tall * look_up(heights, eye[0] + side[0, c] * ahead, eye[1] + ahead) - eye[2]) / ahead
        highest = np.maximum.accumulate(seen)  # nearer hills hide what is lower behind them
        at = np.searchsorted(highest, up[:, c])
        hit = np.flatnonzero(at < steps)
        k = at[hit]
        before = np.maximum(k - 1, 0)
        part = np.clip((up[hit, c] - seen[before]) / np.maximum(seen[k] - seen[before], 1e-9), 0, 1)
        forward[hit, c] = ahead[before] + (ahead[k] - ahead[before]) * part
    d = np.where(np.isfinite(forward), forward, 0)
    away = forward * np.sqrt(1 + side ** 2 + up ** 2)
    return away, eye[0] + side * d, eye[1] + d, eye[2] + up * d, up


def land(shape, heights, tall, eye, horizon, zoom, far, steps, sun):
    slope = np.gradient(np.pad(heights, 1, mode="wrap"), 1 / heights.shape[0])
    slope = [s[1:-1, 1:-1] * tall for s in slope]
    lit = shade_of(heights, sun, tall)
    away, px, py, pz, up = travel(shape, heights, tall, eye, horizon, zoom, far, steps)
    sx, sy = look_up(slope[0], px, py), look_up(slope[1], px, py)
    face = np.clip((-sx * sun[0] - sy * sun[1] + sun[2]) / np.sqrt(sx ** 2 + sy ** 2 + 1), 0, 1)
    return away, pz, np.hypot(sx, sy), face * look_up(lit, px, py), up, px, py


def mist(shape):
    tall = .3
    heights = ground(8)
    away, high, steep, lit, up, px, py = land(shape, heights, tall, (.32, .1, .46), .31, .9, 6, 5000, unit(.7, .55, .5))
    sky = ramp(up, (-.1, "#F3E6DC"), (.05, "#F1E5DD"), (.3, "#D3DADF"), (.7, "#B3C3CE"))
    rock = ramp(lit * .85 + .06, (0, "#84959C"), (.45, "#9CAAAC"), (1, "#C6C8BC"))
    away = np.where(np.isfinite(away), away, 50)
    fog = 1 - np.exp(-(away * .62) ** 1.25)
    low = np.exp(-np.clip(high / tall - .12 + .22 * cloudy(shape, .5, 2.4, 77, .4), 0, 9) * 3.6) * smooth(.1, .8, away)
    air = ramp(away, (0, "#B9C7CE"), (1.5, "#CFD7DA"), (4, "#EDE1DA"))
    image = blend(rock, air, np.clip(fog + (1 - fog) * low * .95, 0, 1))
    return np.where((away > 40)[..., None], sky, image)


def sand(shape):
    tall = .07
    heights = ground(5, kind="dunes")
    away, high, steep, lit, up, px, py = land(shape, heights, tall, (.62, .3, .17), .27, .85, 6, 5000, unit(-.75, -.35, .42))
    away = np.where(np.isfinite(away), away, 50)
    drift = look_up(cloudy((1024, 1024), .16, 2.6, 3), px, py)
    ripple = np.sin(2 * np.pi * (px * 150 + 3.2 * drift + py * 30)) * np.exp(-away * 3.4)
    tone = np.clip(lit * (1 + .13 * ripple) + .05 * ripple * (lit > .02) + .08, 0, 1)
    image = ramp(tone, (0, "#A67B63"), (.3, "#C99E7E"), (.65, "#E9C7A4"), (1, "#FBE7CE"))
    sky = ramp(up, (-.05, "#F9E8D8"), (.12, "#F4E0D4"), (.4, "#DEDADF"), (.7, "#C3CEDD"))
    image = blend(image, rgb("#F6E3D3"), 1 - np.exp(-(away * .5) ** 1.5))
    return np.where((away > 40)[..., None], sky, image)


def snow(shape):
    """Snowy peaks when the sun comes up."""
    tall = .2
    heights = ground(14, kind="snow")
    away, high, steep, lit, up, px, py = land(shape, heights, tall, (.3, .2, .3), .33, 1.0, 7, 5000, unit(.7, .5, .45))
    sky = ramp(up, (-.02, "#FBE3D0"), (.06, "#F9D9CC"), (.2, "#E6D3DE"), (.45, "#BFCBE6"), (.8, "#93B1DC"))
    x, y = place(shape)
    sky += rgb("#FFE2B8") * (.5 * np.exp(-((x - .72) ** 2 + (up / 1.0 - .03) ** 2) / .07))[..., None]
    away = np.where(np.isfinite(away), away, 50)
    soft = np.clip(.62 * lit + .55 * high / tall - .12 + .12 * cloudy(shape, .3, 2.4, 9), 0, 1)
    image = ramp(soft, (0, "#93A2CB"), (.35, "#C2C6E0"), (.65, "#EFDDE0"), (1, "#FFF4E8"))
    image = blend(image, np.clip(sky, 0, 1), 1 - np.exp(-(away * .55) ** 1.6))
    return glow(np.where((away > 40)[..., None], sky, image), .35, .02)


# ---------------------------------------------------------------- light

def soft_light(shape, base, spots, seed, bend=.32, grain=.014):
    """Big soft lights that run into each other."""
    x, y = place(shape)
    x = x + bend * cloudy(shape, .9, 3.4, seed)
    y = y + bend * cloudy(shape, .9, 3.4, seed + 1)
    image, total = np.zeros((*shape, 3), np.float32) + rgb(base) * .35, np.full(shape, .35, np.float32)
    for cx, cy, size, colour in spots:
        much = np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / size ** 2)
        image += much[..., None] * rgb(colour)
        total += much
    dust = np.random.default_rng(seed).standard_normal(shape).astype(np.float32)
    return image / total[..., None] * (1 + grain * 2 * dust)[..., None]


def blush(shape):
    return soft_light(shape, "#FBEFE8", ((.1, .15, .5, "#FBE9DD"), (.95, .3, .45, "#F2C6BB"), (.2, .85, .42, "#E8B7BC"),
                                         (.95, 1.1, .45, "#F9DEC6"), (.15, 1.55, .5, "#CDB9D8"), (.9, 1.95, .5, "#EBC3C4")), 9)


def ember(shape):
    return soft_light(shape, "#120C16", ((.2, .1, .5, "#1A1020"), (.98, .42, .33, "#A8452F"), (.55, .75, .28, "#5B1F38"),
                                         (.05, 1.1, .45, "#20122B"), (1.0, 1.4, .4, "#3A1A3A"), (.2, 1.95, .45, "#7A2F2C"),
                                         (.7, 2.1, .4, "#160E1C")), 31, grain=.03)


def stars(shape, many, seed):
    random = np.random.default_rng(seed)
    sky = np.zeros(shape, np.float32)
    ys, xs = random.integers(0, shape[0], many), random.integers(0, shape[1], many)
    np.maximum.at(sky, (ys, xs), (random.pareto(2.3, many) * .16).clip(0, 1.6).astype(np.float32))
    if shape[1] > 700:  # a star should not get smaller in a bigger picture
        for axis in (0, 1):
            sky = np.maximum(sky, .75 * np.maximum(np.roll(sky, 1, axis), np.roll(sky, -1, axis)))
    return sky


def aurora(shape):
    """Northern lights over a still lake."""
    x, y = place(shape)
    shore = .60 * shape[0] / shape[1]
    ripple = cloudy(shape, .035, 1.3, 70, stretch=.1) * np.clip((y - shore) * .05, 0, .02)
    ys = np.where(y > shore, 2 * shore - y + ripple * 2.5, y)  # below the shore, everything is upside down
    xs = x + ripple * .4
    image = ramp(ys, (0, "#040A1A"), (.9, "#081A30"), (1.35, "#0F3344"))
    def at(line, where):
        return np.interp(where * shape[1], np.arange(shape[1]), line)
    for seed, base, tall, colour, top, strong in ((3, .93, .62, "#1BB584", "#3547A8", .66), (12, .7, .5, "#1FA88D", "#7443B4", .42)):
        path = base + .2 * cloudy((1, shape[1]), .8, 2.6, seed)[0] + .12 * np.sin(np.linspace(0, 5, shape[1]) + seed)
        rays = cloudy((1, shape[1]), .05, 1.1, seed + 1)[0]
        where = np.clip(xs + .06 * cloudy(shape, .8, 3, seed + 2), 0, 1)
        ray = at(rays, where)
        over = at(path, where) - ys  # how far above the lower edge of the curtain
        fall = np.where(over > 0, np.exp(-over / (tall * np.clip(.42 + .2 * ray, .15, 1))), np.exp(np.minimum(over, 0) / .035))
        much = np.clip(strong * fall * (.62 + .5 * ray) * smooth(-1, .5, cloudy(shape, .6, 2.6, seed + 4)), 0, 1)
        low = np.exp(-np.clip(over, 0, 9) / .22)
        image += much[..., None] * (rgb(colour) * low[..., None] + .5 * rgb(top) * (1 - low)[..., None])
    image += stars(shape, 1500, 5)[..., None] * rgb("#DDE9FF") * (y < shore)[..., None]
    for seed, rise, colour in ((41, .085, "#0A2734"), (43, .045, "#051219")):
        line = rise * (.75 + .7 * cloudy((1, shape[1]), .5, 1.25, seed)[0])
        hill = smooth(-.0015, .0015, ys - (shore - at(line, np.clip(xs, 0, 1))))
        image = blend(image, rgb(colour), hill)
    lake = smooth(shore - .001, shore + .001, y)
    image = image * (1 - lake * (.34 + .3 * smooth(shore, shape[0] / shape[1], y)))[..., None]
    image += rgb("#5FA9A5") * (.12 * lake * np.exp(-np.abs(y - shore) / .012))[..., None]
    return glow(image, .3, .03)


def sea(shape):
    """Moonlight on open water."""
    x, y = place(shape)
    end, horizon, zoom, high = shape[0] / shape[1], .33, .8, .055
    size = 1024
    fx, fy = np.fft.fftfreq(size)[:, None] * size, np.fft.rfftfreq(size)[None] * size
    far = np.sqrt(fx ** 2 + fy ** 2) + 1e-6
    random = np.random.default_rng(6)
    much = np.exp(-(7 / far) ** 2) / far ** 1.95 * (.25 + (fx / far) ** 2)
    waves = np.fft.irfft2(np.fft.rfft2(random.standard_normal((size, size))) * much, (size, size))
    waves = (waves / waves.std()).astype(np.float32)
    sx, sy = np.gradient(np.pad(waves, 1, mode="wrap"), 1 / size)
    sx, sy = (.0016 * s[1:-1, 1:-1] for s in (sx, sy))
    down = np.maximum((y - horizon * end) * zoom, 1e-4)
    away = high / down
    px, py = away * 1.0, (x - .5) * zoom * away
    flat = 1 / (1 + (away * 1.1) ** 1.5)  # far waves are too small to see one by one
    a, b = look_up(sx, px + 3, py + 3) * (flat + .16), look_up(sy, px + 3, py + 3) * (flat + .16)
    view = np.stack([np.ones(shape, np.float32), (x - .5) * zoom, -down], -1)
    view /= np.linalg.norm(view, axis=-1, keepdims=True)
    normal = np.stack([-a, -b, np.ones(shape, np.float32)], -1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    toward = view - 2 * (view * normal).sum(-1, keepdims=True) * normal
    moon = unit(1, .25, .125)
    facing = np.clip(-(view * normal).sum(-1), 0, 1)
    mirror = .03 + .97 * (1 - facing) ** 5
    def heaven(rise, near):
        return ramp(rise, (0, "#27465C"), (.12, "#132D41"), (.5, "#081624"), (1, "#050D17")) + (
            rgb("#7FA6BE") * .35 * np.exp(-near * 5)[..., None])
    rise = np.abs(toward[..., 2])
    near = np.arccos(np.clip(toward @ moon, -1, 1))
    water = blend(np.broadcast_to(rgb("#04121C"), (*shape, 3)), heaven(rise, near), mirror)
    water += rgb("#F3EBD6") * (2.2 * np.exp(-(near / .085) ** 2) * np.clip(mirror * 2.4, 0, 1))[..., None]
    look = np.stack([np.ones(shape, np.float32), (x - .5) * zoom, (horizon * end - y) * zoom], -1)
    look /= np.linalg.norm(look, axis=-1, keepdims=True)
    close = np.arccos(np.clip(look @ moon, -1, 1))
    sky = heaven(np.clip(look[..., 2], 0, 1), close)
    clouds = smooth(-.1, 1.2, cloudy(shape, .7, 2.1, 40, stretch=.3)) * smooth(.62, .05, look[..., 2])
    sky = blend(sky, rgb("#2C4759") * (1 + 1.6 * np.exp(-close * 4))[..., None], clouds * .55)
    sky += stars(shape, 500, 8)[..., None] * rgb("#DDE9FF") * (1 - clouds)[..., None] * .6
    disc = smooth(.036, .033, close) * (.86 + .14 * cloudy(shape, .03, 2, 2))
    sky = blend(sky, rgb("#FFF6E0"), np.clip(disc, 0, 1))
    edge = smooth(horizon * end - .001, horizon * end + .001, y)
    return glow(blend(sky, water, edge), .45, .035)


def lagoon(shape):
    """Clear shallow water from above. The bright net is sunlight, bent by the small waves on top."""
    size = 2048 if shape[1] > 700 else 1024
    waves = cloudy((size, size), .15, 3.6, 17) + .22 * cloudy((size, size), .08, 3.6, 18)
    dy, dx = (np.gradient(np.pad(waves, 1, mode="wrap"), 1 / size)[i][1:-1, 1:-1] for i in (0, 1))
    net = np.zeros(size * size, np.float32)
    many = 9
    for i in range(many):  # many rays for each point, each sent on to where it lands
        push = .00105
        ox, oy = (i % 3) / 3, (i // 3) / 3
        gy, gx = np.mgrid[0:size, 0:size].astype(np.float32)
        lx = np.round(gx + ox - dx * push * size).astype(np.int64) % size
        ly = np.round(gy + oy - dy * push * size).astype(np.int64) % size
        net += np.bincount((ly * size + lx).ravel(), minlength=size * size)
    net = (net / many).reshape(size, size)
    net = sum(np.roll(net, (a, b), (0, 1)) for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9
    x, y = place(shape)
    light = look_up(net, y / 2.2, x / 2.2)
    depth = smooth(-1.2, 1.4, cloudy(shape, 1.1, 3, 19) + (x - .5) * .9 + (y / 2.17 - .5) * .5)
    image = ramp(depth, (0, "#E3F3EC"), (.45, "#B5E3DF"), (1, "#74C3CD"))
    image *= (.84 + .15 * np.clip(light, 0, 3) ** 1.1)[..., None]
    shine = smooth(1.0, 1.9, look_up(waves, y / 2.2, x / 2.2) + .3 * cloudy(shape, .03, 1.6, 21, .5))
    return glow(image + shine[..., None] * .12, .2, .02)


def nebula(shape):
    x, y = place(shape)
    a, b = cloudy(shape, .8, 2.4, 51), cloudy(shape, .8, 2.4, 52)
    size = 1024
    field, dust = (cloudy((size, size), .5, 1.7, s) for s in (53, 54))
    gas = look_up(field, (y + .5 * a) / 2.4, (x + .5 * b) / 2.4)
    lane = 1 - np.abs(look_up(dust, (y + .35 * b) / 2.2, (x + .4 * a) / 2.2)) * 1.5
    band = np.exp(-((x - .5 + (y - 1.05) * .42 + .22 * a) / .42) ** 2)  # it runs across the screen
    much = np.clip(band * (.55 + .75 * gas), 0, 1.4)
    image = ramp(much, (0, "#05060F"), (.3, "#151238"), (.6, "#46285F"), (.95, "#7E3D63"), (1.4, "#B9705F"))
    image += rgb("#2C62A8") * (.32 * band * smooth(-.2, 1, b))[..., None]
    image *= (1 - .78 * smooth(.45, 1, lane) * band)[..., None]
    fine = stars(shape, 2600, 9) * (.5 + band) + stars(shape, 260, 10) * 1.4
    return glow(image + fine[..., None] * rgb("#E9EEFF"), .35, .012)


def bokeh(shape):
    """A city at night, out of focus."""
    x, y = place(shape)
    image = ramp(y, (0, "#070A16"), (.9, "#121430"), (1.5, "#1A1533"), (2.2, "#0B0A18"))
    random = np.random.default_rng(12)
    colours = ["#FFB35C", "#FF8A4C", "#FFD59A", "#F2607A", "#6FA8FF", "#8C7BFF", "#FFC27A", "#4FC6D8"]
    for i in range(95):
        far = random.random()
        size = .02 + .085 * far ** 2
        cx, cy = random.uniform(-.05, 1.05), 1.02 + random.normal(0, .24) + .35 * far * random.choice([-1, 1]) * random.random()
        away = np.hypot(x - cx, y - cy)
        soft = .006 + .018 * random.random()
        disc = smooth(size + soft, size - soft, away) * (.72 + .28 * smooth(size * .55, size, away))
        image += rgb(random.choice(colours)) * (disc * random.uniform(.05, .34) * (1.15 - far * .75))[..., None]
    return glow(image, .4, .05)


PICTURES = {f.__name__: f for f in (silk, marble, mist, sand, blush, lagoon, snow,
                                    velvet, onyx, aurora, sea, ember, nebula, bokeh)}


# ---------------------------------------------------------------- saving

def save(name, folder, draft):
    grow = 1 if draft else 1.5
    shape = (780, 360) if draft else (int(TALL * grow), int(WIDE * grow))
    image = np.clip(PICTURES[name](shape), 0, 1) ** (1 / 2.2)
    noise = np.random.default_rng(1).uniform(-.5, .5, image.shape)  # so soft colours show no steps
    picture = Image.fromarray((image * 255 + noise).clip(0, 255).round().astype(np.uint8))
    folder.mkdir(parents=True, exist_ok=True)
    if draft:
        picture.save(folder / f"{name}.png")
        return
    picture = picture.resize((WIDE, TALL), Image.LANCZOS)
    picture.save(folder / f"{name}.jpg", quality=86, optimize=True)
    (folder / "small").mkdir(exist_ok=True)
    top = (TALL - WIDE * 4 // 3) // 3
    picture.crop((0, top, WIDE, top + WIDE * 4 // 3)).resize((240, 320), Image.LANCZOS).save(
        folder / "small" / f"{name}.jpg", quality=88)


if __name__ == "__main__":
    words = sys.argv[1:]
    draft = "--draft" in words
    where = Path(words.pop()) if draft else OUT
    for wanted in [w for w in words if w != "--draft"] or PICTURES:
        save(wanted, where, draft)
