"""Report helpers verified without reading experiment audio."""

import unittest
from xml.etree import ElementTree

from vad_eval.experiment_report import chart, failure_examples, false_alarm_runs, selection_explanation


class ReportHelperTests(unittest.TestCase):
    def test_false_alarms_split_at_inactive_frames(self):
        self.assertEqual(false_alarm_runs([0, 160, 480, 640]), [[0, 320], [480, 800]])
        self.assertEqual(false_alarm_runs([]), [])

    def test_report_examples_are_taken_from_labels_and_predictions(self):
        sample = {"id": "noise", "condition": "noise_only", "noise_type": "rain",
                  "snr_target_db": None, "num_samples": 800, "reference_intervals": [],
                  "predicted_intervals": [[160, 320], [480, 800]], "boundaries": {}}
        speech = {"id": "speech", "condition": "noisy_speech", "noise_type": "fan",
                  "snr_target_db": 0, "num_samples": 640, "reference_intervals": [[160, 480]],
                  "predicted_intervals": [[320, 480]],
                  "boundaries": {"onset": {"matches": [{"boundary_error_ns": 10_000_000,
                                                       "reference_sample": 160}]}}}
        result = failure_examples({"id": "demo", "evaluation": {"clips": [speech, sample]}})
        self.assertEqual(result["noise_only_false_alarm"]["interval_samples"], [480, 800])
        self.assertEqual(result["missed_speech"]["missed_samples"], 160)
        self.assertFalse(result["missed_speech"]["fully_missed"])
        self.assertEqual(result["largest_matched_boundary_error"]["kind"], "onset")

    def test_svg_handles_unavailable_rates_and_escapes_labels(self):
        metrics = {"noise_only_fpr": None, "noisy_fnr": 0.17, "onset_p90_ms": 20, "offset_p90_ms": None}
        root = ElementTree.fromstring(chart([{"id": "one<&", "metrics": metrics}, {"id": "two", "metrics": metrics}]))
        self.assertIn("one<&", list(root.itertext()))
        self.assertIn("N/A", list(root.itertext()))

    def test_selection_rationale_prioritizes_fewer_failed_targets(self):
        good = {"id": "one", "failed_criteria": []}
        bad = {"id": "two", "failed_criteria": ["rtf"]}
        self.assertIn("failed 0", selection_explanation(good, bad))


if __name__ == "__main__":
    unittest.main()
