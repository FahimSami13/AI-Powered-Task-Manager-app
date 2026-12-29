import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from taskmanager import lang
from taskmanager.store import Store


@pytest.fixture
def now():
    """Every test runs on Monday 28 December 2026 at 10:00."""
    return datetime(2026, 12, 28, 10, 0)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "test.db")
    yield s
    s.close()


@pytest.fixture(autouse=True)
def start_in_english():
    lang.use("en")
    yield
    lang.use("en")
