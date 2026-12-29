"""The building blocks every screen is made of."""

import re

from math import sin

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.graphics import (BoxShadow, ClearBuffers, ClearColor, Color, Ellipse, Fbo, InstructionGroup, PopMatrix, PushMatrix,
                           Rectangle, RoundedRectangle, SmoothEllipse, SmoothLine, SmoothRoundedRectangle, Translate)
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.stacklayout import StackLayout
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from ..lang import t
from .look import ICONS, icon_for, look, picture
from .spring import Spring

AT_ONCE, MORE = 12, 6  # pieces of a long page: to begin with, and each time somebody comes near its end
BEHIND_BAR = 118  # empty space at the end of a screen, so the bottom bar covers nothing
_SCRIPT = {"font_script_name": "Beng"}


def together(text):
    """Keep "3 PM" on one line."""
    return re.sub(r"(\d) (AM|PM)\b", "\\1\u00a0\\2", text)


def pad(*sizes):
    return [dp(s) for s in sizes]


# ---------------------------------------------------------------- words

class Letters(Widget):
    """Words, in the middle of the room they get. Kivy's own Label can do far more, and watches forty settings of itself for
    that. A page has a hundred of these, so it would take three times as long until the next page is there."""

    text, color, texture_size = StringProperty(""), ObjectProperty((1, 1, 1, 1)), ObjectProperty((0, 0))
    room = None, None  # how wide and tall they may become

    def __init__(self, text, font, letter_size, color=None, align="left", line_height=1.0, **kw):
        super().__init__(**kw)
        self.text, self.color = text, color or look.ink
        self._letters = letters_of(font, letter_size, align, line_height)
        with self.canvas:
            self._ink, self._shape = Color(*self.color), Rectangle(size=(0, 0))
        self._soon = Clock.create_trigger(self.texture_update, -1)
        self.bind(text=self._soon, color=self._repaint, pos=self._place, size=self._place)
        self._soon()

    def texture_update(self, *_):
        self._letters.text, self._letters.usersize = self.text, self.room
        if self.text:
            self._letters.refresh()
            self._shape.texture = self._letters.texture
        self._shape.size = self.texture_size = tuple(self._letters.texture.size) if self.text else (0, 0)
        self._place()

    def _place(self, *_):
        wide, tall = self.texture_size
        # not center_x: that one follows only after everybody has heard of the new place
        self._shape.pos = int(self.x + (self.width - wide) / 2), int(self.y + (self.height - tall) / 2)

    def _repaint(self, *_):
        self._ink.rgba = self.color


def letters_of(font, size, align="left", line_height=1.0, text=""):
    """What draws words on a picture. It joins Bangla letters the right way, and leaves English as it is."""
    return CoreLabel(text=text, font_name=font, font_size=sp(size), halign=align, valign="bottom", line_height=line_height, **_SCRIPT)


class Text(Letters):
    """Words that wrap to the width they are given and are as tall as they need to be."""

    def __init__(self, text, size=16, weight="Regular", color=None, align="left", line_height=.84, **kw):
        # the letters leave plenty of room of their own
        super().__init__(together(text), weight, size, color, align, line_height, size_hint_y=None, height=0, **kw)
        self.bind(width=self._wrap, texture_size=self._fit)

    def _wrap(self, *_):
        self.room = self.width, None
        self._soon()

    def _fit(self, *_):
        self.height = self.texture_size[1]


class Word(Letters):
    """Words on one line, exactly as wide as they are. For buttons and labels."""

    def __init__(self, text, size=16, weight="SemiBold", color=None, **kw):
        super().__init__(text, weight, size, color, size_hint=(None, None), **kw)
        self.bind(texture_size=self.setter("size"))


class Icon(Letters):
    def __init__(self, name, size=24, color=None, fill=False, height=None, **kw):
        super().__init__(ICONS[name], "IconsFill" if fill else "Icons", size, color,
                         size_hint=(None, None), size=(dp(size), dp(height or size)), **kw)


# ---------------------------------------------------------------- boxes

