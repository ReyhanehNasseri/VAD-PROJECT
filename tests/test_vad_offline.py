"""T07 public CLI tests; speech fixtures are restricted to clean development audio."""

import hashlib
from importlib.util import find_spec
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

from vad_eval.evaluate import read_manifest
from vad_eval.runner import fixed_development_clip


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "silero_vad_16k_op15.onnx"
MANIFEST = ROOT / "data" / "prepared" / "manifest.json"
RATE = 16_000

# Run the same module entry point after installing a guard. Record attempts
# even if CLI code catches the exception and falls back to a local model.
OFFLINE_ENTRY = """
import runpy
import sys

attempts = []

def require_offline(event, _args):
    # Windows platform.system() uses gethostname(), a local OS query.
    if (event.startswith("socket.") and event != "socket.gethostname") or event == "urllib.Request":
        attempts.append(event)
        raise RuntimeError("Network access forbidden by offline test")

sys.addaudithook(require_offline)
try:
    runpy.run_module("vad_offline", run_name="__main__", alter_sys=True)
finally:
    if attempts:
        raise RuntimeError("Attempted Python network access: " + ", ".join(attempts))
"""

MISSING_DEPENDENCY_ENTRY = """
import runpy
import sys

class WithoutOnnxRuntime:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "onnxruntime":
            raise ModuleNotFoundError("No module named 'onnxruntime'", name=fullname)
        return None

sys.meta_path.insert(0, WithoutOnnxRuntime())
runpy.run_module("vad_offline", run_name="__main__", alter_sys=True)
"""

PARTIAL_SPEECH_ENTRY = """
import runpy
from vad_engines import silero_engine

class ForcedSpeech:
    chunk_samples = 512
    calls = 0

    def reset(self):
        self.calls = 0

    def classify(self, pcm):
        if pcm != bytes(1024):
            raise AssertionError("Silence must be passed in full padded PCM frames")
        self.calls += 1
        return True

engine = ForcedSpeech()
silero_engine.create = lambda settings: engine
runpy.run_module("vad_offline", run_name="__main__", alter_sys=True)
if engine.calls != 2:
    raise AssertionError(f"Expected both full and partial frames, got {engine.calls} calls")
"""


class OfflineCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="vad offline ")
        self.addCleanup(temp.cleanup)
        self.scratch = Path(temp.name)
        self.input = self.scratch / "input clip.wav"
        self.output = self.scratch / "speech intervals.json"

    def write_wav(self, *, frames=512, channels=1, width=2, rate=RATE):
        with wave.open(str(self.input), "wb") as wav:
            wav.setparams((channels, width, rate, 0, "NONE", "not compressed"))
            wav.writeframes(bytes(channels * width * frames))

    def cli(self, *, audio=None, model=None, entry=None, env=None, cwd=ROOT):
        invocation = ["-m", "vad_offline"] if entry is None else ["-c", entry]
        args = [str(audio if audio is not None else self.input), "--output", str(self.output)]
        if model is not None:
            args.extend(("--model", str(model)))
        child_env = dict(os.environ if env is None else env, PYTHONIOENCODING="utf-8")
        return subprocess.run(
            [sys.executable, *invocation, *args],
            cwd=cwd, env=child_env, capture_output=True, text=True, encoding="utf-8", timeout=30,
        )

    def assert_rejected(self, result, diagnostic, *, out_bytes=None):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertRegex(result.stderr.lower(), diagnostic)
        self.assertNotIn("traceback", result.stderr.lower())
        if out_bytes is None:
            self.assertFalse(self.output.exists(), "Failure left a result file")
        else:
            self.assertEqual(self.output.read_bytes(), out_bytes)

    def assert_result(self, result, samples, model):
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertIs(type(payload["schema"]), int)
        self.assertEqual(payload["schema"], 1)
        self.assertEqual(payload["engine"], "silero")
        self.assertEqual(payload["configuration_id"], "silero-threshold-035")
        self.assertEqual(payload["threshold"], 0.35)
        self.assertEqual(payload["model_sha256"], hashlib.sha256(model.read_bytes()).hexdigest())
        duration = payload["duration_seconds"]
        self.assertIn(type(duration), (int, float))
        self.assertAlmostEqual(duration, samples / RATE, delta=0.5 / RATE)

        intervals = payload["speech_intervals"]
        self.assertIsInstance(intervals, list)
        previous_end = None
        for interval in intervals:
            start, end = interval["start_seconds"], interval["end_seconds"]
            for boundary in (start, end):
                self.assertIn(type(boundary), (int, float))
                self.assertTrue(math.isfinite(boundary), interval)
            self.assertTrue(0 <= start < end <= duration, interval)
            if previous_end is not None:
                self.assertLess(previous_end, start, "Adjacent speech frames must be merged")
            previous_end = end
        return intervals

    def require_model(self):
        if not MODEL.is_file():
            self.skipTest(f"Local Silero model is not available: {MODEL.name}")

    def require_runtime(self):
        self.require_model()
        missing = [name for name in ("numpy", "onnxruntime") if find_spec(name) is None]
        if missing:
            self.skipTest("Optional runtime module(s) not installed: " + ", ".join(missing))

    def test_rejects_non_wav_input(self):
        self.input.write_bytes(b"this is not RIFF")
        self.assert_rejected(self.cli(), r"wav|riff")

    def test_rejects_truncated_pcm(self):
        self.write_wav()
        self.input.write_bytes(self.input.read_bytes()[:-2])
        self.assert_rejected(self.cli(entry=PARTIAL_SPEECH_ENTRY), r"truncat|ends before|incomplete")

    def test_rejects_unsupported_wav_format(self):
        for fmt in ({"channels": 2}, {"width": 1}, {"rate": 8_000}):
            with self.subTest(fmt=fmt):
                self.write_wav(**fmt)
                self.assert_rejected(self.cli(), r"wav|pcm|mono|16.bit|16.000|sample rate")

    def test_rejects_missing_or_corrupt_explicit_local_model(self):
        self.write_wav()
        model = self.scratch / "local model.onnx"
        # A present default model must not make an invalid explicit path succeed.
        self.assert_rejected(self.cli(model=model, entry=OFFLINE_ENTRY),
                             r"model.*(?:not found|missing|does not exist)")
        model.write_bytes(b"not an ONNX model")
        self.assert_rejected(self.cli(model=model, entry=OFFLINE_ENTRY),
                             r"mismatch|invalid|corrupt|integrity|sha.?256")

    def test_rejects_model_url_without_network_attempt(self):
        self.write_wav()
        self.assert_rejected(self.cli(model="https://example.invalid/model.onnx",
                                      entry=OFFLINE_ENTRY), r"local.*path")

    def test_reports_missing_runtime_dependency(self):
        self.require_model()
        if find_spec("numpy") is None:
            self.skipTest("NumPy is required to reach the ONNX Runtime import")
        self.write_wav()
        self.assert_rejected(self.cli(entry=MISSING_DEPENDENCY_ENTRY), r"onnxruntime")

    def test_existing_output_is_not_clobbered(self):
        self.require_runtime()
        self.write_wav()
        original = b'{"keep":"this output already exists"}\r\n'
        self.output.write_bytes(original)
        self.assert_rejected(self.cli(), r"exist|overwrit|clobber", out_bytes=original)

    def test_local_model_accepts_partial_final_frame_of_silence(self):
        self.require_runtime()
        local_model = self.scratch / "local model.onnx"
        shutil.copyfile(MODEL, local_model)
        self.write_wav(frames=513)
        intervals = self.assert_result(self.cli(model=local_model), 513, local_model)
        self.assertEqual(intervals, [])

    def test_final_speech_interval_merges_frames_and_ends_at_unpadded_eof(self):
        self.write_wav(frames=513)
        result = self.cli(entry=PARTIAL_SPEECH_ENTRY)
        self.assertEqual(result.returncode, 0, result.stderr)
        intervals = json.loads(self.output.read_text(encoding="utf-8"))["speech_intervals"]
        self.assertEqual(intervals, [{"start_seconds": 0.0, "end_seconds": 513 / RATE}])

    def test_clean_development_clip_without_python_network_or_user_cache(self):
        self.require_runtime()
        if not MANIFEST.is_file():
            self.skipTest("Frozen development manifest is not available")
        manifest, _ = read_manifest(MANIFEST)
        if not any(row["split"] == "dev" and row["condition"] == "clean"
                   for row in manifest["items"]):
            self.skipTest("No clean development clip in the frozen manifest")
        clip_id, row = fixed_development_clip(manifest)
        self.assertEqual((row["split"], row["condition"]), ("dev", "clean"))
        audio = MANIFEST.parent / row["audio"]
        if not audio.is_file():
            self.skipTest(f"Clean development WAV is not available: {clip_id}")
        self.assertEqual(hashlib.sha256(audio.read_bytes()).hexdigest(), row["audio_sha256"])

        # Resolve inherited dependency paths before changing the working directory.
        env = os.environ.copy()
        inherited_paths = env.get("PYTHONPATH", "").split(os.pathsep)
        env["PYTHONPATH"] = os.pathsep.join(
            [str(ROOT), *(str(Path(path).resolve()) for path in inherited_paths if path)]
        )
        env["PYTHONNOUSERSITE"] = "1"
        home = self.scratch / "empty home"
        home.mkdir()
        for field in ("HOME", "USERPROFILE", "XDG_CACHE_HOME", "TORCH_HOME",
                      "HF_HOME", "LOCALAPPDATA", "APPDATA"):
            env[field] = str(home)

        result = self.cli(audio=audio, entry=OFFLINE_ENTRY, env=env, cwd=self.scratch)
        intervals = self.assert_result(result, row["num_samples"], MODEL)
        self.assertTrue(intervals, "Expected speech on the reviewed clean development clip")
        self.assertLess(intervals[-1]["end_seconds"], row["num_samples"] / RATE)


if __name__ == "__main__":
    unittest.main()
