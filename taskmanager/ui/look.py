"""Colours, fonts, icons and background pictures. Change the look of the whole app here."""

import re
from pathlib import Path

from kivy.core.text import LabelBase
from kivy.utils import get_color_from_hex as rgb

from ..backgrounds import DARK as DARK_ONES

ASSETS = Path(__file__).resolve().parents[2] / "assets"

_LIGHT = {
    "sky": "#0B3A42",         # words straight on the background
    "sky_soft": "#33585F",
    "page": "#FFFFFF",        # panels that cover the whole screen
    "card": "#FFFFFFF2",      # boxes that float on the background
    "card_strong": "#DFE8E6",
    "ink": "#10272C",
    "soft": "#506469",
    "line": "#D5DFDD",
    "action": "#0B4F5C",      # buttons and anything switched on
    "on_action": "#FFFFFF",
    "voice": "#FFC73D",       # yellow always means: the assistant is talking
    "on_voice": "#2A2100",
    "voice_soft": "#FFF1C9",
    "on_voice_soft": "#3A2E00",
    "late": "#B92B17",
    "shade": "#10272C99",
}
_DARK = {
    "sky": "#F6F7F8", "sky_soft": "#BCC3C8", "page": "#0D0F11", "card": "#1A1D21F2", "card_strong": "#2B3036",
    "ink": "#F1F3F4", "soft": "#A6ADB3", "line": "#333940", "action": "#8BD0DB", "on_action": "#04262C",
    "voice": "#FFC73D", "on_voice": "#2A2100", "voice_soft": "#3A3114", "on_voice_soft": "#FFE6A3",
    "late": "#FF9380", "shade": "#000000AA",
}
# What is different for each background
_OWN = {
    "light": {"plain": "#EDF1F0"},
    "marble": {"sky": "#1E1F23", "sky_soft": "#4A4C54", "action": "#7D5A1B", "page": "#FAF9F7", "card_strong": "#ECE8E0",
               "ink": "#1E1F23", "soft": "#5A5C64", "line": "#DDD9D1", "shade": "#1E1F2399"},
    "mist": {"sky": "#172A34", "sky_soft": "#32474F", "action": "#2B5A70", "page": "#F5F8F9", "card_strong": "#DFE8EC",
             "ink": "#1B2C35", "soft": "#50646E", "line": "#CFDBE0", "shade": "#1B2C3599"},
    "silk": {"sky": "#38271C", "sky_soft": "#573F2F", "action": "#825338", "page": "#FBF7F2", "card_strong": "#EFE3D6",
             "ink": "#2C211A", "soft": "#6A574A", "line": "#E4D6C8", "shade": "#2C211A99"},
    "sand": {"sky": "#3B2417", "sky_soft": "#583A27", "action": "#964F2B", "page": "#FDF8F2", "card_strong": "#F3E3D2",
             "ink": "#34231A", "soft": "#6E5646", "line": "#E9D6C2", "shade": "#34231A99"},
    "lagoon": {"sky": "#0A3138", "sky_soft": "#1F4B53", "action": "#0B6773", "page": "#F4FBFB", "card_strong": "#D6ECEC",
               "ink": "#0F2E33", "soft": "#456266", "line": "#C6DFDF", "shade": "#0F2E3399"},
    "snow": {"sky": "#20274E", "sky_soft": "#3B4370", "action": "#4653A3", "page": "#F8F8FD", "card_strong": "#E3E5F5",
             "ink": "#20264A", "soft": "#555B7F", "line": "#D4D7EB", "shade": "#20264A99"},
    "blush": {"sky": "#43222F", "sky_soft": "#623C4A", "action": "#9A4262", "page": "#FEF7F6", "card_strong": "#F6E2E2",
              "ink": "#3A2029", "soft": "#71535E", "line": "#EED6D8", "shade": "#3A202999"},
    "dark": {"plain": "#0D0F11"},
    "onyx": {"sky_soft": "#CFCABF", "action": "#E6BE6A", "on_action": "#2A1D00", "page": "#0B0C0F", "card": "#17191EF0",
             "card_strong": "#2C2E36", "ink": "#F4F1EA", "soft": "#ADABA6", "line": "#363942"},
    "aurora": {"sky_soft": "#C6DEE3", "action": "#6FE3BE", "on_action": "#04281D", "page": "#071A28", "card": "#0D2636F0",
               "card_strong": "#1A4054", "ink": "#E8F6F5", "soft": "#9DBCC4", "line": "#23485C"},
    "velvet": {"sky_soft": "#C3DED7", "action": "#7FDCC8", "on_action": "#05291F", "page": "#061C1A", "card": "#0C2A27F0",
               "card_strong": "#17453F", "ink": "#E9F6F2", "soft": "#9DC1B9", "line": "#205049"},
    "ember": {"sky_soft": "#EACFC9", "action": "#FF9C78", "on_action": "#3A1206", "page": "#1A0F18", "card": "#2A1722F0",
              "card_strong": "#4A2833", "ink": "#FBF0EC", "soft": "#C9ABAB", "line": "#50303C"},
    "sea": {"sky_soft": "#CAD9E4", "action": "#9CC7E6", "on_action": "#0A2234", "page": "#0A1A27", "card": "#122636F0",
            "card_strong": "#21405A", "ink": "#EDF3F8", "soft": "#A1B6C6", "line": "#2B4960"},
    "nebula": {"sky_soft": "#DBD1F1", "action": "#C7A6FF", "on_action": "#23104A", "page": "#100D24", "card": "#1B1638F0",
               "card_strong": "#352B62", "ink": "#F3EFFD", "soft": "#B5AAD2", "line": "#3D336B"},
    "bokeh": {"sky_soft": "#DAD3E4", "action": "#FFB98A", "on_action": "#3A1A05", "page": "#0F1024", "card": "#1A1B36F0",
              "card_strong": "#302F58", "ink": "#F5F0F4", "soft": "#B3AEC6", "line": "#3A3962"},
}


