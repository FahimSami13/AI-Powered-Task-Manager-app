"""The phone (Java) and the computer (Python) must stop recording at the same moment. Needs a Java compiler, else it is skipped."""
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from taskmanager.voice.listener import EndOfSpeech

JAVA = Path(__file__).parents[1] / "android/src/app/mytasks/taskmanager/EndOfSpeech.java"
TRY = """package app.mytasks.taskmanager;
import java.nio.*; import java.nio.file.*;
public class Try { public static void main(String[] files) throws Exception { for (String f : files) {
    ShortBuffer all = ByteBuffer.wrap(Files.readAllBytes(Paths.get(f))).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer();
    EndOfSpeech end = new EndOfSpeech(16000); short[] block = new short[800]; int n = 0; boolean done = false;
    while (!done && all.remaining() >= 800) { all.get(block); n++; done = end.feed(block, 800); }
    System.out.println(n + " " + end.heard); } } }"""


@pytest.mark.skipif(not shutil.which("javac"), reason="no Java here")
def test_the_same_rules(tmp_path):
    dice, files, expected = np.random.default_rng(5), [], []
    for n in range(16):
        parts = [np.zeros(16000 * n // 12)]
        for _ in range(1 + n % 3):
            parts += [np.sin(np.arange(int(16000 * dice.choice([.15, 1]))) * .1) * dice.choice([.006, .02, .2]), np.zeros(int(16000 * dice.uniform(.3, 4)))]
        sound = np.concatenate([*parts, np.zeros(16000 * 17)])
        sound = np.clip((sound + dice.normal(0, dice.choice([.0003, .003, .02]), len(sound))) * 32768, -32768, 32767).astype("<i2")
        files.append(str(tmp_path / f"{n}.pcm"))
        sound.tofile(files[-1])
        end, blocks = EndOfSpeech(16000), 0
        for i in range(0, len(sound) - 799, 800):
            blocks += 1
            if end.feed(sound[i:i + 800].astype(np.float32) / 32768):
                break
        expected.append(f"{blocks} {str(end.heard).lower()}")
    (tmp_path / "Try.java").write_text(TRY)
    subprocess.run(["javac", "-d", str(tmp_path), str(JAVA), str(tmp_path / "Try.java")], check=True, capture_output=True)
    said = subprocess.run(["java", "-cp", str(tmp_path), "app.mytasks.taskmanager.Try", *files], check=True, capture_output=True, text=True)
    assert said.stdout.split("\n")[:-1] == expected and len(set(expected)) > 6
