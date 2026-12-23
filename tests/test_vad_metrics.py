import unittest

from vad_eval.metrics import boundary_summary, frame_counts, match_boundaries, rates


class FrameMetricsTests(unittest.TestCase):
    def test_known_fpr_fnr_and_accuracy(self):
        counts = frame_counts(
            1600,
            reference=[(160, 640)],
            predicted=[(320, 640), (800, 1120)],
        )

        self.assertEqual(counts, {"tp": 2, "tn": 5, "fp": 2, "fn": 1})
        result = rates(counts)
        self.assertAlmostEqual(result["accuracy"], 0.7)
        self.assertAlmostEqual(result["fpr"], 2 / 7)
        self.assertAlmostEqual(result["fnr"], 1 / 3)

    def test_noise_only_has_false_alarms_but_no_fnr(self):
        counts = frame_counts(640, [], [(160, 480)])

        self.assertEqual(counts, {"tp": 0, "tn": 2, "fp": 2, "fn": 0})
        self.assertEqual(rates(counts), {"accuracy": 0.5, "fpr": 0.5, "fnr": None})

    def test_speech_only_has_no_fpr(self):
        counts = frame_counts(320, [(0, 320)], [(0, 160)])

        self.assertEqual(counts, {"tp": 1, "tn": 0, "fp": 0, "fn": 1})
        self.assertEqual(rates(counts), {"accuracy": 0.5, "fpr": None, "fnr": 0.5})

    def test_no_complete_frames_makes_all_rates_unavailable(self):
        for total in (0, 159):
            with self.subTest(total_samples=total):
                counts = frame_counts(total, [], [])
                self.assertEqual(counts, {"tp": 0, "tn": 0, "fp": 0, "fn": 0})
                self.assertEqual(rates(counts), dict(accuracy=None, fpr=None, fnr=None))

    def test_frame_alignment_uses_half_open_midpoints_and_drops_partial_tail(self):
        # Complete cells have midpoints 80, 240 and 400. The tail contains 560
        # but is still too short for a complete cell.
        counts = frame_counts(
            639,
            reference=[(80, 240), (241, 400), (560, 639)],
            predicted=[(0, 80), (240, 241), (560, 639)],
        )

        self.assertEqual(counts, {"tp": 0, "tn": 1, "fp": 1, "fn": 1})

    def test_missed_segment_adds_false_negative_frames(self):
        counts = frame_counts(960, [(160, 320), (480, 800)], [(160, 320)])

        self.assertEqual(counts, {"tp": 1, "tn": 3, "fp": 0, "fn": 2})