def colors(name):
    return {**(_DARK if name in DARK_ONES else _LIGHT), "plain": "#808080", **_OWN[name]}


class Look:
    """The colours in use right now: look.ink, look.page and so on."""

    def use(self, name):
        name = name if name in _OWN else "mist"  # a background from an older version of the app
        self.name, self.is_dark = name, name in DARK_ONES
        for key, value in colors(name).items():
            setattr(self, key, rgb(value))


look = Look()
look.use("mist")


def picture(name, small=False):
    """The file for a background, or None for the two plain ones."""
    path = ASSETS / "backgrounds" / ("small" if small else "") / f"{name}.jpg"
    return str(path) if path.exists() else None


ICONS = {
    "microphone": "\ue326", "calendar": "\ue10a", "tasks": "\ue186", "folder": "\ue25a", "gear": "\ue272",
    "plus": "\ue3d4", "close": "\ue4f6", "left": "\ue138", "right": "\ue13a", "up": "\ue13c", "down": "\ue136",
    "check": "\ue182", "clock": "\ue19a", "speaker": "\ue44a", "speaker-off": "\ue45a", "moon": "\ue58e",
    "sun": "\ue472", "trash": "\ue4a6", "pencil": "\ue3b4", "send": "\ue396", "bell": "\ue5e8",
    "download": "\ue20c", "stop": "\ue46c", "circle": "\ue18a", "check-circle": "\ue184", "repeat": "\ue3f6",
    "sparkle": "\ue6a2", "language": "\ue4a2", "key": "\ue2d6", "palette": "\ue6c8", "info": "\ue2ce",
    "warning": "\ue4e2", "star": "\ue46a", "image": "\ue2ca", "tag": "\ue478", "briefcase": "\ue0ee", "user": "\ue4c2",
    "house": "\ue2c2", "heart": "\ue2a8", "cart": "\ue41e", "book": "\ue0e6", "school": "\ue62c", "gym": "\ue0b6",
    "plane": "\ue5d6", "wallet": "\ue68a", "health": "\ue570", "people": "\ue4d6", "globe": "\ue288", "offline": "\ue4f2",
}
ICONS["tasks"] = "\ueadc"

# A section gets a picture from the words in its name
_SECTION_ICONS = [
    ("briefcase", "office|work|job|business|client|অফিস|কাজ|চাকরি|ব্যবসা"), ("people", "family|friend|kid|পরিবার|বন্ধু|বাচ্চা"),
    ("cart", "shop|market|grocer|buy|বাজার|কেনাকাটা|দোকান"), ("school", "school|study|class|exam|college|university|স্কুল|পড়া|পরীক্ষা|কলেজ"),
    ("gym", "gym|sport|exercise|fitness|run|জিম|ব্যায়াম|খেলা"), ("health", "health|doctor|medic|hospital|স্বাস্থ্য|ওষুধ|ডাক্তার"),
    ("wallet", "money|bill|bank|finance|tax|টাকা|বিল|ব্যাংক|হিসাব"), ("plane", "travel|trip|holiday|ভ্রমণ|ঘোরা|ছুটি"),
    ("house", "home|house|বাসা|বাড়ি|ঘর"), ("book", "read|book|বই"), ("heart", "love|charity|prayer|নামাজ|দোয়া"), ("user", "personal|self|me|ব্যক্তিগত|নিজ"),
]


def icon_for(name):
    from ..bangla import plain
    name = plain(name).casefold()
    return next((icon for icon, words in _SECTION_ICONS if re.search(rf"(?<!\S)(?:{plain(words)})", name)), "tag")


def load_fonts():
    fonts = ASSETS / "fonts"
    for name in ("Regular", "SemiBold", "ExtraBold"):  # Anek Bangla has both English and Bangla letters
        LabelBase.register(name, str(fonts / f"AnekBangla-{name}.ttf"))
    LabelBase.register("Icons", str(fonts / "Icons.ttf"))
    LabelBase.register("IconsFill", str(fonts / "Icons-Fill.ttf"))


def color_of(group):
    """A section's colour, made lighter on dark backgrounds so it can be seen."""
    color = rgb(group.color)
    return [c + (1 - c) * .35 for c in color[:3]] + [1] if look.is_dark else color
