"""Numpy, but loaded only when there is sound to work on. On a phone that takes a while, and the helper of the home screen
microphone often gets words, not sound."""


class _Later:
    def __getattr__(self, name):
        import numpy
        return getattr(numpy, name)


np = _Later()