class Paint:
    """Gives a widget a coloured, rounded background."""

    def paint(self, color=None, radius=0, outline=None, shadow=False):
        self._corner = radius
        self._fill_color = Color(*(color or (0, 0, 0, 0)))
        # Kivy draws the soft edge of a see-through shape outside a scrolling list, so those get a plain edge
        self._fill = SmoothRoundedRectangle() if self._fill_color.a == 1 else RoundedRectangle(segments=24)
        self._line_color = Color(*(outline or (0, 0, 0, 0)))
        self._line = SmoothLine(width=dp(1.1))
        behind = InstructionGroup()
        self._shadow = None
        if shadow:
            self._shadow = BoxShadow(offset=(0, -dp(3)), blur_radius=dp(22), border_radius=[dp(radius)] * 4)
            behind.add(Color(0, 0, 0, .3))
            behind.add(self._shadow)
        for part in (self._fill_color, self._fill, self._line_color, self._line):
            behind.add(part)
        self.canvas.before.insert(0, behind)  # first, so it never changes the colour of the words
        self.bind(pos=self._place, size=self._place)
        self._place()

    def repaint(self, color):
        self._fill_color.rgba = color

    def _place(self, *_):
        corners = self._corner if isinstance(self._corner, (list, tuple)) else [self._corner] * 4
        self._fill.pos, self._fill.size = self.pos, self.size
        self._fill.radius = [(dp(c), dp(c)) for c in corners]
        if self._shadow:
            self._shadow.pos, self._shadow.size = self.pos, self.size
        if self._line_color.a:
            self._line.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(corners[0]))


class Column(Paint, BoxLayout):
    """Things on top of each other. As tall as what is inside."""

    def __init__(self, *children, gap=0, padding=0, color=None, radius=0, outline=None, **kw):
        super().__init__(orientation="vertical", spacing=dp(gap), size_hint_y=None,
                         padding=pad(*padding) if isinstance(padding, tuple) else dp(padding), **kw)
        self.bind(minimum_height=self.setter("height"))
        if color or outline:
            self.paint(color, radius, outline)
        for child in children:
            self.add_widget(child)


class Row(Paint, BoxLayout):
    """Things side by side, centred on each other."""

    def __init__(self, *children, gap=8, padding=0, color=None, radius=0, outline=None, **kw):
        kw.setdefault("size_hint_y", None)
        self._fixed = "height" in kw
        super().__init__(spacing=dp(gap), padding=pad(*padding) if isinstance(padding, tuple) else dp(padding), **kw)
        if not self._fixed:
            self.bind(minimum_height=self.setter("height"))
        if self.size_hint_x is None and "width" not in kw:
            self.bind(minimum_width=self.setter("width"))
        if color or outline:
            self.paint(color, radius, outline)
        for child in children:
            self.add_widget(child)

    def add_widget(self, widget, *args, **kw):
        if widget.size_hint_y is None:
            widget.pos_hint = {"center_y": .5}
        super().add_widget(widget, *args, **kw)


class Wrap(StackLayout):
    """Side by side, starting a new line when there is no more room."""

    def __init__(self, *children, gap=6, **kw):
        super().__init__(spacing=dp(gap), size_hint_y=None, **kw)
        self.bind(minimum_height=self.setter("height"))
        for child in children:
            self.add_widget(child)


def centred(widget):
    box = AnchorLayout(size_hint_y=None, height=widget.height)
    box.add_widget(widget)
    return box


def Space(height):
    return Widget(size_hint_y=None, height=dp(height))


def Line():
    line = Column(color=look.line)
    line.unbind(minimum_height=line.setter("height"))
    line.height = dp(1)
    return line


