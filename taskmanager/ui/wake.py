""""Hey Bolt": the switch in Settings, what Android has to allow for it, and the first words about it."""

from ..lang import t
from .complete import complete_card
from .kit import Button, Card, Column, Pill, Row, Text, Toggle, Wrap
from .look import look

NEEDS = {
    "microphone": ("microphone", "Allow the microphone, or I can't hear you.", "Allow the microphone"),
    "show": ("sparkle", "Let me show my window over other apps. Without it I answer only with my voice, and can't open or call anything for you.",
             "Show over other apps"),
    "awake": ("bell", "Let me stay awake. Otherwise the phone puts me to sleep after a while.", "Stay awake"),
}


def needs(app):
    """One short reason and a button for each thing that Android still has to allow."""
    return [Column(Text(t(why), 15, color=look.soft), Button(t(name), lambda what=what: app.phone.allow_for_wake(what), icon=icon, kind="quiet"), gap=7)
            for what, (icon, why, name) in NEEDS.items() if what in app.phone.missing_for_wake()]


def _switch(app, key, name, about):
    def change(on):
        app.store.set(key, on)
        app.refresh()

    return Row(Column(Text(name, 17, "SemiBold"), Text(about, 15, color=look.soft), gap=1), Toggle(app.store.get(key), change, name), gap=14)


def settings_card(app):
    card = Card(_switch(app, "wake", t("Wake up when I hear “Hey Bolt”"),
                        t("I listen for my name all the time, also when this app is closed. That sound never leaves this phone. It uses some battery.")),
                title=t("Hey Bolt"), icon="microphone")
    if app.store.get("wake"):
        for need in needs(app):
            card.add_widget(need)
        card.add_widget(_switch(app, "wake_locked", t("Also when the phone is locked"), t("Anyone near it can then ask for your tasks.")))
        card.add_widget(Text(t("Do I stop answering after some time? Then allow auto-start for Task Manager. Infinix, Tecno, Xiaomi and some other phones need that."),
                             15, color=look.soft))
        card.add_widget(Wrap(Pill(t("Open the phone's settings"), lambda: app.phone.allow_for_wake("start"), icon="gear")))
    return card


def first_card(app):
    """On the first page until they have seen it, because nobody looks for this in Settings. None after that."""
    if not app.phone or not app.store.get("wake") or app.store.get("wake_told"):
        return complete_card(app)

    def told():
        app.store.set("wake_told", True)
        app.refresh()

    open_ones = needs(app)
    now = t("One tap for each of these, and it works:") if open_ones else t("Try it now: say “Hey Bolt”.")
    return Card(Text(t("My name is Bolt. Say “Hey Bolt” at any time, also when this app is closed, and I answer."), 16),
                Text(now, 16, "SemiBold"), *open_ones, Wrap(Pill(t("Later") if open_ones else t("Okay"), told)), title=t("Hey Bolt"), icon="microphone")
