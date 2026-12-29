"""The backgrounds to choose from. Their colours are in ui/look.py, their pictures in assets/backgrounds."""

# "light" and "dark" are plain, with no picture. Each light one stands above its dark twin.
LIGHT = ("light", "marble", "mist", "silk", "sand", "lagoon", "snow", "blush")
DARK = ("dark", "onyx", "aurora", "velvet", "ember", "sea", "nebula", "bokeh")

NAMES = {"light": "Plain light", "marble": "Marble", "mist": "Misty hills", "silk": "Silk", "sand": "Desert sand",
         "lagoon": "Clear water", "snow": "Snowy peaks", "blush": "Blush",
         "dark": "Plain dark", "onyx": "Black marble", "aurora": "Northern lights", "velvet": "Velvet", "ember": "Ember",
         "sea": "Moonlit sea", "nebula": "Galaxy", "bokeh": "City lights"}


def partner(name, dark):
    """The dark twin of a light background, or the other way round."""
    if (name in DARK) == dark:
        return name
    return dict(zip(LIGHT + DARK, DARK + LIGHT))[name]
