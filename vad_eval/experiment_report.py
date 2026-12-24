"""Generate T06 tables, chart, and selection rationale from saved measurements."""

import argparse
import csv
from html import escape
from pathlib import Path
from statistics import median

from .__main__ import read_config, read_json, write_json
from .experiment import ENGINES, ROOT, candidate_paths, group_id, load_result, sha, verify_freeze, verify_measurement_lock
from .metrics import GRID_SAMPLES, SAMPLE_RATE
from .selection import rank_candidates


def save_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evidence_path(root, path):
    return path.relative_to(root).as_posix()


def ranking_rows(rankings, phase):
    rows = []
    for family, ranking in rankings.items():
        for rank, row in enumerate(ranking, 1):
            raw_prefix = f"raw/{phase}/{row['id']}"
            rows.append({
                "family": family, "rank": rank, "id": row["id"], "passes_all": row["passes_all"],
                "failed_criteria": ";".join(row["failed_criteria"]), **row["metrics"],
                "evaluation_source": f"{raw_prefix}/evaluation.json",
                "benchmark_source": f"{raw_prefix}/benchmark.json",
            })
    return rows


def condition_rows(root, records):
    rows = []
    for item in records:
        directory = item["directory"]
        for group in item["evaluation"]["groups"]:
            condition, noise, snr = (group[key] for key in ("condition", "noise_type", "snr_target_db"))
            measurement = directory / "conditions" / f"{group_id(condition, noise, snr)}.json"
            benchmark = read_json(measurement)
            selection = benchmark["median"]
            row = {
                "id": item["id"], "condition": condition, "noise_type": noise, "snr_db": snr,
                "clips": group["clips"], "audio_seconds": group["audio_seconds"],
                **group["counts"], **group["rates"],
                "wall_seconds": median(run["wall_ns"] for run in benchmark["runs"]) / 1e9,
                "cpu_seconds": median(run["cpu_ns"] for run in benchmark["runs"]) / 1e9,
                "rtf": selection["rtf"], "cpu_seconds_per_audio_second": selection["cpu_seconds_per_audio_second"],
                "peak_rss_bytes": selection["peak_rss_bytes"],
                "evaluation_source": evidence_path(root, directory / "evaluation.json"),
                "benchmark_source": evidence_path(root, measurement),
            }
            for kind, summary in group["boundaries"].items():
                row.update({f"{kind}_{key}": value for key, value in summary.items()})
            rows.append(row)
    return rows


def false_alarm_runs(samples):
    if not samples:
        return []
    out = []
    start = prev = samples[0]
    for value in samples[1:]:
        if value != prev + GRID_SAMPLES:
            out.append([start, prev + GRID_SAMPLES])
            start = value
        prev = value
    return out + [[start, prev + GRID_SAMPLES]]


