"""Run T06 in two phases: tune and freeze on dev, then score the held-out test."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import selection
from .__main__ import read_config, read_json, write_json
from .evaluate import manifest_rows, read_manifest
from .runner import build_engine, environment, fixed_development_clip


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "docs" / "evaluation-protocol.md"
PRESET_DIR = ROOT / "configs" / "engines"
ENGINES = ("webrtc", "silero")
HARDWARE_KEYS = ("os", "cpu", "logical_cpus", "physical_memory_bytes", "python")
MEASUREMENT_FILES = (
    "vad_eval/__main__.py", "vad_eval/runner.py", "vad_eval/evaluate.py", "vad_eval/metrics.py",
    "vad_engines/webrtc_engine.py", "vad_engines/silero_engine.py", "vad_engines/model_asset.py",
    "requirements-engines.txt",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cli(subcommand, manifest, split, output, *extra):
    command = [sys.executable, "-m", "vad_eval", subcommand, "--manifest", str(manifest),
               "--split", split, "--output", str(output), *map(str, extra)]
    subprocess.run(command, check=True, cwd=ROOT)


def load_candidates():
    configs = [read_config(path) for path in sorted(PRESET_DIR.glob("*.json"))]
    if len(configs) != 8 or len({config["id"] for config in configs}) != 8:
        raise ValueError("Expected eight unique protocol presets")
    expected = {"webrtc": ("mode", {0, 1, 2, 3}), "silero": ("threshold", {0.35, 0.50, 0.65, 0.80})}
    for engine, (key, values) in expected.items():
        family = [config for config in configs if config["engine"] == engine]
        if len(family) != 4 or {config["settings"].get(key) for config in family} != values:
            raise ValueError(f"Preset settings for {engine} do not match the protocol")
    if any(not config["id"].isascii() or not config["id"].replace("-", "").isalnum() for config in configs):
        raise ValueError("Preset IDs must consist of ASCII letters, digits, and hyphens")
    return configs


def candidate_paths(root, split, candidate):
    directory = root / "raw" / split / candidate
    return directory, directory / "trace.json", directory / "evaluation.json", directory / "benchmark.json"


def load_result(root, split, config):
    directory, _, evaluated, benchmark = candidate_paths(root, split, config["id"])
    return {
        "id": config["id"], "config": config, "directory": directory,
        "evaluation": read_json(evaluated), "benchmark": read_json(benchmark),
    }


def measurement_identity(item, digest, split, warmup_clip):
    """Verify a candidate used the frozen inputs and the required settings."""
    ev, bench, config = item["evaluation"], item["benchmark"], item["config"]
    if any(record["configuration"] != config or record["manifest_sha256"] != digest
           or record["split"] != split for record in (ev, bench)):
        raise ValueError("Measurement input or configuration differs from the expected run")
    paced = ev["paced_check"]
    if ev["warmup_clip"] != warmup_clip or (split == "dev" and (
        not paced or paced["id"] != warmup_clip or not paced["decisions_stable"]
    )):
        raise ValueError("Development paced decisions did not match the simulated trace")
    rows = bench["runs"]
    if len(rows) != 3 or any(run["warmup_clip"] != warmup_clip for run in rows):
        raise ValueError("Three benchmark runs and the fixed development warm-up are required")
    if bench["group"] != {"condition": None, "noise_type": None, "snr_target_db": None}:
        raise ValueError("Detector selection requires the full-split benchmark")
    if ev["environment"] != bench["environment"]:
        raise ValueError("Trace and benchmark used different environments")
    if bench["environment"]["engine_runtime"].get("threads") != 1:
        raise ValueError("Both experimental adapters must report one engine thread")
    return {
        "host": {key: bench["environment"][key] for key in HARDWARE_KEYS},
        "workload": rows[0]["workload_ids"],
        "memory_metric": bench["peak_memory_metric"],
    }


def evaluate_candidate(manifest, root, split, config_path, digest, warmup_clip):
    config = read_config(config_path)
    directory, trace, evaluated, benchmark = candidate_paths(root, split, config["id"])
    directory.mkdir(parents=True, exist_ok=False)
    print(f"{split}: {config['id']} — trace, evaluation, benchmark", flush=True)
    cli("trace", manifest, split, trace, "--config", config_path)
    cli("evaluate", manifest, split, evaluated, "--trace", trace)
    cli("benchmark", manifest, split, benchmark, "--config", config_path)
    item = load_result(root, split, config)
    return item, measurement_identity(item, digest, split, warmup_clip)


def rule_identity():
    return {"protocol_sha256": sha(PROTOCOL), "selection_code_sha256": sha(Path(selection.__file__))}


def measurement_fingerprint():
    return {name: sha(ROOT / name) for name in MEASUREMENT_FILES}


def run_dev(manifest, content, digest, root):
    dev_dir = root / "raw" / "dev"
    if dev_dir.exists() or (root / "freeze.json").exists():
        raise FileExistsError("Development evidence or freeze already exists; use a fresh results directory")
    configs = load_candidates()
    warmup, _ = fixed_development_clip(content)
    snapshot_dir = root / "config-snapshot"
    snapshot_dir.mkdir(parents=True, exist_ok=False)
    write_json(root / "measurement-start.json", measurement_fingerprint())
    for config in configs:
        write_json(snapshot_dir / f"{config['id']}.json", config)

    records, identity = [], None
    for config in configs:
        item, current = evaluate_candidate(manifest, root, "dev", snapshot_dir / f"{config['id']}.json", digest, warmup)
        if identity is not None and current != identity:
            raise ValueError("Development candidates did not use the same workload and host")
        identity = current
        records.append(item)

    rankings = {
        engine: selection.rank_candidates([item for item in records if item["config"]["engine"] == engine])
        for engine in ENGINES
    }
    evidence = {
        item["id"]: {
            "config_sha256": sha(snapshot_dir / f"{item['id']}.json"),
            "trace_sha256": sha(item["directory"] / "trace.json"),
            "evaluation_sha256": sha(item["directory"] / "evaluation.json"),
            "benchmark_sha256": sha(item["directory"] / "benchmark.json"),
        }
        for item in records
    }
    freeze_path = root / "freeze.json"
    write_json(freeze_path, {
        "schema": 1, "manifest_sha256": digest, **rule_identity(),
        "warmup_clip": warmup, "host": identity["host"], "development_rankings": rankings,
        "selected": {engine: rankings[engine][0]["id"] for engine in ENGINES},
        "evidence": evidence,
    })
    with (root / "freeze.sha256").open("x", encoding="ascii") as sidecar:
        sidecar.write(f"{sha(freeze_path)}  freeze.json\n")
    print(f"Frozen development selections: {read_json(freeze_path)['selected']}", flush=True)


def verify_freeze(root, digest):
    path = root / "freeze.json"
    if (root / "freeze.sha256").read_text(encoding="ascii").split() != [sha(path), path.name]:
        raise ValueError("Freeze checksum mismatch")
    freeze = read_json(path)
    if freeze["schema"] != 1 or freeze["manifest_sha256"] != digest or any(
        freeze[key] != value for key, value in rule_identity().items()
    ):
        raise ValueError("Manifest or experiment rule differs from the development freeze")
    rankings = {}
    configs = load_candidates()
    if set(freeze["evidence"]) != {config["id"] for config in configs}:
        raise ValueError("The freeze must cover all eight development candidates")
    for engine in ENGINES:
        records = []
        for config in configs:
            if config["engine"] != engine:
                continue
            candidate = config["id"]
            snapshot = root / "config-snapshot" / f"{candidate}.json"
            _, trace, evaluated, benchmark = candidate_paths(root, "dev", candidate)
            for kind, file in (("config", snapshot), ("trace", trace), ("evaluation", evaluated),
                               ("benchmark", benchmark)):
                if sha(file) != freeze["evidence"][candidate][f"{kind}_sha256"]:
                    raise ValueError(f"Development {kind} changed after the freeze: {candidate}")
            if read_config(snapshot) != config:
                raise ValueError(f"Preset changed after the development freeze: {candidate}")
            item = load_result(root, "dev", config)
            identity = measurement_identity(item, digest, "dev", freeze["warmup_clip"])
            if identity["host"] != freeze["host"]:
                raise ValueError(f"Unexpected host for frozen development evidence: {candidate}")
            records.append(item)
        rankings[engine] = selection.rank_candidates(records)
    if rankings != freeze["development_rankings"] or any(
        freeze["selected"][engine] != rankings[engine][0]["id"] for engine in ENGINES
    ):
        raise ValueError("Frozen tuning selections do not match the recorded development evidence")
    return freeze


def bind_measurements(root, digest):
    """Seal the exact code and winner runtimes before loading held-out audio."""
    freeze = verify_freeze(root, digest)
    fingerprint = measurement_fingerprint()
    start = root / "measurement-start.json"
    if not (root / "raw" / "test").exists() and not (root / "test-complete.json").exists():
        if start.exists():
            if read_json(start) != fingerprint:
                raise ValueError("Measurement code changed during development")
        else:
            # The first dev run preceded this checkpoint. Bind it only if every
            # measurement source file predates the original preset snapshots.
            snapshots = (root / "config-snapshot").glob("*.json")
            started = min(path.stat().st_mtime_ns for path in snapshots)
            if any((ROOT / name).stat().st_mtime_ns > started for name in MEASUREMENT_FILES):
                raise ValueError("Cannot bind development evidence to unchanged measurement sources")
        runtimes = {}
        for engine, candidate in freeze["selected"].items():
            config = read_config(root / "config-snapshot" / f"{candidate}.json")
            existing = load_result(root, "dev", config)["benchmark"]["environment"]
            current = environment(build_engine(config["factory"], config.get("settings", {})))
            if current != existing:
                raise ValueError(f"Winner's runtime or host changed since development: {engine}")
            runtimes[engine] = existing
        write_json(root / "measurement-lock.json", {
            "freeze_sha256": sha(root / "freeze.json"), "measurement_files": fingerprint,
            "winner_environments": runtimes,
            "code_baseline": "start-of-development fingerprints" if start.exists() else
            "development-start timestamp guard plus pre-test fingerprints",
        })
    else:
        raise ValueError("Do not bind or change a freeze after the held-out run")
    print("Measurement code and both winner runtimes locked before held-out access.", flush=True)


def verify_measurement_lock(root, freeze, *, check_runtime=False):
    path = root / "measurement-lock.json"
    lock = read_json(path)
    if lock["freeze_sha256"] != sha(root / "freeze.json") or lock["measurement_files"] != measurement_fingerprint():
        raise ValueError("Measurement implementation or development freeze changed")
    for engine, candidate in freeze["selected"].items():
        config = read_config(root / "config-snapshot" / f"{candidate}.json")
        existing = load_result(root, "dev", config)["benchmark"]["environment"]
        if lock["winner_environments"][engine] != existing:
            raise ValueError(f"Measurement lock differs from the development runtime: {engine}")
        if check_runtime and environment(build_engine(config["factory"], config.get("settings", {}))) != existing:
            raise ValueError(f"Winner's runtime changed since development: {engine}")
    return sha(path)


def group_id(condition, noise, snr):
    return "-".join(map(str, (value for value in (condition, noise, snr) if value is not None)))


def benchmark_conditions(manifest, config_path, item, digest):
    directory = item["directory"] / "conditions"
    directory.mkdir()
    for group in item["evaluation"]["groups"]:
        condition, noise, snr = (group.get(key) for key in ("condition", "noise_type", "snr_target_db"))
        name = group_id(condition, noise, snr)
        args = ["--condition", condition]
        if noise is not None:
            args += ["--noise-type", noise]
        if snr is not None:
            args += ["--snr", str(snr)]
        output = directory / f"{name}.json"
        print(f"test: {item['id']} — benchmark {name}", flush=True)
        cli("benchmark", manifest, "test", output, "--config", config_path, *args)
        measured = read_json(output)
        if (measured["group"] != {"condition": condition, "noise_type": noise, "snr_target_db": snr}
                or measured["manifest_sha256"] != digest or measured["split"] != "test"
                or measured["configuration"] != item["config"]
                or measured["environment"] != item["benchmark"]["environment"]
                or measured["peak_memory_metric"] != item["benchmark"]["peak_memory_metric"]):
            raise ValueError(f"Unexpected condition benchmark metadata: {name}")
        expected = [
            clip["id"] for clip in item["evaluation"]["clips"]
            if clip["condition"] == condition and (noise is None or clip["noise_type"] == noise)
            and (snr is None or clip["snr_target_db"] == snr)
        ]
        if len(measured["runs"]) != 3 or any(
            run["workload_ids"] != expected or run["warmup_clip"] != item["benchmark"]["runs"][0]["warmup_clip"]
            for run in measured["runs"]
        ):
            raise ValueError(f"Unexpected condition benchmark workload: {name}")


def run_test(manifest, content, digest, root):
    freeze = verify_freeze(root, digest)
    if (root / "raw" / "test").exists():
        raise FileExistsError("Held-out outputs already exist; do not rerun tuning against exposed test data")
    lock_sha = verify_measurement_lock(root, freeze, check_runtime=True)
    if fixed_development_clip(content)[0] != freeze["warmup_clip"]:
        raise ValueError("The warm-up clip differs from the development freeze")
    # Staging is discarded on failure; the same development freeze can be reused.
    with TemporaryDirectory(prefix=".test-stage-", dir=root / "raw") as temp:
        stage = Path(temp)
        collect_test(manifest, content, digest, root, stage, freeze, lock_sha)
        (stage / "raw" / "test").rename(root / "raw" / "test")
        (stage / "test-complete.json").rename(root / "test-complete.json")
    print(f"Held-out measurements complete: {root}", flush=True)


def collect_test(manifest, content, digest, root, stage, freeze, lock_sha):
    # This is the first point in the workflow where test inputs are used.
    expected = list(manifest_rows(content, "test"))
    records, identity = [], None
    for engine in ENGINES:
        config_path = root / "config-snapshot" / f"{freeze['selected'][engine]}.json"
        item, current = evaluate_candidate(manifest, stage, "test", config_path, digest, freeze["warmup_clip"])
        if current["host"] != freeze["host"] or current["workload"] != expected or (
            identity is not None and identity != current
        ):
            raise ValueError("Held-out measurements do not share the frozen hardware and workload")
        identity = current
        records.append((item, config_path))
    for item, config_path in records:
        benchmark_conditions(manifest, config_path, item, digest)
    evidence = {
        file.relative_to(stage).as_posix(): sha(file)
        for item, _ in records
        for file in sorted(item["directory"].rglob("*.json"))
    }
    if verify_measurement_lock(root, freeze) != lock_sha:
        raise ValueError("Measurement lock changed during held-out scoring")
    write_json(stage / "test-complete.json", {
        "schema": 1, "manifest_sha256": digest, "freeze_sha256": sha(root / "freeze.json"),
        "measurement_lock_sha256": lock_sha,
        "ranking": selection.rank_candidates([item for item, _ in records]),
        "evidence": evidence,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("dev", "bind", "test"))
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "prepared" / "manifest.json")
    parser.add_argument("--results", type=Path, default=ROOT / "results" / "t06")
    args = parser.parse_args()
    try:
        manifest = args.manifest.resolve()
        content, digest = read_manifest(manifest)
        root = args.results.resolve()
        if args.phase == "bind":
            bind_measurements(root, digest)
        else:
            run = run_dev if args.phase == "dev" else run_test
            run(manifest, content, digest, root)
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