class Scroll(ScrollView):
    """rest: goes on filling the content, one piece for each next(). It is only asked for as much as can soon be seen."""

    def __init__(self, content, rest=(), at_once=0, **kw):
        super().__init__(do_scroll_x=False, effect_cls=Spring, bar_width=dp(3), bar_color=look.line, bar_inactive_color=(0, 0, 0, 0),
                         scroll_type=["bars", "content"], **kw)
        self._rest, self.made, self._was = iter(rest), 0, 0
        self._make(max(AT_ONCE, at_once))
        self.add_widget(content)
        if self._rest:
            further = Clock.create_trigger(self.look_further)
            self.bind(scroll_y=further, height=further)
            content.bind(height=self._keep_place)
            content.fbind("height", further)

    def _make(self, many):
        for _ in range(many):
            if next(self._rest, self) is self:
                self._rest = None
                return
            self.made += 1

    def look_further(self, *_):
        """Is the end of what is made coming near?"""
        content = self.children[0]
        if self._rest and (content.height - self.height) * self.scroll_y < self.height * 1.5:
            self._make(MORE)

    def _keep_place(self, content, height):
        """It has become longer below, so what is on the screen must not move."""
        before, now, self._was = self._was - self.height, height - self.height, height
        if before > 0 and now > 0:
            self.scroll_y = 1 - (1 - self.scroll_y) * before / now
            self._update_effect_y_bounds()


# ---------------------------------------------------------------- things to tap

class _Pressable(ButtonBehavior):
    label = ""  # what this button does, in words

    def on_state(self, _, state):
        self.opacity = .6 if state == "down" else 1


class TapRow(_Pressable, Row):
    def __init__(self, *children, on_tap=None, label="", **kw):
        super().__init__(**kw)
        self.label = label
        for child in children:
            self.add_widget(child)
        if on_tap:
            self.bind(on_release=lambda *_: on_tap())


class TapColumn(_Pressable, Column):
    def __init__(self, *children, on_tap=None, label="", **kw):
        super().__init__(**kw)
        self.label = label
        for child in children:
            self.add_widget(child)
        if on_tap:
            self.bind(on_release=lambda *_: on_tap())


class IconButton(_Pressable, Paint, FloatLayout):
    def __init__(self, icon, on_tap, label, size=44, icon_size=24, color=None, back=None, fill=False, shadow=False, **kw):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)), **kw)
        self.label = label
        if back:
            self.paint(back, size / 2, shadow=shadow)
        self.icon = Icon(icon, icon_size, color, fill, pos_hint={"center_x": .5, "center_y": .5})
        self.add_widget(self.icon)
        self.bind(on_release=lambda *_: on_tap())


def Button(text, on_tap, icon=None, kind="main", wide=True):
    """kind: main (filled), quiet (soft), danger (red words) or delete (filled red)."""
    back, ink = {"main": (look.action, look.on_action), "quiet": (look.card_strong, look.ink),
                 "danger": (None, look.late), "delete": (look.late, look.page), "voice": (look.voice, look.on_voice)}[kind]
    inside = Row(*([Icon(icon, 20, ink)] if icon else []), Word(text, 16, "SemiBold", ink),
                 size_hint=(None, None), pos_hint={"center_x": .5})
    holder = FloatLayout()
    inside.pos_hint = {"center_x": .5, "center_y": .5}
    holder.add_widget(inside)
    button = TapRow(holder, on_tap=on_tap, label=text, height=dp(50), color=back, radius=14,
                    **({} if wide else {"size_hint": (None, None)}))
    return button


def Pill(text, on_tap, chosen=False, icon=None, tint=None, label="", back=None):
    """A small rounded choice. Chosen ones are filled in."""
    ink = look.on_action if chosen else look.ink
    parts = []
    if icon:
        parts.append(Icon(icon, 19, ink if chosen else tint or ink, fill=bool(tint)))
    if text:
        parts.append(Word(text, 15, "SemiBold", ink))
    pill = TapRow(*parts, on_tap=on_tap, label=label or text, gap=7, padding=(13, 0), size_hint=(None, None),
                  height=dp(42), color=look.action if chosen else back or look.card_strong, radius=21)
    pill.chosen = chosen
    return pill


class Dot(Widget):
    def __init__(self, color, size=10, **kw):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)), **kw)
        with self.canvas:
            Color(*color)
            shape = SmoothEllipse(pos=self.pos, size=self.size)
        self.bind(pos=lambda _, p: setattr(shape, "pos", p))


