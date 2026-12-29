from datetime import date, datetime, time, timedelta

import pytest

from taskmanager.when import pull_when, say_day, say_time


@pytest.mark.parametrize("text, title, day, at", [
    ("call the bank tomorrow at 3 pm", "call the bank", date(2026, 12, 29), time(15, 0)),
    ("call the bank tomorrow at three p m", "call the bank", date(2026, 12, 29), time(15, 0)),
    ("call the bank tomorrow at 3 p.m.", "call the bank", date(2026, 12, 29), time(15, 0)),
    ("call the bank tomorrow at 3:30pm", "call the bank", date(2026, 12, 29), time(15, 30)),
    ("send the report on friday at 10.30am", "send the report", date(2027, 1, 1), time(10, 30)),
    ("send the report on friday at ten thirty a m", "send the report", date(2027, 1, 1), time(10, 30)),
    ("tomorrow at 5 pm pick up the kids", "pick up the kids", date(2026, 12, 29), time(17, 0)),
    ("water plants today", "water plants", date(2026, 12, 28), None),
    ("renew passport day after tomorrow", "renew passport", date(2026, 12, 30), None),
    ("pay rent on january 5th", "pay rent", date(2027, 1, 5), None),
    ("pay rent on the 5th of january", "pay rent", date(2027, 1, 5), None),
    ("pay rent on january fifth", "pay rent", date(2027, 1, 5), None),
    ("pay rent on the twenty fifth of january", "pay rent", date(2027, 1, 25), None),
    ("stretch in 30 minutes", "stretch", date(2026, 12, 28), time(10, 30)),
    ("stretch in two hours", "stretch", date(2026, 12, 28), time(12, 0)),
    ("stretch in an hour", "stretch", date(2026, 12, 28), time(11, 0)),
    ("follow up in 3 days", "follow up", date(2026, 12, 31), None),
    ("follow up in a week", "follow up", date(2027, 1, 4), None),
    ("lunch at noon", "lunch", date(2026, 12, 28), time(12, 0)),
    ("dinner tonight", "dinner", date(2026, 12, 28), time(20, 0)),
    ("dinner tonight at 7", "dinner", date(2026, 12, 28), time(19, 0)),
    ("run tomorrow morning", "run", date(2026, 12, 29), time(9, 0)),
    ("run tomorrow at 6 in the morning", "run", date(2026, 12, 29), time(6, 0)),
    ("meet sara at 15:00", "meet sara", date(2026, 12, 28), time(15, 0)),
    ("meet sara at half past four", "meet sara", date(2026, 12, 28), time(16, 30)),
    ("meet sara at quarter to five", "meet sara", date(2026, 12, 28), time(16, 45)),
    ("meet sara at five to six", "meet sara", date(2026, 12, 28), time(17, 55)),
    ("meet sara at 20 past 4", "meet sara", date(2026, 12, 28), time(16, 20)),
    ("meet sara at five o'clock", "meet sara", date(2026, 12, 28), time(17, 0)),
])
def test_finds_the_day_and_time_and_leaves_the_title(now, text, title, day, at):
    found = pull_when(text, now)
    assert (found.rest, found.day, found.time) == (title, day, at)


def test_weekday_means_the_next_one_coming(now):
    assert pull_when("gym on monday", now).day == date(2027, 1, 4)
    assert pull_when("gym on wednesday", now).day == date(2026, 12, 30)


def test_next_weekday_means_the_one_in_next_week(now):
    assert pull_when("gym next wednesday", now).day == date(2027, 1, 6)


def test_time_already_past_today_moves_to_tomorrow(now):
    found = pull_when("take medicine at 8 am", now)
    assert (found.day, found.time) == (date(2026, 12, 29), time(8, 0))


def test_a_date_already_past_this_year_means_next_year(now):
    assert pull_when("party on march 3", now).day == date(2027, 3, 3)


@pytest.mark.parametrize("text", [
    "buy two eggs",
    "read chapter 5",
    "buy 3 lamps",
    "march in the parade",
    "fix the second door",
])
def test_ordinary_numbers_and_words_stay_in_the_title(now, text):
    found = pull_when(text, now)
    assert (found.rest, found.day, found.time) == (text, None, None)


def test_impossible_dates_and_times_are_not_invented(now):
    assert pull_when("party on february 31", now).day is None
    assert pull_when("party at 25:00", now).time is None


def test_keeps_the_capital_letters_that_were_typed(now):
    assert pull_when("Call Dr Sara Khan tomorrow", now).rest == "Call Dr Sara Khan"


def test_speaks_days_and_times_naturally(now):
    today = now.date()
    assert say_day(today, today) == "today"
    assert say_day(date(2026, 12, 29), today) == "tomorrow"
    assert say_day(date(2026, 12, 27), today) == "yesterday"
    assert say_day(date(2027, 1, 1), today) == "Friday"
    assert say_day(date(2027, 1, 20), today) == "Wednesday, January 20"
    assert say_day(date(2028, 1, 20), today) == "Thursday, January 20, 2028"
    assert say_time(time(15, 0)) == "3 PM"
    assert say_time(time(0, 5)) == "12:05 AM"


@pytest.mark.parametrize("said, rest, day, at", [
    ("go jogging at 6 in the morning", "go jogging", 1, time(6)),
    ("go jogging 6 in the morning tomorrow", "go jogging", 1, time(6)),
    ("lock the door at 10 at night", "lock the door", 0, time(22)),
    ("call mum 7:30 in the evening", "call mum", 0, time(19, 30)),
    ("call mum tonight at 8", "call mum", 0, time(20)),
    ("call mum 8 tonight", "call mum", 0, time(20)),
    ("check the oven after two hours", "check the oven", 0, time(12)),
    ("check the oven in a couple of hours", "check the oven", 0, time(12)),
    ("check the oven in an hour and a half", "check the oven", 0, time(11, 30)),
    ("check the oven in one and a half hours", "check the oven", 0, time(11, 30)),
    ("finish the report by 5", "finish the report", 0, time(17)),
    ("clean the garage this weekend", "clean the garage", 5, None),
    ("meet Rahim on 5th at 5.30 pm", "meet Rahim", 8, time(17, 30)),
    ("pay the fees at the end of the month", "pay the fees", 3, None),
    ("renew the card next month", "renew the card", 31, None),
])
def test_times_the_way_people_say_them(said, rest, day, at):
    monday = datetime(2026, 12, 28, 10, 0)
    found = pull_when(said, monday)
    assert (found.rest, found.day, found.time) == (rest, monday.date() + timedelta(days=day), at)


@pytest.mark.parametrize("said", ["buy 6 eggs", "read chapter 5", "buy 12 bananas", "room 101", "call 999", "watch the end of the film"])
def test_a_number_is_not_always_a_time(said):
    found = pull_when(said, datetime(2026, 12, 28, 10, 0))
    assert (found.rest, found.day, found.time) == (said, None, None)


@pytest.mark.parametrize("said, title, hour, minute", [
    ("send the report at ten thirty A in office", "send the report in office", 10, 30), ("call Rahim tomorrow at three P", "call Rahim", 15, 0), ("wake up at 6 a", "wake up", 6, 0)])
def test_half_heard_am_and_pm(said, title, hour, minute):
    found = pull_when(said, datetime(2026, 12, 28, 10, 0))
    assert (found.rest.lower(), found.time) == (title.lower(), time(hour, minute))


def test_a_after_a_number_can_be_just_a_word():
    assert pull_when("walk 2 a day", datetime(2026, 12, 28, 10, 0)).time is None
