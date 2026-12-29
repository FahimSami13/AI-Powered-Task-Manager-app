"""The widget and the reminders must be in the APK's manifest, or Android does not know them."""
import re
import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ANDROID = Path(__file__).resolve().parents[1] / "android"
spec = importlib.util.spec_from_file_location("hook", ANDROID / "hook.py")
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

EMPTY = '<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application>\n</application></manifest>'
NAME = "{http://schemas.android.com/apk/res/android}name"


def test_every_part_is_added_and_has_its_java_class():
    parts = (ANDROID / "manifest_parts.xml").read_text("utf-8")
    app = ET.fromstring(hook.add_parts(EMPTY, parts)).find("application")
    names = {one.get(NAME).rsplit(".", 1)[-1] for one in app}
    assert {"MicWidget", "MicActivity", "ReminderReceiver", "SpeakService"} <= names
    assert all((ANDROID / f"src/app/mytasks/taskmanager/{name}.java").is_file() for name in names)


def test_building_twice_adds_it_once():
    once = hook.add_parts(EMPTY, "<receiver/>")
    assert hook.add_parts(once, "<receiver/>") == once


def test_a_strange_manifest_is_reported():
    with pytest.raises(ValueError):
        hook.add_parts("<manifest/>", "<receiver/>")


def test_the_helper_goes_on_when_a_window_of_the_app_is_closed():
    """Without "sticky" python-for-android ends it then, in the middle of an answer."""
    import re
    services = re.search(r"^services = (.+)$", (ANDROID.parent / "buildozer.spec").read_text("utf-8"), re.M)[1]
    assert "sticky" in services.split(":")


def test_only_what_the_app_uses_goes_into_the_apk(tmp_path, monkeypatch):
    bundle = tmp_path / "_python_bundle__arm64-v8a" / "_python_bundle"
    kept = ["site-packages/numpy/_core/numeric.pyc", "site-packages/numpy/testing/__init__.pyc", "site-packages/kivy/app.pyc", "site-packages/kivy/tests/common.pyc",
            "site-packages/certifi/cacert.pem", "modules/_ssl.cpython-314.so", "stdlib.zip"]
    gone = ["site-packages/numpy/_core/tests/test_numeric.pyc", "site-packages/numpy/tests/test_x.pyc", "site-packages/numpy/f2py/crackfortran.pyc",
            "site-packages/numpy/typing/__init__.pyc", "site-packages/numpy/__init__.pyi", "site-packages/setuptools/command/build.pyc",
            "site-packages/chardet/models/models.bin", "site-packages/650fdafa2468af73c11f__mypyc.so", "modules/_testcapi.cpython-314.so", "modules/_ctypes_test.cpython-314.so"]
    for name in kept + gone:
        (bundle / name).parent.mkdir(parents=True, exist_ok=True)
        (bundle / name).write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    hook.before_apk_build(None)
    left = {str(p.relative_to(bundle)) for p in bundle.rglob("*") if p.is_file()}
    assert left == set(kept)
    hook.before_apk_build(None)  # the next build finds the same folder again


@pytest.mark.parametrize("module, brought_by", [("bz2", "libbz2"), ("lzma", "liblzma"), ("sqlite3", "sqlite3"), ("ssl", "openssl")])
def test_python_on_the_phone_has_what_the_app_uses(module, brought_by):
    """Python for Android leaves these out unless the app asks for them. Without bz2 the app could not even open."""
    code = [path.read_text("utf-8") for path in (ANDROID.parent / "taskmanager").rglob("*.py")]
    if any(re.search(rf"^\s*(?:import|from) .*\b{module}\b|\|{module}\"", text, re.M) for text in code):
        asked = re.search(r"^requirements = (.+)$", (ANDROID.parent / "buildozer.spec").read_text("utf-8"), re.M)[1].split(",")
        assert brought_by in asked


def test_python_is_not_told_that_there_is_no_bzip2():
    """python-for-android does tell it so, and then the phone could not unpack the voice files."""
    recipe = (ANDROID / "recipes" / "libbz2" / "__init__.py").read_text("utf-8")
    assert "ac_cv_header_bzlib_h=no" in recipe and "configure_args" in recipe