class Check(_Pressable, Widget):
    """The round tick box beside a task."""

    done = BooleanProperty(False)

    def __init__(self, color, done, on_tap, label, **kw):
        super().__init__(size_hint=(None, None), size=(dp(44), dp(44)), **kw)
        self.label, self.tint, self.done = label, color, done
        self.bind(pos=self._draw, done=self._draw, on_release=lambda *_: on_tap(self))
        self._draw()

    def _draw(self, *_):
        self.canvas.clear()
        x, y = self.center_x, self.center_y
        r = dp(12)
        with self.canvas:
            Color(*self.tint)
            if self.done:
                SmoothEllipse(pos=(x - r, y - r), size=(r * 2, r * 2))
                Color(*look.page)
                SmoothLine(points=[x - dp(5), y, x - dp(1.5), y - dp(4), x + dp(5.5), y + dp(4.5)], width=dp(1.4))
            else:
                SmoothLine(circle=(x, y, r), width=dp(1.4))


class Toggle(_Pressable, Widget):
    on = BooleanProperty(False)

    def __init__(self, on, on_change, label, **kw):
        super().__init__(size_hint=(None, None), size=(dp(52), dp(44)), **kw)
        self.label, self.on, self._slide = label, on, float(on)
        self.bind(pos=self._draw, on_release=lambda *_: self._flip(on_change))
        self._draw()

    def _flip(self, on_change):
        self.on = not self.on
        self._slide = float(self.on)
        self._draw()
        on_change(self.on)

    def _draw(self, *_):
        self.canvas.clear()
        w, h = dp(52), dp(30)
        y = self.center_y - h / 2
        with self.canvas:
            Color(*(look.action if self.on else look.line))
            SmoothRoundedRectangle(pos=(self.x, y), size=(w, h), radius=[(h / 2, h / 2)] * 4)
            Color(*(look.on_action if self.on else look.soft))
            d = h - dp(8)
            SmoothEllipse(pos=(self.x + dp(4) + self._slide * (w - h), y + dp(4)), size=(d, d))


class Bar(Widget):
    """A progress bar. part is 0 to 1."""

    def __init__(self, part, color, height=8):
        super().__init__(size_hint_y=None, height=dp(height))
        self.part, self.tint = part, color
        self.bind(pos=self.draw, size=self.draw)

    def draw(self, *_):
        self.canvas.clear()
        r = self.height / 2
        with self.canvas:
            Color(*look.card_strong)
            SmoothRoundedRectangle(pos=self.pos, size=self.size, radius=[(r, r)] * 4)
            if self.part > 0:
                Color(*self.tint)
                SmoothRoundedRectangle(pos=self.pos, size=(max(self.height, self.width * self.part), self.height),
                                       radius=[(r, r)] * 4)


# ---------------------------------------------------------------- typing

class Field(Paint, TextInput):
    def __init__(self, text="", hint="", size=17, lines=1, on_enter=None, **kw):
        super().__init__(text=text, hint_text=hint, multiline=lines > 1, font_name="Regular", font_size=sp(size),
                         background_color=(0, 0, 0, 0), foreground_color=look.ink, hint_text_color=look.soft,
                         cursor_color=look.action, cursor_width=dp(2), write_tab=False,
                         selection_color=look.action[:3] + [.3],
                         size_hint_y=None, **kw)
        self.rows_shown = lines
        self.bind(line_height=self._fit)
        self._fit()
        self.paint(look.card_strong, 14)
        if on_enter:
            self.bind(on_text_validate=lambda *_: on_enter())

    def _fit(self, *_):
        """The letters of this font sit low in their line, so there is less room above than below."""
        above = (dp(50) - self.line_height) / 2
        self.padding = (dp(16), above, dp(16), above)
        self.height = dp(50) + (self.rows_shown - 1) * self.line_height

    def _get_line_options(self):
        return {**super()._get_line_options(), **_SCRIPT}


# ---------------------------------------------------------------- whole-screen parts

def Header(title, *under, before=None, after=None):
    """The name of a screen, straight on the background."""
    top = Row(*([before] if before else []), Text(title, 29, "ExtraBold", look.sky), *([after] if after else []), gap=6)
    return Column(top, *under, gap=12, padding=(10 if before else 20, 28, 12, 14))


def Heading(text, color=None):
    return Text(text, 15, "SemiBold", color or look.soft)


