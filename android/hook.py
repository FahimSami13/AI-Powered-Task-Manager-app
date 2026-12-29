"""Leaves out what the app never uses, and adds the widget, the talking panel and the reminders to its manifest.

python-for-android runs this just before it packs the APK (see p4a.hook in buildozer.spec).
"""

import shutil
from pathlib import Path

PARTS = Path(__file__).resolve().parent / "manifest_parts.xml"
# Tests, build tools, and guessing the letters of web pages, which "requests" brings along for nobody
UNUSED = ("site-packages/numpy/**/tests", "site-packages/numpy/f2py", "site-packages/numpy/typing", "site-packages/numpy/**/*.pyi",
          "site-packages/setuptools", "site-packages/_distutils_hack", "site-packages/distutils-precedence.pth", "site-packages/chardet",
          "site-packages/*__mypyc.so", "modules/_test*.so", "modules/_ctypes_test*.so", "modules/_xxtestfuzz*.so", "modules/xx*.so")


def before_apk_build(toolchain):
    for bundle in Path().glob("_python_bundle__*/_python_bundle"):
        for pattern in UNUSED:
            for found in list(bundle.glob(pattern)):
                if found.is_dir():
                    shutil.rmtree(found)
                else:
                    found.unlink()


def add_parts(manifest, parts):
    if parts in manifest:
        return manifest
    before, end, after = manifest.rpartition("</application>")
    if not end:
        raise ValueError("This manifest has no </application>, so the widget and reminders were not added.")
    return f"{before}{parts}\n{end}{after}"


def after_apk_build(toolchain):
    manifest = Path("src/main/AndroidManifest.xml")
    manifest.write_text(add_parts(manifest.read_text("utf-8"), PARTS.read_text("utf-8")), "utf-8")
