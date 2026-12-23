"""End-to-end T04 tests on synthetic WAV files, not the frozen experiment."""

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

from vad_eval.evaluate import evaluate_clip, replay
from vad_eval.runner import environment


class FixtureEngine:
    chunk_samples = 320

    def reset(self):
        pass

    def classify(self, pcm):
        if len(pcm) != 640:
            raise ValueError("Expected padded PCM")
        return struct.unpack_from("<h", pcm)[0] > 0

    def metadata(self):
        return {"threads": 1}


def fixture_adapter(settings):
    return FixtureEngine()


class ReplayTests(unittest.TestCase):
    def test_buildup_and_partial_final_chunk(self):
        chunks = [
            {"end_sample": 320, "speech": False, "processing_ns": 50_000_000},
            {"end_sample": 640, "speech": True, "processing_ns": 3_000_000},
            {"end_sample": 650, "speech": True, "processing_ns": 4_000_000},
        ]
        predicted, events, trace = replay(650, chunks)
        self.assertEqual(predicted, [(320, 650)])
        self.assertEqual(events, {"onset": [(320, 73_000_000)], "offset": []})
        self.assertEqual(trace[-1]["arrival_end_ns"], 40_625_000)
        self.assertEqual(trace[-1]["decision_ready_ns"], 77_000_000)

    def test_no_artificial_endpoints_in_boundary_metrics(self):
        row = {
            "id": "edge", "split": "dev", "condition": "clean", "noise_type": None,
            "snr_target_db": None, "sample_rate_hz": 16_000, "num_samples": 660,
            "speech_ranges": [{"start_sample": 0, "end_sample": 660}],
        }
        result = evaluate_clip(row, [{"end_sample": 660, "speech": True, "processing_ns": 0}])
        self.assertEqual(result["counts"], {"tp": 4, "tn": 0, "fp": 0, "fn": 0})
        self.assertEqual(result["decision_events"], {"onset": [], "offset": []})
        self.assertTrue(all(summary["matched"] == summary["missed"] == 0
                            for summary in result["boundary_summary"].values()))

    def test_rejects_incomplete_trace(self):
        with self.assertRaisesRegex(ValueError, "does not cover"):
            replay(650, [{"end_sample": 320, "speech": False, "processing_ns": 0}])

    def test_resource_environment_requires_thread_evidence(self):
        with self.assertRaisesRegex(ValueError, "thread_limit_reason"):
            environment(object())


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.manifest = self.path / "manifest.json"
        self.config = self.path / "config.json"
        self.config.write_text(json.dumps({
            "id": "test-adapter", "engine": "fixture", "version": "1",
            "factory": "tests.test_vad_integration:fixture_adapter",
        }), encoding="utf-8")

        def asset(clip, samples, condition, ranges, noise):
            path = self.path / f"{clip}.wav"
            with wave.open(str(path), "wb") as audio:
                audio.setparams((1, 2, 16_000, 0, "NONE", "not compressed"))
                audio.writeframes(struct.pack(f"<{len(samples)}h", *samples))
            return {
                "id": clip, "split": "dev", "condition": condition, "noise_type": noise,
                "snr_target_db": None, "sample_rate_hz": 16_000, "num_samples": len(samples),
                "audio": path.name, "audio_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "speech_ranges": [{"start_sample": start, "end_sample": end} for start, end in ranges],
            }

        self.content = {
            "schema": 1, "review_status": "human_review_declared",
            "items": [
                asset("dev-speech", [0] * 320 + [500] * 320 + [0] * 260, "clean", [(320, 640)], None),
                asset("dev-noise", [0] * 320 + [500] * 320, "noise_only", [], "rain"),
            ],
        }
        self.manifest.write_text(json.dumps(self.content), encoding="utf-8")
        digest = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        self.manifest.with_suffix(".sha256").write_text(f"{digest}  manifest.json\n", encoding="ascii")

    def cli(self, command, name, *extra):
        output = self.path / name
        result = subprocess.run([
            sys.executable, "-m", "vad_eval", command,
            "--manifest", str(self.manifest), "--split", "dev", "--output", str(output), *extra,
        ], capture_output=True, text=True)
        return result, output

    def test_trace_evaluation_and_pace_check(self):
        proc, trace = self.cli("trace", "trace.json", "--config", str(self.config))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc, output = self.cli("evaluate", "report.json", "--trace", str(trace))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertTrue(data["paced_check"]["decisions_stable"])
        self.assertEqual(data["paced_check"]["id"], data["warmup_clip"])
        self.assertEqual(data["warmup_clip"], "dev-speech")
        self.assertGreater(data["warmup_ns"], 0)
        self.assertGreater(data["paced_check"]["warmup_ns"], 0)
        speech, noise = data["clips"]
        self.assertEqual(speech["predicted_intervals"], [[320, 640]])
        self.assertEqual(speech["boundary_summary"]["offset"]["matched"], 1)
        self.assertEqual(noise["counts"], {"tp": 0, "tn": 2, "fp": 2, "fn": 0})
        self.assertEqual(noise["rates"]["fpr"], 0.5)
        self.assertIsNone(noise["rates"]["fnr"])
        self.assertEqual({x["noise_type"] for x in data["groups"] if x["condition"] == "noise_only"}, {"rain", None})
        proc, _ = self.cli("evaluate", "report.json", "--trace", str(trace))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("already exists", proc.stderr)

    @unittest.skipUnless(sys.platform in ("win32", "darwin", "linux"), "Requires a supported RSS metric")
    def test_benchmark_captures_three_process_runs(self):
        proc, output = self.cli("benchmark", "benchmark.json", "--config", str(self.config))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(len(data["runs"]), 3)
        for run in data["runs"]:
            self.assertEqual(run["workload_ids"], ["dev-speech", "dev-noise"])
            self.assertEqual(run["warmup_clip"], "dev-speech")
            self.assertEqual(run["environment"]["engine_runtime"]["threads"], 1)
            self.assertGreater(run["peak_rss_bytes"], 0)
            self.assertGreater(run["wall_ns"], 0)
        self.assertGreater(data["median"]["rtf"], 0)

    def test_rejects_preview(self):
        self.content["review_status"] = "provisional_not_for_evaluation"
        self.manifest.write_text(json.dumps(self.content), encoding="utf-8")
        proc, output = self.cli("trace", "trace.json", "--config", str(self.config))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("preview", proc.stderr)
        self.assertFalse(output.exists())

    def test_rejects_changed_manifest(self):
        self.manifest.write_text(json.dumps(self.content) + "\n", encoding="utf-8")
        proc, output = self.cli("trace", "trace.json", "--config", str(self.config))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("checksum", proc.stderr)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