def failure_examples(item):
    alarm, miss, boundary = None, None, None
    for clip in item["evaluation"]["clips"]:
        total = clip["num_samples"]
        reference, predicted = clip["reference_intervals"], clip["predicted_intervals"]
        context = {key: clip[key] for key in ("id", "condition", "noise_type", "snr_target_db")}
        if clip["condition"] == "noise_only":
            bad = [start for start in range(0, total // GRID_SAMPLES * GRID_SAMPLES, GRID_SAMPLES)
                   if any(a <= start + GRID_SAMPLES // 2 < b for a, b in predicted)]
            for start, end in false_alarm_runs(bad):
                duration = end - start
                if alarm is None or duration > alarm["samples"]:
                    alarm = {**context, "interval_samples": [start, end], "samples": duration}
        elif clip["condition"] == "noisy_speech":
            for a, b in reference:
                overlap = sum(max(0, min(b, end) - max(a, start)) for start, end in predicted)
                missed = b - a - overlap
                if missed and (miss is None or missed > miss["missed_samples"]):
                    miss = {**context, "interval_samples": [a, b], "missed_samples": missed,
                            "reference_samples": b-a, "fully_missed": overlap == 0}
            for kind, record in clip["boundaries"].items():
                for match in record["matches"]:
                    if boundary is None or abs(match["boundary_error_ns"]) > abs(boundary["boundary_error_ns"]):
                        boundary = {**context, "kind": kind, **match}
    return {"candidate": item["id"], "noise_only_false_alarm": alarm,
            "missed_speech": miss, "largest_matched_boundary_error": boundary}


def fmt(value, digits=3, factor=1):
    return "N/A" if value is None else f"{value * factor:.{digits}f}"


def pct(value):
    return "N/A" if value is None else f"{value:.2%}"


def markdown(root, rows, ranking, records, freeze, examples):
    top = ranking[0]
    other = ranking[1]
    results = root.relative_to(ROOT).as_posix() if root.is_relative_to(ROOT) else str(root)
    prefix = f"../{results}" if root.is_relative_to(ROOT) else results.replace("\\", "/")
    pace = []
    for item in records:
        _, _, dev_eval, _ = candidate_paths(root, "dev", item["id"])
        check = read_json(dev_eval)["paced_check"]
        delays = [abs(row["paced_minus_simulated_ns"]) for values in check["boundary_comparison"].values()
                  for row in values]
        pace.append(f"- `{item['id']}`: {len(delays)} checked transitions; maximum absolute difference "
                    f"{fmt(max(delays) if delays else None, 2, 1e-6)} ms.")
    lines = [
        "# T06 — Detector Selection", "",
        f"**Selected for T07: `{top['id']}`.** "
        + ("It satisfied all predefined requirements." if top["passes_all"] else
           "Neither detector satisfied all predefined requirements; selection used the protocol fallback."),
        selection_explanation(top, other),
        "",
        f"Development selected `{freeze['selected']['webrtc']}` and `{freeze['selected']['silero']}`. "
        "The two selections were frozen before the held-out run; no other preset was evaluated on test.",
        "",
        f"See the [development freeze]({prefix}/freeze.json), [development ranking]({prefix}/development-ranking.csv), "
        f"[test ranking]({prefix}/test-ranking.csv), and [all test conditions]({prefix}/test-by-condition.csv). "
        "The CSV source columns point to the raw JSON files under the results directory.",
        "",
        "## Held-out selection", "",
        "| Candidate | Noise-only FPR | Noisy FNR | Onset / offset match rate | Onset / offset p90 (ms) | Full-split RTF | Full-split peak RSS (MiB) | Failed criteria |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for candidate in ranking:
        m = candidate["metrics"]
        failed = ", ".join(candidate["failed_criteria"]) or "None"
        lines.append(
            f"| `{candidate['id']}` | {pct(m['noise_only_fpr'])} | {pct(m['noisy_fnr'])} | "
            f"{pct(m['onset_match_rate'])} / {pct(m['offset_match_rate'])} | "
            f"{fmt(m['onset_p90_ms'], 2)} / {fmt(m['offset_p90_ms'], 2)} | "
            f"{fmt(m['rtf'], 5)} | {fmt(m['peak_rss_bytes'], 2, 1/(1024**2))} | {failed} |"
        )
    lines += [
        "",
        "The [fixed rule](evaluation-protocol.md#6-fixed-selection-rule) applies the noisy FNR, boundary-match, "
        "latency, and RTF limits before ranking by noise-only FPR. If no method qualifies, the number of failed "
        "requirements comes first. Ties proceed through noisy FNR, the larger boundary latency percentile, "
        "full-split RTF, peak RSS, and then candidate ID. The code uses unrounded metrics.",
        "",
        "## Held-out condition rollups", "",
        "| Candidate | Condition | Files | Accuracy | FPR | FNR | Missed onset / offset | Wall s | CPU s | Peak RSS (MiB) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        if row["noise_type"] is None and row["snr_db"] is None:
            lines.append(
                f"| `{row['id']}` | {row['condition']} | {row['clips']} | {pct(row['accuracy'])} | "
                f"{pct(row['fpr'])} | {pct(row['fnr'])} | {row['onset_missed']} / {row['offset_missed']} | "
                f"{fmt(row['wall_seconds'], 4)} | {fmt(row['cpu_seconds'], 4)} | "
                f"{fmt(row['peak_rss_bytes'], 2, 1/(1024**2))} |"
            )
    lines += [
        "",
        "The detailed CSV also reports each noise/SNR cell, each noise-only class, signed timing medians, "
        "p90 latency, extra transitions, file counts, and evaluated duration. `N/A` means the denominator "
        "or the matching population is absent, not that the value is zero.",
        "",
        "## Error examples", "",
        f"The following cases are selected reproducibly from [the raw predictions]({prefix}/failure-examples.json). "
        "These are label/prediction disagreements; no acoustic cause is inferred from the numbers alone.",
        "",
    ]
    for row in examples:
        lines.append(f"### `{row['candidate']}`")
        for key, label in (("noise_only_false_alarm", "Longest contiguous noise-only false alarm"),
                           ("missed_speech", "Largest missed portion of a noisy reference interval"),
                           ("largest_matched_boundary_error", "Largest absolute error among matched noisy boundaries")):
            e = row[key]
            if e is None:
                lines.append(f"- {label}: none in the evaluated clips.")
                continue
            clip = f"`{e['id']}`"
            if key == "largest_matched_boundary_error":
                delta = fmt(e["boundary_error_ns"], 2, 1e-6)
                lines.append(f"- {label}: {clip}, {e['kind']} at {e['reference_sample']/SAMPLE_RATE:.3f} s; "
                             f"signed error {delta} ms.")
            elif key == "missed_speech":
                start, end = (sample/SAMPLE_RATE for sample in e["interval_samples"])
                lines.append(f"- {label}: {clip}, {start:.3f}–{end:.3f} s; "
                             f"{e['missed_samples']/SAMPLE_RATE:.3f} s missed"
                             f"{' (the entire interval)' if e['fully_missed'] else ''}.")
            else:
                start, end = (sample/SAMPLE_RATE for sample in e["interval_samples"])
                lines.append(f"- {label}: {clip}, {start:.3f}–{end:.3f} s on the scoring grid.")
        lines.append("")
    lines += [
        "## Timing and limitations", "",
        f"- Same host and one engine thread for both: {freeze['host']['cpu']}; {freeze['host']['os']}.",
        "- Whole-split and condition-level resources come from three fresh processes per measurement. "
        "Peak RSS includes preloaded audio and runtime; peaks are not additive across conditions. "
        "Cold-load and warm-up are stored separately from unpaced processing.",
        f"- Paced check used the same development clip (`{freeze['warmup_clip']}`) and both engines produced "
        "the same decisions as their own simulated traces. Primary study latency is simulated, not a microphone measurement.",
        *pace,
        "- Mixed clips share source utterances. The study is descriptive and does not establish broader "
        "performance across datasets, recording hardware, or languages.",
        "",
        f"![Held-out VAD error and latency summary]({prefix}/held-out-summary.svg)", "",
    ]
    return "\n".join(lines)


def selection_explanation(top, other):
    first, second = len(top["failed_criteria"]), len(other["failed_criteria"])
    if first != second:
        return f"It failed {first} of the four targets; `{other['id']}` failed {second}."
    keys = ("noise_only_fpr", "noisy_fnr", "maximum_p90", "rtf", "peak_rss_bytes")
    labels = ("noise-only FPR", "noisy-speech FNR", "worst boundary p90", "full-split RTF", "peak RSS")

    def value(candidate, key):
        metrics = candidate["metrics"]
        if key == "maximum_p90":
            a, b = metrics["onset_p90_ms"], metrics["offset_p90_ms"]
            return max(a, b) if a is not None and b is not None else None
        return metrics[key]

    for key, label in zip(keys, labels):
        a, b = value(top, key), value(other, key)
        if a != b:
            if b is None:
                return f"Its {label} could be computed; the other detector's could not."
            context = "Both met all targets" if first == 0 else "Both failed the same number of targets"
            return f"{context}; the first difference was its lower {label}."
    return "The reported ranking metrics tied; candidate ID was the final tie-break."


def chart(ranking):
    colors = ("#235d88", "#a34829")
    metrics = (
        ("Noise-only false positive rate", "%", lambda m: None if m["noise_only_fpr"] is None else 100*m["noise_only_fpr"]),
        ("Noisy-speech false negative rate", "%", lambda m: None if m["noisy_fnr"] is None else 100*m["noisy_fnr"]),
        ("Onset decision latency p90", "ms", lambda m: m["onset_p90_ms"]),
        ("Offset decision latency p90", "ms", lambda m: m["offset_p90_ms"]),
    )
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 425" role="img" aria-label="Held-out VAD results">',
           '<rect width="800" height="425" fill="#ffffff"/>',
           '<g font-family="sans-serif" fill="#183047" font-size="14">',
           '<text x="24" y="30" font-weight="bold" font-size="21">Held-out VAD results</text>']
    for index, candidate in enumerate(ranking):
        x = 24 + index * 260
        svg.append(f'<rect x="{x}" y="50" width="14" height="14" fill="{colors[index]}"/>')
        svg.append(f'<text x="{x+22}" y="62">{escape(candidate["id"])}</text>')
    for i, (title, unit, get) in enumerate(metrics):
        x, y = 24 + (i % 2)*390, 105 + (i // 2)*150
        values = [get(row["metrics"]) for row in ranking]
        maximum = max(1, *(value or 0 for value in values))
        svg.append(f'<text x="{x}" y="{y}" font-weight="bold">{escape(title)}</text>')
        for index, value in enumerate(values):
            start = y+17+index*39
            width = (value or 0)/maximum*225
            svg.append(f'<rect x="{x}" y="{start}" width="{width:.1f}" height="24" fill="{colors[index]}"/>')
            text = f"{value:.2f} {unit}" if value is not None else "N/A"
            svg.append(f'<text x="{x+width+8:.1f}" y="{start+17}">{text}</text>')
    return "\n".join(svg + ["</g></svg>", ""])


def generate(root, selection_doc):
    outputs = ("development-ranking.csv", "test-ranking.csv", "test-by-condition.csv",
               "failure-examples.json", "held-out-summary.svg")
    for path in [*(root / name for name in outputs), selection_doc]:
        if path.exists():
            raise FileExistsError(f"Report output already exists: {path}")
        if not path.parent.is_dir():
            raise FileNotFoundError(f"Report output directory does not exist: {path.parent}")
    completed = read_json(root / "test-complete.json")
    freeze = verify_freeze(root, completed["manifest_sha256"])
    if completed["freeze_sha256"] != sha(root / "freeze.json"):
        raise ValueError("Held-out evidence does not refer to the active freeze")
    if completed["measurement_lock_sha256"] != verify_measurement_lock(root, freeze):
        raise ValueError("Held-out evidence does not refer to the active measurement lock")
    records = [load_result(root, "test", read_config(root / "config-snapshot" / f"{freeze['selected'][engine]}.json"))
               for engine in ENGINES]
    files = [file for item in records for file in sorted(item["directory"].rglob("*.json"))]
    if completed["evidence"] != {evidence_path(root, file): sha(file) for file in files}:
        raise ValueError("A held-out raw result has changed")
    ranking = rank_candidates(records)
    if ranking != completed["ranking"]:
        raise ValueError("Held-out ranking no longer matches the saved evidence")
    detailed = condition_rows(root, records)
    examples = [failure_examples(item) for item in records]
    rationale, svg = markdown(root, detailed, ranking, records, freeze, examples), chart(ranking)
    save_csv(root / "development-ranking.csv", ranking_rows(freeze["development_rankings"], "dev"))
    save_csv(root / "test-ranking.csv", ranking_rows({"combined": ranking}, "test"))
    save_csv(root / "test-by-condition.csv", detailed)
    write_json(root / "failure-examples.json", examples)
    with (root / "held-out-summary.svg").open("x", encoding="utf-8") as output:
        output.write(svg)
    with selection_doc.open("x", encoding="utf-8") as output:
        output.write(rationale)
    print(f"Selected: {ranking[0]['id']}; report: {selection_doc}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results" / "t06")
    parser.add_argument("--selection-doc", type=Path, default=ROOT / "docs" / "selection.md")
    args = parser.parse_args()
    try:
        generate(args.results.resolve(), args.selection_doc.resolve())
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