def SkyHeading(text, late=False):
    """The name of a group of tasks, on a little label so it can be read on any picture."""
    ink = look.page if late else look.ink
    return Row(Row(Word(text, 15, "ExtraBold", ink), gap=0, padding=(12, 5, 12, 4), color=look.late if late else look.card, radius=14,
                   size_hint=(None, None)), Widget(), gap=0)


def Card(*parts, title="", icon=None, gap=12, padding=(16, 16, 16, 16), **kw):
    """A box that floats on the background."""
    head = [Row(Badge(icon, look.action), Text(title, 19, "ExtraBold"), gap=12)] if title else []
    return Column(*head, *parts, gap=gap, padding=padding, color=look.card, radius=20, **kw)


class Badge(Paint, FloatLayout):
    """An icon on a soft square of its own colour."""

    def __init__(self, icon, tint, size=40):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)))
        part = .24 if look.is_dark else .15
        self.paint([a * part + b * (1 - part) for a, b in zip(tint[:3], look.card)] + [1], size * .3)
        self.add_widget(Icon(icon, size * .55, tint, fill=True, pos_hint={"center_x": .5, "center_y": .5}))


def section_badge(section, tint, size=40):
    return Badge(icon_for(section.name), tint, size)


class Ring(FloatLayout):
    """How much is done, as a circle that closes. part is 0 to 1."""

    def __init__(self, part, words, tint, back, ink, size=72, thick=6, word_size=17, middle=None):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)))
        self.part, self.tint, self.back, self.thick, self.middle = part, tint, back, dp(thick) / 2, middle
        self.add_widget(Icon("check", size * .4, ink, fill=True, pos_hint={"center_x": .5, "center_y": .5}) if words is None
                        else Word(words, word_size, "ExtraBold", ink, pos_hint={"center_x": .5, "center_y": .5}))
        self.bind(pos=self._draw, size=self._draw)
        self._draw()

    def _draw(self, *_):
        self.canvas.before.clear()
        r = self.width / 2 - self.thick
        x, y = self.center
        with self.canvas.before:
            if self.middle:
                Color(*self.middle)
                Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r), segments=90)
            Color(*self.back)
            SmoothLine(circle=(x, y, r), width=self.thick)
            if self.part > 0:
                Color(*self.tint)
                SmoothLine(circle=(x, y, r, 0, 360 * min(self.part, 1)), width=self.thick, cap="round")


class Backdrop(Widget):
    """The picture behind everything. Fills the screen, keeping its shape and its top edge."""

    _file, _texture = None, None  # only the picture in use is kept

    def __init__(self):
        super().__init__()
        self.bind(pos=self.draw, size=self.draw)

    def draw(self, *_):
        file = picture(look.name)
        if file != Backdrop._file:
            Backdrop._file, Backdrop._texture = file, CoreImage(file).texture if file else None
        self.canvas.clear()
        with self.canvas:
            if not file:
                Color(*look.plain)
                Rectangle(pos=self.pos, size=self.size)
                return
            Color(1, 1, 1, 1)
            wide, tall = _cover(self.size, Backdrop._texture.size)
            left = (1 - wide) / 2
            Rectangle(pos=self.pos, size=self.size, texture=Backdrop._texture,
                      tex_coords=(left, tall, left + wide, tall, left + wide, 0, left, 0))


def _cover(box, image):
    """How much of the picture's width and height shows when it fills the box."""
    scale = max(box[0] / image[0], box[1] / image[1]) or 1
    return box[0] / (image[0] * scale), box[1] / (image[1] * scale)


