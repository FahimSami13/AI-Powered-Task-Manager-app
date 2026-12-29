"""Separate accounts by email, for people who share a phone.

Each account has its own file of tasks, settings and what the assistant learned. Everything stays on this device:
there is no server, so no email is ever sent, and an account is not known on another phone.
The password keeps others in the house out of the app. It does not scramble the file itself; Android keeps
other apps away from that.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

from .lang import t

SHORTEST = 6             # letters in a password
TRIES, PAUSE = 5, 60     # wrong passwords in a row, and the seconds to wait after them
_ROUNDS = 200_000        # makes one try slow enough to stop a program from guessing
_LETTERS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # none that look alike


def looks_like_email(text):
    return re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", text) is not None


def _tidy(email):
    return email.strip().casefold()


def _scramble(secret, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), bytes.fromhex(salt), _ROUNDS).hex()


def _matches(secret, scrambled):
    return hmac.compare_digest(_scramble(secret, scrambled.split(":")[0]), scrambled)


def _plain_code(code):
    return re.sub(r"[^0-9A-Z]", "", code.upper())


class Accounts:
    def __init__(self, folder, clock=time.time):
        self.folder, self._clock = Path(folder), clock
        self._file = self.folder / "accounts.json"
        self.load()

    def load(self):
        """Read the file again. The home screen microphone runs beside the app and must notice a change."""
        self._all = {"now": "", "free": "tasks.db", "people": []}  # free: the tasks of nobody in particular
        if self._file.exists():
            self._all.update(json.loads(self._file.read_text("utf-8")))

    def _save(self):
        new = self._file.with_suffix(".new")
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as out:
            json.dump(self._all, out)
        new.replace(self._file)

    # ------------------------------------------------ who is using the app

    @property
    def email(self):
        """Who is signed in, or "" when the app is used without an account."""
        return self._all["now"]

    @property
    def emails(self):
        return [p["email"] for p in self._all["people"]]

    @property
    def database(self):
        """The file with the tasks of whoever is using the app."""
        return self.folder / (self._person(self.email)["file"] if self.email else self._all["free"])

    def _person(self, email):
        person = next((p for p in self._all["people"] if p["email"] == _tidy(email)), None)
        if not person:
            raise ValueError(t("There is no account with this email on this device."))
        return person

    # ------------------------------------------------ coming and going

    def create(self, email, password):
        """Make an account and sign in. Returns the code that helps if the password is forgotten."""
        email = _tidy(email)
        if not looks_like_email(email):
            raise ValueError(t("Please type your full email, like name@example.com."))
        if email in self.emails:
            raise ValueError(t("There is already an account with this email. Please sign in."))
        self._check_new(password)
        new_file = f"tasks-{secrets.token_hex(4)}.db"
        file = new_file
        if not self.email:  # what they did before they had an account is theirs
            file, self._all["free"] = self._all["free"], new_file
        person = {"email": email, "file": file, "password": _scramble(password), "wrong": 0, "since": 0}
        self._all["people"].append(person)
        self._all["now"] = email
        return self._give_code(person)

    def sign_in(self, email, password):
        person = self._person(email)
        self._try(person, password, "password", t("That password is not right."))
        self._all["now"] = person["email"]
        self._save()

    def sign_out(self):
        self._all["now"] = ""
        self._save()

    def new_password(self, email, code, password):
        """For someone who forgot theirs. Signs in, and returns a new code because the old one is used up."""
        self._check_new(password)
        person = self._person(email)
        self._try(person, _plain_code(code), "code", t("That code is not right."))
        person["password"] = _scramble(password)
        self._all["now"] = person["email"]
        return self._give_code(person)

    def change_password(self, old, new):
        person = self._person(self.email)
        self._try(person, old, "password", t("That password is not right."))
        self._check_new(new)
        person["password"] = _scramble(new)
        self._save()

    def new_code(self, password):
        """For someone who lost the paper with the old one."""
        person = self._person(self.email)
        self._try(person, password, "password", t("That password is not right."))
        return self._give_code(person)

    def delete(self, password):
        """Remove the account that is signed in. Returns its file of tasks, to throw away once the app has closed it."""
        person = self._person(self.email)
        self._try(person, password, "password", t("That password is not right."))
        file = self.database
        self._all["people"].remove(person)
        self._all["now"] = ""
        self._save()
        return file

    # ------------------------------------------------ secrets

    @staticmethod
    def _check_new(password):
        if len(password) < SHORTEST:
            raise ValueError(t("Please use at least {n} characters for the password.", n=SHORTEST))

    def _give_code(self, person):
        code = "".join(secrets.choice(_LETTERS) for _ in range(8))
        person["code"] = _scramble(code)
        self._save()
        return f"{code[:4]}-{code[4:]}"

    def _try(self, person, secret, what, sorry):
        """Compare a password or code. After a few wrong ones there is a pause."""
        waited = self._clock() - person["since"]
        if person["wrong"] >= TRIES:
            if 0 <= waited < PAUSE:
                raise ValueError(t("That was wrong too often. Please wait {n} seconds.", n=round(PAUSE - waited)))
            person["wrong"] = 0
        if _matches(secret, person[what]):
            person["wrong"] = 0
            self._save()
            return
        person["wrong"], person["since"] = person["wrong"] + 1, self._clock()
        self._save()
        raise ValueError(sorry)
