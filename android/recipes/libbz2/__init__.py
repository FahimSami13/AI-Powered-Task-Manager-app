"""bzip2, which unpacks Bolt's voice files.

python-for-android always tells Python that there is no bzip2, even when it has just built it. So Python would come without its bz2 module.
"""

from os.path import dirname, join

from pythonforandroid.recipe import Recipe
from pythonforandroid.recipes import libbz2 as original

_NONE = "ac_cv_header_bzlib_h=no"


class Bzip2ForPython(original.LibBz2Recipe):
    patches = [join(dirname(original.__file__), patch) for patch in original.LibBz2Recipe.patches]

    def get_library_includes(self, arch):  # asked for just before Python is set up
        python = Recipe.get_recipe("python3", self.ctx)
        python.configure_args = [one for one in python.configure_args if one != _NONE]
        return super().get_library_includes(arch)


recipe = Bzip2ForPython()