class BackgroundChoice(_Pressable, FloatLayout):
    """A small picture of a background, to tap in Settings."""

    def __init__(self, name, title, chosen, on_tap, plain):
        super().__init__(size_hint_y=None, height=dp(128))
        self.label, self.chosen = title, chosen
        file = picture(name, small=True)
        with self.canvas:
            Color(*((1, 1, 1, 1) if file else plain))
            self._image = RoundedRectangle(radius=[dp(16)] * 4, **({"source": file} if file else {}))
            Color(*(look.action if chosen else look.line))
            self._edge = SmoothLine(width=dp(2.2 if chosen else .8))
        self.word = Text(title, 12, "SemiBold", look.action if chosen else look.ink, "center")
        self.add_widget(self.word)
        self.word.bind(height=self._place)
        if chosen:
            self.add_widget(IconButton("check", on_tap, title, size=24, icon_size=16, color=look.on_action,
                                       back=look.action, pos_hint={"right": .92, "top": .95}))
        self.bind(pos=self._place, size=self._place, on_release=lambda *_: on_tap())
        self._place()

    def _place(self, *_):
        under = dp(34)  # room for the name, on one line or two
        x, y, w, h = self.x, self.y + under, self.width, self.height - under
        self._image.pos, self._image.size = (x, y), (w, h)
        self._edge.rounded_rectangle = (x, y, w, h, dp(16))
        self.word.top = y - self.y - dp(5)
        self.word.pos = (self.x, y - dp(4) - self.word.height)


class Orb(FloatLayout):
    """The assistant. Breathes while it waits, grows with your voice, and swirls while it thinks."""

    def __init__(self, size=132, icon="microphone"):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)))
        self.level, self.state, self._shown, self._time = 0.0, "", 0.0, 0.0
        self.icon = Icon(icon, size * .27, look.on_voice, fill=True, pos_hint={"center_x": .5, "center_y": .5})
        self.add_widget(self.icon)
        self._timer = Clock.schedule_interval(self._move, 1 / 30)
        self.bind(pos=self.draw)
        self.draw()

    def _move(self, seconds):
        if not self.get_root_window():  # it is gone, or something around it is
            self._timer.cancel()
            return
        self._time += seconds
        self._shown += (self.level - self._shown) * min(1, seconds * 12)
        self.draw()

    def draw(self, *_):
        self.canvas.before.clear()
        x, y = self.center
        core = self.width * .29
        breath = .5 + .5 * sin(self._time * 2.2)
        with self.canvas.before:
            for n, strength in ((3, .14), (2, .24), (1, .4)):
                spread = n * (self.width * .035 + self.width * .03 * breath * (self.state != "listening")
                              + self.width * .075 * self._shown)
                r = min(core + spread, self.width * .5)
                Color(*look.voice[:3], strength)
                SmoothEllipse(pos=(x - r, y - r), size=(r * 2, r * 2))
            Color(*look.voice)
            SmoothEllipse(pos=(x - core, y - core), size=(core * 2, core * 2))
            if self.state == "thinking":
                turn = self._time * 260
                Color(*look.ink[:3], .85)
                SmoothLine(circle=(x, y, core + self.width * .07, turn, turn + 95), width=dp(2.4), cap="round")


def soon(do):
    """Do this when what was just made has been laid out and drawn once. Moving things before that would skip and jump."""
    Clock.schedule_once(lambda _: Clock.schedule_once(lambda _: do(), 0), 0)


class Moved(Widget):
    """Mix in for a widget that can be drawn a little beside its place, without laying anything out again."""

    shift_x, shift_y = NumericProperty(0), NumericProperty(0)

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            PushMatrix()
            moved = Translate(0, 0, 0)
        with self.canvas.after:
            PopMatrix()
        self.bind(shift_x=lambda _, x: setattr(moved, "x", x), shift_y=lambda _, y: setattr(moved, "y", y))


class Page(Moved, BoxLayout):
    """What a screen shows between the background and the bottom bar."""


class Stage(FloatLayout):
    """Never shows a hard cut: when something changes, a picture of the old look fades away over the new one."""

    def __init__(self, *layers):
        super().__init__()
        self._old = None  # the picture, while there is one
        for layer in layers:
            self.add_widget(layer)

    @property
    def is_changing(self):
        return self._old is not None

    def change(self, do, page=None, slide=0):
        """Call do(), which changes what is on this stage. With slide, the page also moves in from the left (-1) or right (1)."""
        if self.get_root_window() and not (self._old and self._old.waiting):  # a waiting picture is still the right one
            old = _Picture(self)
            if self._old:
                self._throw_away(self._old)
            self._old = old
            self.add_widget(old)
            soon(lambda: self._reveal(old, page))
        do()
        if page and self._old:
            Animation.cancel_all(page, "shift_x")
            page.shift_x = slide * dp(36)

    def _reveal(self, old, page):
        old.waiting = False
        if page:
            Animation(shift_x=0, d=.3, t="out_cubic").start(page)
        fade = Animation(opacity=0, d=.24, t="in_out_sine")
        fade.bind(on_complete=lambda *_: self._gone(old))
        fade.start(old)

    def _gone(self, old):
        if self._old is old:
            self._old = None
            self._throw_away(old)

    def _throw_away(self, old):
        self.remove_widget(old)
        old.let_go()


