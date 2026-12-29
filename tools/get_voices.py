"""Fetches the voice files into the folder "voice", so that they come along inside the Android app.

Run it once before building the app:  python tools/get_voices.py
Then the app hears and speaks English and Bangla from the first tap, with nothing left to download.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from taskmanager.voice.packs import BANGLA, BANGLA_VOICE, ENGLISH, INSIDE, download, megabytes  # noqa: E402

PACKS = {INSIDE / "english": ENGLISH, INSIDE / "bangla": BANGLA, INSIDE / "speaks-bangla": BANGLA_VOICE}

if __name__ == "__main__":
    print(f"Fetching up to {megabytes(PACKS.values())} MB into {INSIDE}")
    download(PACKS, lambda part: print(f"\r{part:4.0%}", end="", flush=True))
    print("\nDone.")
