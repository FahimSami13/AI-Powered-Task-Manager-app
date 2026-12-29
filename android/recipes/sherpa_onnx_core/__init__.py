"""The part of sherpa-onnx that does the calculating."""

from pathlib import Path
from tempfile import TemporaryDirectory

from pythonforandroid.logger import shprint
from pythonforandroid.recipe import PyProjectRecipe
from pythonforandroid.util import BuildInterruptingException


class SherpaOnnxCore(PyProjectRecipe):
    version = "2.0.4"
    url = None
    depends = ["python3"]

    def should_build(self, arch):
        return not self.has_libs(arch, "libonnxruntime.so")

    def build_arch(self, arch):
        """Puts libonnxruntime.so among the app's own libraries.

        The ears look for it in a folder that only another app has. Android finds it by itself among the app's libraries.
        """
        with TemporaryDirectory() as folder:
            try:
                shprint(self._host_recipe.pip, *self.get_pip_install_args(arch), "--target", folder, _env=self.get_hostrecipe_env())
            except Exception as wrong:
                raise BuildInterruptingException(f"There is no {self.get_pip_name()} for {arch.arch} on pypi.org.") from wrong
            self.install_libs(arch, str(Path(folder) / "sherpa_onnx" / "lib" / "libonnxruntime.so"))


recipe = SherpaOnnxCore()
