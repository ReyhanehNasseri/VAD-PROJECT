import unittest

from vad_eval.selection import rank_candidates


P90_KEY = "p90_nonnegative_decision_latency_ms"


def candidate(candidate_id="test", **overrides):
    metrics = {
        "noise_only_fpr": 0.12,
        "noisy_fnr": 0.15,
        "onset_match_rate": 0.80,
        "offset_match_rate": 0.80,
        "onset_p90_ms": 350,
        "offset_p90_ms": 350,
        "rtf": 1,
        "peak_rss_bytes": 1000,
        **overrides,
    }
    return {
        "id": candidate_id,
        "evaluation": {"groups": [
            {
                "condition": "noisy_speech",
                "noise_type": None,
                "snr_target_db": None,
                "rates": {"fnr": metrics["noisy_fnr"]},
                "boundaries": {
                    kind: {"match_rate": metrics[f"{kind}_match_rate"],
                           P90_KEY: metrics[f"{kind}_p90_ms"]}
                    for kind in ("onset", "offset")
                },
            },
            {
                "condition": "noise_only",
                "noise_type": None,
                "snr_target_db": None,
                "rates": {"fpr": metrics["noise_only_fpr"]},
            },
        ]},
        "benchmark": {"median": {key: metrics[key] for key in ("rtf", "peak_rss_bytes")}},
    }


class CandidateSelectionTests(unittest.TestCase):
    def test_inclusive_thresholds_and_aggregate_only(self):
        entry = candidate()
        entry["evaluation"]["groups"] += [
            {
                "condition": "noisy_speech",
                "noise_type": None,
                "snr_target_db": 5,
                "rates": {"fnr": 0.9},
            },
            {
                "condition": "noise_only",
                "noise_type": "traffic",
                "snr_target_db": None,
                "rates": {"fpr": 0.99},
            },
        ]
        self.assertEqual(rank_candidates([entry]), [{
            "id": "test",
            "passes_all": True,
            "failed_criteria": [],
            "criteria": dict(noisy_fnr=True, boundary_match_rates=True,
                             boundary_p90_latency=True, rtf=True),
            "metrics": dict(noise_only_fpr=0.12, noisy_fnr=0.15,
                            onset_match_rate=0.80, offset_match_rate=0.80,
                            onset_p90_ms=350, offset_p90_ms=350, rtf=1,
                            peak_rss_bytes=1000),
        }])

    def test_each_required_metric_can_fail_its_criterion(self):
        cases = (
            ("noisy_fnr", 0.15001, "noisy_fnr"),
            ("onset_match_rate", 0.79999, "boundary_match_rates"),
            ("offset_match_rate", 0.79999, "boundary_match_rates"),
            ("onset_p90_ms", 350.00001, "boundary_p90_latency"),
            ("offset_p90_ms", 350.00001, "boundary_p90_latency"),
            ("rtf", 1.00001, "rtf"),
        )
        for metric, outside, criterion in cases:
            for value in (outside, None):
                with self.subTest(metric=metric, value=value):
                    result, = rank_candidates([candidate(**{metric: value})])
                    self.assertFalse(result["passes_all"])
                    self.assertEqual(result["failed_criteria"], [criterion])
                    self.assertFalse(result["criteria"][criterion])

    def test_missing_sections_and_fields(self):
        result, = rank_candidates([{"id": "missing", "evaluation": {}, "benchmark": {}}])
        self.assertFalse(result["passes_all"])
        self.assertEqual(result["failed_criteria"], [
            "noisy_fnr", "boundary_match_rates", "boundary_p90_latency", "rtf",
        ])
        self.assertTrue(all(value is None for value in result["metrics"].values()))

        entry = candidate()
        del entry["evaluation"]["groups"][0]["boundaries"]["offset"][P90_KEY]
        result, = rank_candidates([entry])
        self.assertEqual(result["failed_criteria"], ["boundary_p90_latency"])
        self.assertIsNone(result["metrics"]["offset_p90_ms"])
        self.assertEqual(rank_candidates([]), [])

    def test_rank_by_raw_metrics_in_protocol_order_then_id(self):
        cases = (
            ("noise-only FPR", dict(noise_only_fpr=0.120001, noisy_fnr=0.14),
             dict(noise_only_fpr=0.120002, noisy_fnr=0.01)),
            ("noisy FNR", dict(noisy_fnr=0.10), dict(noisy_fnr=0.11, onset_p90_ms=0, offset_p90_ms=0)),
            ("max latency", dict(onset_p90_ms=300, offset_p90_ms=200),
             dict(onset_p90_ms=100, offset_p90_ms=301, rtf=0.1)),
            ("RTF", dict(rtf=0.5), dict(rtf=0.6, peak_rss_bytes=1)),
            ("RSS", dict(peak_rss_bytes=999), {}),
        )
        for name, better, worse in cases:
            with self.subTest(tie_break=name):
                entries = [candidate("a", **worse), candidate("z", **better)]
                self.assertEqual([row["id"] for row in rank_candidates(entries)], ["z", "a"])
        entries = [candidate("z", offset_match_rate=1, onset_p90_ms=200),
                   candidate("a", onset_p90_ms=350, offset_p90_ms=200)]
        self.assertEqual([row["id"] for row in rank_candidates(entries)], ["a", "z"])
        self.assertEqual(rank_candidates(entries), rank_candidates(entries[::-1]))

    def test_pass_then_fewest_failed_criteria_with_same_tie_break_order(self):
        entries = [
            candidate("two-failures", noise_only_fpr=0, noisy_fnr=0.16, rtf=1.1),
            candidate("both-matches-miss", noise_only_fpr=0.02,
                      onset_match_rate=0.6, offset_match_rate=0.7),
            candidate("rtf-miss", noise_only_fpr=0.01, rtf=1.1),
        ]
        fallback = rank_candidates(entries)
        self.assertFalse(any(row["passes_all"] for row in fallback))
        self.assertEqual([row["id"] for row in fallback],
                         ["rtf-miss", "both-matches-miss", "two-failures"])
        self.assertEqual(fallback[1]["failed_criteria"], ["boundary_match_rates"])
        winner, *rest = rank_candidates(entries + [candidate("pass", noise_only_fpr=0.99)])
        self.assertEqual(winner["id"], "pass")
        self.assertTrue(winner["passes_all"])
        self.assertEqual(rest, fallback)

    def test_null_sort_metrics_rank_last_in_their_position(self):
        cases = (
            (dict(noise_only_fpr=0), dict(noise_only_fpr=None, noisy_fnr=0)),
            (dict(noisy_fnr=0.2), dict(noisy_fnr=None, rtf=0.1)),
            (dict(onset_p90_ms=351), dict(onset_p90_ms=None, offset_p90_ms=0, rtf=0.1)),
            (dict(offset_p90_ms=351), dict(onset_p90_ms=0, offset_p90_ms=None, rtf=0.1)),
            (dict(rtf=1.1), dict(rtf=None, peak_rss_bytes=0)),
            (dict(peak_rss_bytes=0), dict(peak_rss_bytes=None)),
        )
        for computed, missing in cases:
            with self.subTest(missing=missing):
                entries = [candidate("a", **missing), candidate("z", **computed)]
                result = rank_candidates(entries)
                self.assertEqual(len(result[0]["failed_criteria"]), len(result[1]["failed_criteria"]))
                self.assertEqual([row["id"] for row in result], ["z", "a"])
