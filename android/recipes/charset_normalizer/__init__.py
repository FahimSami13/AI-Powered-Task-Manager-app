"""Kivy asks for it."""

from pythonforandroid.recipe import PyProjectRecipe
from pythonforandroid.util import BuildInterruptingException


class CharsetNormalizer(PyProjectRecipe):
    version = "3.5.3"
    url = None
    depends = ["python3"]

    def build_arch(self, arch):
        if not self.install_prebuilt_wheel(arch):
            raise BuildInterruptingException(f"There is no {self.get_pip_name()} for {arch.arch} on pypi.org.")


recipe = CharsetNormalizer()
