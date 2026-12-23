"""Replay measured chunk traces and produce auditable per-file and grouped metrics."""

import hashlib
import json
from collections import defaultdict

from .metrics import NS_PER_SAMPLE, boundary_summary, frame_counts, intervals, match_boundaries, rates


def read_manifest(path):
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    manifest = json.loads(payload)
    if manifest.get("schema") != 1 or manifest.get("review_status") != "human_review_declared":
        raise ValueError("A reviewed schema-1 manifest is required; preview data is not suitable")
    sidecar = path.with_suffix(".sha256")
    if sidecar.exists() and sidecar.read_text(encoding="ascii").split() != [digest, path.name]:
        raise ValueError("Manifest checksum does not match the frozen sidecar")
    return manifest, digest


def manifest_rows(manifest, split):
    rows = [row for row in manifest["items"] if row["split"] == split]
    by_id = {row["id"]: row for row in rows}
    if not rows or len(by_id) != len(rows):
        raise ValueError(f"Missing or duplicate manifest entries for split {split}")
    return by_id


def replay(total_samples, chunks):
    """Derive intervals and separate estimated and available boundary times."""
    start = previous_end_ns = 0
    active = None
    predicted, transitions, measurements = [], {"onset": [], "offset": []}, []
    for chunk in chunks:
        end, elapsed, speech = chunk["end_sample"], chunk["processing_ns"], chunk["speech"]
        if (type(end) is not int or not start < end <= total_samples
                or type(elapsed) is not int or elapsed < 0 or type(speech) is not bool):
            raise ValueError("Chunk must advance within the audio and provide duration and speech flag")
        arrival = end * NS_PER_SAMPLE
        finished = max(arrival, previous_end_ns) + elapsed
        measurements.append({
            "start_sample": start,
            "end_sample": end,
            "speech": speech,
            "processing_ns": elapsed,
            "arrival_end_ns": arrival,
            "decision_ready_ns": finished,
        })
        if speech and active is None:
            active = start
            if start > 0:
                transitions["onset"].append((start, finished))
        elif not speech and active is not None:
            predicted.append((active, start))
            active = None
            transitions["offset"].append((start, finished))
        start, previous_end_ns = end, finished
    if start != total_samples:
        raise ValueError("Trace does not cover the full clip (including the final partial chunk)")
    if active is not None:
        predicted.append((active, total_samples))
    return predicted, transitions, measurements


def evaluate_clip(row, chunks):
    total = row["num_samples"]
    if row["sample_rate_hz"] != 16_000 or type(total) is not int or total <= 0:
        raise ValueError("The manifest must describe nonempty audio at 16 kHz")
    ref = intervals([(x["start_sample"], x["end_sample"]) for x in row["speech_ranges"]], total)
    pred, events, measured = replay(total, chunks)
    counts = frame_counts(total, ref, pred)
    boundary = {
        "onset": match_boundaries([start for start, _ in ref if start > 0], events["onset"]),
        "offset": match_boundaries([end for _, end in ref if end < total], events["offset"]),
    }
    return {
        "id": row["id"],
        "split": row["split"],
        "condition": row["condition"],
        "noise_type": row["noise_type"],
        "snr_target_db": row["snr_target_db"],
        "num_samples": total,
        "reference_intervals": ref,
        "predicted_intervals": pred,
        "decision_events": {key: [{"estimated_sample": sample, "decision_ns": ns} for sample, ns in values]
                            for key, values in events.items()},
        "chunks": measured,
        "counts": counts,
        "rates": rates(counts),
        "boundaries": boundary,
        "boundary_summary": {key: boundary_summary(value) for key, value in boundary.items()},
    }


def evaluate(manifest, digest, trace, split):
    by_id = manifest_rows(manifest, split)
    metadata = trace.get("configuration")
    if (trace.get("schema") != 1 or trace.get("split") != split
            or trace.get("manifest_sha256") != digest
            or not isinstance(metadata, dict)
            or any(not isinstance(metadata.get(key), str) or not metadata[key].strip()
                   for key in ("id", "engine", "version"))):
        raise ValueError("Trace must identify the configuration, manifest digest, and selected split")
    clips = trace["clips"]
    traces = {clip["id"]: clip["chunks"] for clip in clips}
    if len(traces) != len(clips) or traces.keys() != by_id.keys():
        raise ValueError("Trace IDs must cover the selected split exactly once")
    outputs, groups = [], defaultdict(list)
    for clip_id, row in by_id.items():
        output = evaluate_clip(row, traces[clip_id])
        outputs.append(output)
        condition = row["condition"]
        groups[(condition, row["noise_type"], row["snr_target_db"])].append(output)
        if condition in ("noisy_speech", "noise_only"):
            groups[(condition, None, None)].append(output)

    summaries = []
    for (condition, noise, snr), items in groups.items():
        counts = {key: sum(item["counts"][key] for item in items) for key in ("tp", "tn", "fp", "fn")}
        boundaries = {}
        for kind in ("onset", "offset"):
            pooled = {key: [entry for item in items for entry in item["boundaries"][kind][key]]
                      for key in ("matches", "missed", "extra")}
            summary = boundary_summary(pooled)
            total = summary["matched"] + summary["missed"]
            summary["match_rate"] = summary["matched"] / total if total else None
            boundaries[kind] = summary
        summaries.append({
            "condition": condition,
            "noise_type": noise,
            "snr_target_db": snr,
            "clips": len(items),
            "audio_seconds": sum(item["num_samples"] for item in items) / 16_000,
            "counts": counts,
            "rates": rates(counts),
            "boundaries": boundaries,
        })
    return {
        "schema": 1,
        "manifest_sha256": digest,
        "configuration": metadata,
        "split": split,
        "environment": trace.get("environment"),
        "cold_load_ns": trace.get("cold_load_ns"),
        "warmup_clip": trace.get("warmup_clip"),
        "warmup_ns": trace.get("warmup_ns"),
        "paced_check": trace.get("paced_check"),
        "groups": summaries,
        "clips": outputs,
    }
