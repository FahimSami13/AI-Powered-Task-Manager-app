"""What the assistant may use outside the app: contacts, calls, the calendar, Google, Maps, other apps.

A computer can open web pages. The phone can do all of it (see phone.py).
"""

import webbrowser
from urllib.parse import quote


class Device:
    can = {"google", "maps"}

    def can_open(self):
        """Can it bring anything to the screen now?"""
        return True

    def show(self, page):
        """Open a page of the internet."""
        webbrowser.open(page)

    def google(self, query):
        self.show(f"https://www.google.com/search?q={quote(query)}")

    def map(self, place, directions=False):
        page = "dir/?api=1&destination=" if directions else "search/?api=1&query="
        self.show(f"https://www.google.com/maps/{page}{quote(place)}")

    def contacts(self, name):
        """[(name, number)] for people whose name contains these words."""
        raise NotImplementedError

    def call(self, number):
        raise NotImplementedError

    def message(self, number, text, app):
        """Open a text or WhatsApp message with the words ready. The person sends it."""
        raise NotImplementedError

    def events(self, first, last):
        """[(title, start, end)] in the phone's calendar, which includes Google Calendar."""
        raise NotImplementedError

    def add_event(self, title, start, end):
        raise NotImplementedError

    def open_app(self, name):
        """Open an app by name. Returns the name it found, or None."""
        raise NotImplementedError
