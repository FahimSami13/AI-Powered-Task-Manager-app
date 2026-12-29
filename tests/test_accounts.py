"""Separate accounts by email: each person has their own tasks, settings and assistant on the same phone."""
import json

import pytest

from taskmanager.accounts import Accounts, looks_like_email
from taskmanager.assistant import Assistant
from taskmanager.store import Store


class Watch:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def watch():
    return Watch()


@pytest.fixture
def accounts(tmp_path, watch):
    return Accounts(tmp_path, watch)


def add(accounts, title):
    store = Store(accounts.database)
    store.add_task(title)
    store.close()


def titles(accounts):
    store = Store(accounts.database)
    try:
        return [x.title for x in store.tasks()]
    finally:
        store.close()


@pytest.mark.parametrize("email, fine", [("rafi@example.com", True), ("r.a+b@mail.example.co.uk", True), ("rafi", False), ("rafi@", False),
                                         ("@example.com", False), ("rafi@example", False), ("ra fi@example.com", False), ("", False)])
def test_what_counts_as_an_email(email, fine):
    assert looks_like_email(email) == fine


def test_works_without_an_account(accounts, tmp_path):
    assert accounts.email == "" and accounts.emails == []
    assert accounts.database == tmp_path / "tasks.db", "the file of older versions is still used"


def test_the_tasks_they_have_go_into_their_new_account(accounts):
    add(accounts, "Call mum")
    accounts.create("Rafi@Example.com ", "secret1")
    assert accounts.email == "rafi@example.com" and titles(accounts) == ["Call mum"]
    accounts.sign_out()
    assert accounts.email == "" and titles(accounts) == []


def test_each_account_has_its_own_tasks_and_settings(accounts):
    accounts.create("a@example.com", "secret1")
    add(accounts, "From A")
    accounts.create("b@example.com", "secret2")
    assert titles(accounts) == [], "a second account starts empty, also when the first is signed in"
    add(accounts, "From B")
    store = Store(accounts.database)
    store.set("language", "bn")
    store.close()
    accounts.sign_in("A@example.com", "secret1")
    assert titles(accounts) == ["From A"]
    store = Store(accounts.database)
    assert store.get("language") == "en"
    store.close()
    accounts.sign_in("b@example.com", "secret2")
    assert titles(accounts) == ["From B"] and accounts.emails == ["a@example.com", "b@example.com"]


def test_each_person_has_their_own_assistant(accounts, now):
    said = {}
    for who, place in (("a@example.com", "personal"), ("b@example.com", "office")):
        accounts.create(who, "secret1")
        store = Store(accounts.database)
        helper = Assistant(store, lambda: now)
        helper.hear(f"add buy milk tomorrow in {place}")
        said[who] = helper.hear("add buy eggs tomorrow").text
        store.close()
    assert "Personal" in said["a@example.com"] and "Office" in said["b@example.com"]


def test_stays_signed_in_after_a_restart(accounts, tmp_path):
    accounts.create("a@example.com", "secret1")
    again = Accounts(tmp_path)
    assert again.email == "a@example.com" and again.database == accounts.database
    accounts.sign_out()
    assert again.email == "a@example.com"
    again.load()
    assert again.email == "" and again.database == accounts.database


@pytest.mark.parametrize("email, password, why", [("rafi", "secret1", "full email"), ("a@example.com", "abc", "6 characters"),
                                                  ("taken@example.com", "secret1", "already")])
def test_what_a_new_account_needs(accounts, email, password, why):
    accounts.create("taken@example.com", "secret1")
    with pytest.raises(ValueError, match=why):
        accounts.create(email, password)
    assert accounts.emails == ["taken@example.com"]


def test_the_wrong_password_opens_nothing(accounts):
    accounts.create("a@example.com", "secret1")
    accounts.sign_out()
    with pytest.raises(ValueError, match="password"):
        accounts.sign_in("a@example.com", "Secret1")
    with pytest.raises(ValueError, match="no account"):
        accounts.sign_in("b@example.com", "secret1")
    assert accounts.email == ""


def test_guessing_is_slow(accounts, watch, tmp_path):
    accounts.create("a@example.com", "secret1")
    accounts.sign_out()
    for _ in range(5):
        with pytest.raises(ValueError, match="not right"):
            accounts.sign_in("a@example.com", "wrong!")
    with pytest.raises(ValueError, match="wait 60 seconds"):
        Accounts(tmp_path, watch).sign_in("a@example.com", "secret1")
    watch.now += 61
    accounts.load()
    accounts.sign_in("a@example.com", "secret1")
    assert accounts.email == "a@example.com"


def test_a_clock_turned_back_locks_nobody_out(accounts, watch):
    accounts.create("a@example.com", "secret1")
    for _ in range(5):
        with pytest.raises(ValueError):
            accounts.sign_in("a@example.com", "wrong!")
    watch.now -= 10 ** 6
    accounts.sign_in("a@example.com", "secret1")


def test_the_code_helps_when_the_password_is_forgotten(accounts):
    code = accounts.create("a@example.com", "secret1")
    accounts.sign_out()
    with pytest.raises(ValueError, match="code"):
        accounts.new_password("a@example.com", "AAAA-AAAA", "secret2")
    with pytest.raises(ValueError, match="6 characters"):
        accounts.new_password("a@example.com", code, "x")
    new_code = accounts.new_password("a@example.com", f" {code.lower().replace('-', ' ')} ", "secret2")
    assert accounts.email == "a@example.com" and new_code != code
    accounts.sign_out()
    with pytest.raises(ValueError):
        accounts.sign_in("a@example.com", "secret1")
    with pytest.raises(ValueError):
        accounts.new_password("a@example.com", code, "secret3")
    accounts.sign_in("a@example.com", "secret2")


def test_changing_the_password_needs_the_old_one(accounts):
    accounts.create("a@example.com", "secret1")
    with pytest.raises(ValueError):
        accounts.change_password("nope", "secret2")
    accounts.change_password("secret1", "secret2")
    accounts.sign_in("a@example.com", "secret2")


def test_a_new_code_replaces_a_lost_one(accounts):
    old = accounts.create("a@example.com", "secret1")
    with pytest.raises(ValueError):
        accounts.new_code("wrong!")
    new = accounts.new_code("secret1")
    accounts.sign_out()
    with pytest.raises(ValueError):
        accounts.new_password("a@example.com", old, "secret2")
    accounts.new_password("a@example.com", new, "secret2")


def test_deleting_an_account_takes_only_its_own_tasks(accounts):
    accounts.create("a@example.com", "secret1")
    add(accounts, "From A")
    accounts.create("b@example.com", "secret2")
    add(accounts, "From B")
    gone = accounts.database
    with pytest.raises(ValueError):
        accounts.delete("wrong!")
    assert gone.exists()
    assert accounts.delete("secret2") == gone, "to be thrown away once nobody has it open"
    assert accounts.email == "" and accounts.emails == ["a@example.com"] and titles(accounts) == []
    accounts.sign_in("a@example.com", "secret1")
    assert titles(accounts) == ["From A"]


def test_no_password_or_code_is_written_down(accounts, tmp_path):
    code = accounts.create("a@example.com", "secret1")
    text = (tmp_path / "accounts.json").read_text()
    assert "secret1" not in text and code not in text and code.replace("-", "") not in text
    assert (tmp_path / "accounts.json").stat().st_mode & 0o077 == 0
    first = json.loads(text)["people"][0]
    accounts.create("b@example.com", "secret1")
    second = json.loads((tmp_path / "accounts.json").read_text())["people"][1]
    assert first["password"] != second["password"], "the same password does not look the same"
