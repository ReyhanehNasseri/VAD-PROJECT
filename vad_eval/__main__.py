"""Command-line interface: capture traces, evaluate, or benchmark."""

import argparse
import contextlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

from .evaluate import evaluate, read_manifest
from .runner import benchmark_group, benchmark_rows, benchmark_worker, trace_run


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, result):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(result, output, allow_nan=False, indent=2)
        output.write("\n")


def read_config(path):
    config = read_json(path)
    if not isinstance(config, dict) or any(
        not isinstance(config.get(key), str) or not config[key].strip()
        for key in ("id", "engine", "version", "factory")
    ) or not isinstance(config.get("settings", {}), dict):
        raise ValueError("Configuration needs id, engine, version, factory, and optional settings object")
    return config


def benchmark(args, manifest, digest, config):
    group = benchmark_group(args.condition, args.noise_type, args.snr)
    benchmark_rows(manifest, args.split, group)
    command = [
        sys.executable, "-m", "vad_eval", "_worker", "--manifest", str(args.manifest),
        "--config", str(args.config), "--split", args.split,
    ]
    for flag, value in (("--condition", args.condition), ("--noise-type", args.noise_type),
                        ("--snr", args.snr)):
        if value is not None:
            command.extend((flag, str(value)))
    runs = []
    for _ in range(3):
        worker = subprocess.run(command, stdout=subprocess.PIPE, check=True, encoding="utf-8")
        result = json.loads(worker.stdout)
        if result["manifest_sha256"] != digest or result["configuration"] != config:
            raise ValueError("Manifest or configuration changed during the benchmark")
        if result.get("group") != group:
            raise ValueError("Benchmark worker did not use the requested workload group")
        if runs and any(result[key] != runs[0][key] for key in (
            "environment", "workload_ids", "warmup_clip", "audio_seconds", "peak_memory_metric"
        )):
            raise ValueError("Benchmark workers did not use the same workload or runtime")
        runs.append(result)
    keys = ("rtf", "cpu_seconds_per_audio_second", "peak_rss_bytes", "cold_load_ns", "warmup_ns")
    return {
        "schema": 1, "manifest_sha256": digest, "configuration": config, "split": args.split,
        "group": group, "environment": runs[0]["environment"], "peak_memory_metric": runs[0]["peak_memory_metric"],
        "median": {key: median(run[key] for run in runs) for key in keys}, "runs": runs,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("trace", "evaluate", "benchmark", "_worker"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--manifest", type=Path, required=True)
        cmd.add_argument("--split", choices=("dev", "test"), required=True)
        if name != "_worker":
            cmd.add_argument("--output", type=Path, required=True)
        if name == "evaluate":
            cmd.add_argument("--trace", type=Path, required=True)
        else:
            cmd.add_argument("--config", type=Path, required=True)
        if name in ("benchmark", "_worker"):
            cmd.add_argument("--condition", choices=("clean", "noisy_speech", "noise_only"))
            cmd.add_argument("--noise-type", choices=("fan", "rain", "traffic"),
                             help="Filter noisy_speech or noise_only by noise type")
            cmd.add_argument("--snr", type=int, help="Filter noisy_speech by target SNR in dB")
    args = parser.parse_args(argv)
    try:
        if args.command != "_worker" and args.output.exists():
            raise FileExistsError(f"Output already exists: {args.output}")
        manifest, digest = read_manifest(args.manifest)
        if args.command == "evaluate":
            result = evaluate(manifest, digest, read_json(args.trace), args.split)
        else:
            config = read_config(args.config)
            # Keep adapter logging off the worker's JSON-only stdout.
            with contextlib.redirect_stdout(sys.stderr):
                if args.command == "trace":
                    result = trace_run(args.manifest, manifest, digest, config, args.split)
                elif args.command == "benchmark":
                    result = benchmark(args, manifest, digest, config)
                else:
                    result = benchmark_worker(args.manifest, manifest, digest, config, args.split,
                                              condition=args.condition, noise_type=args.noise_type, snr=args.snr)
        if args.command == "_worker":
            print(json.dumps(result, allow_nan=False))
        else:
            write_json(args.output, result)
    except (AttributeError, ImportError, KeyError, OSError, RuntimeError, TypeError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
