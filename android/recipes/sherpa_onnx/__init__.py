"""The ears and the Bangla voice. Their maker offers them ready-made for Android, so nothing has to be compiled."""

from pythonforandroid.recipe import PyProjectRecipe
from pythonforandroid.util import BuildInterruptingException


class SherpaOnnx(PyProjectRecipe):
    version = "2.0.4"
    url = None
    depends = ["python3", "numpy", "sherpa_onnx_core"]

    def build_arch(self, arch):
        if not self.install_prebuilt_wheel(arch):
            raise BuildInterruptingException(f"There is no {self.get_pip_name()} for {arch.arch} on pypi.org.")


recipe = SherpaOnnx()
