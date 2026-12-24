"""Rank candidates using the fixed rules in docs/evaluation-protocol.md."""


def _assess(candidate):
    aggregates = {
        group["condition"]: group
        for group in candidate["evaluation"].get("groups") or []
        if all(key in group and group[key] is None for key in ("noise_type", "snr_target_db"))
    }
    noisy = aggregates.get("noisy_speech", {})
    noise_only = aggregates.get("noise_only", {})
    boundaries = noisy.get("boundaries") or {}
    onset = boundaries.get("onset") or {}
    offset = boundaries.get("offset") or {}
    benchmark = candidate["benchmark"].get("median") or {}
    p90_key = "p90_nonnegative_decision_latency_ms"
    metrics = {
        "noise_only_fpr": (noise_only.get("rates") or {}).get("fpr"),
        "noisy_fnr": (noisy.get("rates") or {}).get("fnr"),
        "onset_match_rate": onset.get("match_rate"),
        "offset_match_rate": offset.get("match_rate"),
        "onset_p90_ms": onset.get(p90_key),
        "offset_p90_ms": offset.get(p90_key),
        "rtf": benchmark.get("rtf"),
        "peak_rss_bytes": benchmark.get("peak_rss_bytes"),
    }
    fnr, rtf = metrics["noisy_fnr"], metrics["rtf"]
    criteria = {
        "noisy_fnr": fnr is not None and fnr <= 0.15,
        "boundary_match_rates": all(
            value is not None and value >= 0.80
            for value in (metrics["onset_match_rate"], metrics["offset_match_rate"])
        ),
        "boundary_p90_latency": all(
            value is not None and value <= 350
            for value in (metrics["onset_p90_ms"], metrics["offset_p90_ms"])
        ),
        "rtf": rtf is not None and rtf <= 1,
    }
    failed = [name for name, passes in criteria.items() if not passes]
    return {
        "id": candidate["id"],
        "passes_all": not failed,
        "failed_criteria": failed,
        "metrics": metrics,
        "criteria": criteria,
    }


def _ranking_key(result):
    metrics = result["metrics"]
    onset, offset = metrics["onset_p90_ms"], metrics["offset_p90_ms"]
    max_p90 = max(onset, offset) if onset is not None and offset is not None else None
    values = (metrics["noise_only_fpr"], metrics["noisy_fnr"], max_p90,
              metrics["rtf"], metrics["peak_rss_bytes"])
    # Compare availability before value; the placeholder is only used between nulls.
    return (len(result["failed_criteria"]),
            *((value is None, value if value is not None else 0) for value in values),
            result["id"])


def rank_candidates(candidates):
    """Return best-first assessments of evaluation and benchmark JSON for each candidate.

    Each assessment contains raw metrics and a Boolean per criterion. If no
    candidate passes all targets, the first assessment is the fallback.
    """
    return sorted((_assess(candidate) for candidate in candidates), key=_ranking_key)
