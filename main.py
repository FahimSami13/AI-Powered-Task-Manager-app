"""Start the app:  python main.py"""

import os

os.environ.setdefault("KIVY_NO_ARGS", "1")

from kivy.config import Config
from kivy.utils import platform

Config.set("kivy", "exit_on_escape", "0")
if platform not in ("android", "ios"):  # on a computer, open a phone-sized window
    Config.set("graphics", "width", "412")
    Config.set("graphics", "height", "860")
    Config.set("input", "mouse", "mouse,disable_multitouch")

from taskmanager.app import TaskManagerApp

if __name__ == "__main__":
    TaskManagerApp().run()
