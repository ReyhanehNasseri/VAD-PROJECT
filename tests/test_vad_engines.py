"""T05 adapter smoke tests; only the clean development clip may be read."""

import hashlib
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest

from vad_eval.evaluate import evaluate_clip, read_manifest
from vad_eval.runner import fixed_development_clip, load_audio, process


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "silero_vad_16k_op15.onnx"
MANIFEST = ROOT / "data" / "prepared" / "manifest.json"


class EngineSmoke(unittest.TestCase):
    def require_modules(self, *names):
        missing = [name for name in names if find_spec(name) is None]
        if missing:
            self.skipTest("Optional runtime module(s) not installed: " + ", ".join(missing))

    def check_frame_contract(self, engine, chunk_samples):
        self.assertEqual(engine.chunk_samples, chunk_samples)
        threads = engine.metadata()["threads"]
        self.assertIs(type(threads), int)
        self.assertEqual(threads, 1)

        size = 2 * chunk_samples
        silence = bytes(size)
        first = engine.classify(silence)
        self.assertIs(first, False)
        self.assertIs(engine.classify(silence), False)

        # Advance the stream with nonzero PCM before checking the reset probe.
        history = b"\x00\x40\x00\xc0" * (chunk_samples // 2)
        for _ in range(8):
            self.assertIs(type(engine.classify(history)), bool)
        engine.reset()
        self.assertIs(engine.classify(silence), first)

        for length in (0, size - 2, size - 1, size + 1, size + 2, 2 * size):
            with self.subTest(length=length), self.assertRaises(ValueError):
                engine.classify(bytes(length))

    def check_clean_dev_clip(self, engine):
        if not MANIFEST.is_file():
            self.skipTest("Frozen development manifest is not available")
        manifest, _ = read_manifest(MANIFEST)
        if not any(row["split"] == "dev" and row["condition"] == "clean"
                   for row in manifest["items"]):
            self.skipTest("No clean development clip in the frozen manifest")
        clip_id, row = fixed_development_clip(manifest)
        self.assertEqual((row["split"], row["condition"]), ("dev", "clean"))
        if not (MANIFEST.parent / row["audio"]).is_file():
            self.skipTest(f"Clean development WAV is not available: {clip_id}")
        pcm = load_audio(MANIFEST, {clip_id: row})[clip_id]
        chunks = process(engine, pcm, capture=True)
        total = row["num_samples"]
        expected_ends = list(range(engine.chunk_samples, total, engine.chunk_samples)) + [total]
        self.assertEqual([chunk["end_sample"] for chunk in chunks], expected_ends)

        result = evaluate_clip(row, chunks)
        self.assertEqual((result["id"], result["split"]), (clip_id, "dev"))
        self.assertEqual(result["num_samples"], total)
        self.assertEqual(
            [chunk["speech"] for chunk in result["chunks"]],
            [chunk["speech"] for chunk in chunks],
        )
        for start, end in result["predicted_intervals"]:
            self.assertTrue(0 <= start < end <= total)
        for kind in ("onset", "offset"):
            self.assertTrue(result["decision_events"][kind], f"No {kind} on the clean smoke clip")
        self.assertIn(False, [chunk["speech"] for chunk in chunks])
        self.assertIn(True, [chunk["speech"] for chunk in chunks])

        second_pass = process(engine, pcm, capture=True)
        self.assertEqual([chunk["speech"] for chunk in second_pass],
                         [chunk["speech"] for chunk in chunks])


class WebRtcEngineTests(EngineSmoke):
    @staticmethod
    def create(settings):
        return import_module("vad_engines.webrtc_engine").create(settings)

    def test_invalid_settings(self):
        for settings in ({"mode": -1}, {"mode": 4}, {"mode": 2.0}, {"mode": True},
                         {"mode": "2"}, {"mode": 2, "smoothing": True}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                self.create(settings)

    def test_frame_contract(self):
        self.require_modules("webrtcvad")
        self.check_frame_contract(self.create({"mode": 2}), 320)

    def test_shared_evaluator_on_clean_development_clip(self):
        self.require_modules("webrtcvad")
        self.check_clean_dev_clip(self.create({"mode": 2}))


class SileroEngineTests(EngineSmoke):
    @staticmethod
    def create(settings):
        return import_module("vad_engines.silero_engine").create(settings)

    def create_local_engine(self):
        self.require_modules("numpy", "onnxruntime")
        if not MODEL.is_file():
            self.skipTest(f"Local Silero ONNX model is not available: {MODEL.name}")
        return self.create({"threshold": 0.5})

    def test_invalid_settings(self):
        for settings in ({"threshold": -0.01}, {"threshold": 0}, {"threshold": 1},
                         {"threshold": 1.01}, {"threshold": True}, {"threshold": "0.5"},
                         {"threshold": float("nan")}, {"threshold": float("inf")},
                         {"threshold": 0.5, "smoothing": True}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                self.create(settings)

    def test_missing_local_model(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.onnx"
            with self.assertRaises(FileNotFoundError):
                self.create({"threshold": 0.5, "model_path": str(missing)})

    def test_corrupt_local_model(self):
        with tempfile.TemporaryDirectory() as directory:
            corrupt = Path(directory) / "corrupt.onnx"
            corrupt.write_bytes(b"not an ONNX model")
            with self.assertRaisesRegex(ValueError, r"model size or SHA-256 mismatch"):
                self.create({"threshold": 0.5, "model_path": str(corrupt)})

    def test_frame_contract_and_default_model_identity(self):
        engine = self.create_local_engine()
        self.check_frame_contract(engine, 512)
        self.assertEqual(engine.metadata()["model_sha256"],
                         hashlib.sha256(MODEL.read_bytes()).hexdigest())

    def test_shared_evaluator_on_clean_development_clip(self):
        self.check_clean_dev_clip(self.create_local_engine())


if __name__ == "__main__":
    unittest.main()