class _Picture(Widget):
    """How a widget looks right now. Touches go through it."""

    waiting = True

    def __init__(self, of):
        super().__init__(pos=of.pos)
        size = max(1, int(of.width)), max(1, int(of.height))
        fbo = Fbo(size=size, with_stencilbuffer=True)
        with fbo:
            ClearColor(0, 0, 0, 0)
            ClearBuffers()
            Translate(-of.x, -of.y, 0)
        holder = of.parent.canvas
        place = holder.indexof(of.canvas)
        holder.remove(of.canvas)
        fbo.add(of.canvas)
        fbo.draw()
        fbo.remove(of.canvas)
        holder.insert(place, of.canvas)
        with self.canvas:
            Color(1, 1, 1, 1)
            shown = self._shown = Rectangle(pos=self.pos, size=size, texture=fbo.texture)
        self.bind(pos=lambda _, pos: setattr(shown, "pos", pos))

    def let_go(self):
        """It is as big as the screen, so do not wait until Python finds out that nobody needs it."""
        self.canvas.clear()
        self._shown.texture = None


class Sheet(FloatLayout):
    """A panel that slides up over the screen. Touches never reach what is behind it."""

    def __init__(self, content, on_close, height=1.0):
        super().__init__()
        self.on_close = on_close
        back = _Shade(on_close)
        self.add_widget(back)
        self.content, self.leaving = content, False
        self.stage = Stage(_Panel(content, 0 if height == 1 else 24))
        self.panel = Page(orientation="vertical", size_hint=(1, height), pos_hint={})
        self.panel.add_widget(self.stage)
        self.add_widget(self.panel)
        self.bind(pos=self._place, size=self._place)

    def _place(self, *_):
        self.panel.pos = self.pos

    def slide_in(self):
        self.opacity = .01  # not 0, so that it is drawn once, unseen, before it moves
        self.panel.shift_y = -self.panel.height * .3

        def move():
            if not self.leaving:
                Animation(opacity=1, d=.2, t="out_sine").start(self)
                Animation(shift_y=0, d=.3, t="out_cubic").start(self.panel)

        soon(move)

    def slide_out(self):
        """Move away, then disappear. Until then, touches go to what is behind it."""
        self.leaving = True
        for part in self.walk(restrict=True):
            if isinstance(part, Field):
                part.focus = False
        Animation.cancel_all(self)
        Animation.cancel_all(self.panel)

        def move():
            Animation(shift_y=-self.panel.height * .3, d=.24, t="in_cubic").start(self.panel)
            fade = Animation(opacity=0, d=.24, t="in_sine")
            fade.bind(on_complete=lambda *_: self.parent and self.parent.remove_widget(self))
            fade.start(self)

        soon(move)

    def on_touch_down(self, touch):
        if self.leaving:
            return False
        super().on_touch_down(touch)
        return True

    def on_touch_move(self, touch):
        if self.leaving:
            return False
        super().on_touch_move(touch)
        return True


class _Shade(ButtonBehavior, Paint, Widget):
    def __init__(self, on_tap):
        super().__init__()
        self.label = t("Close")
        self.paint(look.shade)
        self.bind(on_release=lambda *_: on_tap())


class _Panel(Paint, BoxLayout):
    def __init__(self, content, radius):
        super().__init__(orientation="vertical")
        self.paint(look.page, [radius, radius, 0, 0])
        self.add_widget(content)

    def on_touch_down(self, touch):
        inside = self.collide_point(*touch.pos)
        return super().on_touch_down(touch) or inside