class BoundaryMatchingTests(unittest.TestCase):
    def assert_pairs(self, result, expected):
        self.assertEqual(
            [(match["reference_sample"], match["estimated_sample"])
             for match in result["matches"]],
            expected,
        )

    def test_early_and_late_boundaries_keep_estimate_and_decision_separate(self):
        result = match_boundaries(
            [1601, 19201],
            [(1599, 102_062_500), (19204, 1_201_062_500)],
        )

        self.assertEqual(
            result,
            {
                "matches": [
                    {
                        "reference_sample": 1601,
                        "estimated_sample": 1599,
                        "decision_ns": 102_062_500,
                        "boundary_error_ns": -125_000,
                        "decision_latency_ns": 2_000_000,
                    },
                    {
                        "reference_sample": 19201,
                        "estimated_sample": 19204,
                        "decision_ns": 1_201_062_500,
                        "boundary_error_ns": 187_500,
                        "decision_latency_ns": 1_000_000,
                    },
                ],
                "missed": [],
                "extra": [],
            },
        )
        self.assertEqual(
            boundary_summary(result),
            {
                "matched": 2,
                "missed": 0,
                "extra": 0,
                "median_boundary_error_ms": 0.03125,
                "median_decision_latency_ms": 1.5,
                "p90_nonnegative_decision_latency_ms": 2.0,
            },
        )

    def test_missed_segment_is_counted_separately_for_onsets_and_offsets(self):
        for kind, reference, predicted in (
            ("onsets", [1600, 20000], [(1600, 110_000_000)]),
            ("offsets", [3200, 23000], [(3200, 210_000_000)]),
        ):
            with self.subTest(kind=kind):
                result = match_boundaries(reference, predicted)
                self.assert_pairs(result, [(reference[0], reference[0])])
                self.assertEqual(result["missed"], [reference[1]])
                self.assertEqual(result["extra"], [])
                self.assertEqual(
                    boundary_summary(result),
                    {
                        "matched": 1,
                        "missed": 1,
                        "extra": 0,
                        "median_boundary_error_ms": 0.0,
                        "median_decision_latency_ms": 10.0,
                        "p90_nonnegative_decision_latency_ms": 10.0,
                    },
                )

    def test_default_window_includes_both_edges_but_not_one_sample_beyond(self):
        result = match_boundaries(
            [10000, 40000, 70000, 100000],
            [
                (2000, 200_000_000),
                (48000, 3_010_000_000),
                (61999, 4_000_000_000),
                (108001, 6_800_000_000),
            ],
        )

        self.assert_pairs(result, [(10000, 2000), (40000, 48000)])
        self.assertEqual(result["missed"], [70000, 100000])
        self.assertEqual(result["extra"], [(61999, 4_000_000_000), (108001, 6_800_000_000)])

    def test_maximum_count_beats_a_single_nearest_match(self):
        result = match_boundaries(
            [100, 180], [(40, 3_000_000), (110, 8_000_000)], window_samples=70
        )

        self.assert_pairs(result, [(100, 40), (180, 110)])
        self.assertEqual(result["missed"], [])
        self.assertEqual(result["extra"], [])

    def test_lowest_total_error_can_require_skipping_locally_nearest_split(self):
        result = match_boundaries(
            [100, 200],
            [(10, 1_000_000), (125, 8_000_000), (380, 24_000_000)],
            window_samples=200,
        )

        self.assert_pairs(result, [(100, 10), (200, 125)])
        self.assertEqual(result["missed"], [])
        self.assertEqual(result["extra"], [(380, 24_000_000)])

    def test_equal_cost_prefers_earlier_prediction_at_each_split(self):
        result = match_boundaries(
            [100, 300],
            [(90, 6_000_000), (110, 7_000_000), (290, 19_000_000), (310, 20_000_000)],
            window_samples=10,
        )

        self.assert_pairs(result, [(100, 90), (300, 290)])
        self.assertEqual(result["missed"], [])
        self.assertEqual(result["extra"], [(110, 7_000_000), (310, 20_000_000)])

    def test_equal_cost_prefers_earlier_reference_in_merge(self):
        result = match_boundaries([90, 110], [(100, 7_000_000)], window_samples=10)

        self.assert_pairs(result, [(90, 100)])
        self.assertEqual(result["missed"], [110])
        self.assertEqual(result["extra"], [])

    def test_no_matched_boundaries_makes_timing_unavailable(self):
        for reference, predicted in (
            ([], []),
            ([100], []),
            ([], [(200, 13_000_000)]),
            ([100], [(200, 13_000_000)]),
        ):
            with self.subTest(reference=reference, predicted=predicted):
                result = match_boundaries(reference, predicted, window_samples=0)
                self.assertEqual(result, {"matches": [], "missed": reference, "extra": predicted})
                self.assertEqual(
                    boundary_summary(result),
                    {
                        "matched": 0,
                        "missed": len(reference),
                        "extra": len(predicted),
                        "median_boundary_error_ms": None,
                        "median_decision_latency_ms": None,
                        "p90_nonnegative_decision_latency_ms": None,
                    },
                )

    def test_p90_uses_nearest_rank_and_keeps_clamped_negatives_in_population(self):
        reference = list(range(16000, 176000, 16000))
        delays_ms = (100, -5, 8, 4, 2, 6, 1, 7, 3, 5)
        predicted = [
            (sample + min(0, delay) * 16, sample * 62_500 + delay * 1_000_000)
            for sample, delay in zip(reference, delays_ms)
        ]
        summary = boundary_summary(match_boundaries(reference, predicted, window_samples=80))

        self.assertEqual(
            summary,
            {
                "matched": 10,
                "missed": 0,
                "extra": 0,
                "median_boundary_error_ms": 0.0,
                "median_decision_latency_ms": 4.5,
                "p90_nonnegative_decision_latency_ms": 8.0,
            },
        )

    def test_all_early_decisions_keep_negative_median_and_zero_p90(self):
        summary = boundary_summary(match_boundaries([16000], [(15968, 999_000_000)]))

        self.assertEqual(summary["median_boundary_error_ms"], -2.0)
        self.assertEqual(summary["median_decision_latency_ms"], -1.0)
        self.assertEqual(summary["p90_nonnegative_decision_latency_ms"], 0.0)


if __name__ == "__main__":
    unittest.main()
