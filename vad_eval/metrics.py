"""Frame and boundary metrics for the frozen evaluation protocol."""

from array import array
from statistics import median

SAMPLE_RATE = 16_000
NS_PER_SAMPLE = 62_500
GRID_SAMPLES = 160
WINDOW_SAMPLES = 8_000


def intervals(ranges, total_samples):
    """Validate half-open sample intervals and merge adjacent speech."""
    if type(total_samples) is not int or total_samples < 0:
        raise ValueError("total_samples must be a nonnegative integer")
    result = []
    for start, end in ranges:
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= total_samples:
            raise ValueError(f"Invalid sample interval: {(start, end)}")
        if result and start < result[-1][1]:
            raise ValueError("Intervals must be ordered and must not overlap")
        if result and start == result[-1][1]:
            result[-1] = (result[-1][0], end)
        else:
            result.append((start, end))
    return result


def frame_counts(total_samples, reference, predicted):
    reference = intervals(reference, total_samples)
    predicted = intervals(predicted, total_samples)
    counts = dict(tp=0, tn=0, fp=0, fn=0)
    ri = pi = 0
    for center in range(GRID_SAMPLES // 2, total_samples // GRID_SAMPLES * GRID_SAMPLES, GRID_SAMPLES):
        while ri < len(reference) and reference[ri][1] <= center:
            ri += 1
        while pi < len(predicted) and predicted[pi][1] <= center:
            pi += 1
        ref = ri < len(reference) and reference[ri][0] <= center
        pred = pi < len(predicted) and predicted[pi][0] <= center
        counts["tp" if ref and pred else "fn" if ref else "fp" if pred else "tn"] += 1
    return counts


def rates(counts):
    tp, tn, fp, fn = (counts[key] for key in ("tp", "tn", "fp", "fn"))
    return {
        "accuracy": (tp + tn) / (tp + tn + fp + fn) if tp + tn + fp + fn else None,
        "fpr": fp / (fp + tn) if fp + tn else None,
        "fnr": fn / (fn + tp) if fn + tp else None,
    }


def match_boundaries(reference, predicted, window_samples=WINDOW_SAMPLES):
    """Optimal ordered matching for one boundary type in one clip."""
    ref = list(reference)
    pred = [tuple(item) for item in predicted]
    if type(window_samples) is not int or window_samples < 0:
        raise ValueError("window_samples must be a nonnegative integer")
    if any(type(value) is not int or value < 0 for value in ref):
        raise ValueError("Reference boundaries must be nonnegative integer samples")
    if any(type(s) is not int or type(ns) is not int or s < 0 or ns < s * NS_PER_SAMPLE for s, ns in pred):
        raise ValueError("Predicted boundaries require causal integer decision times")
    if any(a >= b for a, b in zip(ref, ref[1:])) or any(a[0] >= b[0] for a, b in zip(pred, pred[1:])):
        raise ValueError("Boundary times must be strictly increasing")
    n, m = len(ref), len(pred)
    if not n or not m:
        return {"matches": [], "missed": ref, "extra": pred}

    # Each suffix stores only the best cardinality and cost, not the full alignment.
    # The second pass reconstructs the lexicographically earliest optimal sequence.
    counts = [array("I", [0]) * (m + 1) for _ in range(n + 1)]
    costs = [array("Q", [0]) * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            options = [(counts[i + 1][j], costs[i + 1][j]),
                       (counts[i][j + 1], costs[i][j + 1])]
            delta = abs(ref[i] - pred[j][0])
            if delta <= window_samples:
                options.append((1 + counts[i + 1][j + 1], delta + costs[i + 1][j + 1]))
            counts[i][j], costs[i][j] = min(options, key=lambda pair: (-pair[0], pair[1]))

    matches, used_ref, used_pred = [], set(), set()
    j0 = 0
    target_count, target_cost = counts[0][0], costs[0][0]
    for i, original in enumerate(ref):
        if not target_count:
            break
        for j in range(j0, m):
            estimated, decision = pred[j]
            delta = abs(original - estimated)
            if estimated > original + window_samples:
                break
            if (delta <= window_samples
                    and 1 + counts[i + 1][j + 1] == target_count
                    and delta + costs[i + 1][j + 1] == target_cost):
                matches.append({
                    "reference_sample": original,
                    "estimated_sample": estimated,
                    "decision_ns": decision,
                    "boundary_error_ns": (estimated - original) * NS_PER_SAMPLE,
                    "decision_latency_ns": decision - original * NS_PER_SAMPLE,
                })
                used_ref.add(i)
                used_pred.add(j)
                j0, target_count, target_cost = j + 1, target_count - 1, target_cost - delta
                break
    return {
        "matches": matches,
        "missed": [x for i, x in enumerate(ref) if i not in used_ref],
        "extra": [x for j, x in enumerate(pred) if j not in used_pred],
    }


def boundary_summary(result):
    matches = result["matches"]
    errors = [match["boundary_error_ns"] for match in matches]
    delays = [match["decision_latency_ns"] for match in matches]
    tail = sorted(max(0, delay) for delay in delays)
    return {
        "matched": len(matches),
        "missed": len(result["missed"]),
        "extra": len(result["extra"]),
        "median_boundary_error_ms": median(errors) / 1_000_000 if errors else None,
        "median_decision_latency_ms": median(delays) / 1_000_000 if delays else None,
        "p90_nonnegative_decision_latency_ms": tail[(9 * len(tail) + 9) // 10 - 1] / 1_000_000 if tail else None,
    }
