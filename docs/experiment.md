# T06 — Development Freeze and Held-Out Experiment

This run uses the frozen T03 audio manifest, the T04 evaluator, the eight T05 presets, and the unchanged targets in the [evaluation protocol](evaluation-protocol.md#6-fixed-selection-rule).

## Run order

Install the [pinned runtime and local model](engines.md) and make the reviewed T03 dataset available at `data/prepared/manifest.json`. Run from the project root with a working Python interpreter:

```bash
python -m vad_eval.experiment dev
python -m vad_eval.experiment bind
python -m vad_eval.experiment test
python -m vad_eval.experiment_report
```

1. `dev` captures traces, evaluates accuracy and boundaries, and measures the complete development workload for all eight presets. It selects one configuration per engine through the fixed rule and saves `freeze.json`, its checksum, and all eight exact configuration snapshots. Every development capture includes the same paced-check clip. The runner stops if its shadow paced decisions differ from the simulated trace.
2. `bind` locks the measurement code and verifies that the two selected runtimes match the development evidence before held-out access.
3. `test` verifies the freeze, the protocol, code and runtime fingerprints, and the hashes of the development measurements and configuration snapshots before processing held-out audio. Only the two frozen settings are run on test. Full-split measurements are followed by separate condition benchmarks.
4. `experiment_report` verifies the saved evidence hashes; it does not rerun a detector or read WAVs. It writes development and test ranking CSVs, a condition CSV, error examples, the summary SVG, and `docs/selection.md`.

For reproduction, use a fresh directory with `--results` on all four commands and choose a new `--selection-doc` for report generation. The frozen development rankings and test outputs in the original results directory are preserved; the runner will not overwrite them. An interrupted held-out run can be repeated under the same unchanged freeze if no completed held-out results were published. Use a quiet machine and the same software and thread settings. Timing and working-set values can vary between equivalent runs.

## Outputs

- `results/t06/raw/{dev,test}/<preset>/trace.json`: Per-chunk predictions and processing durations; development also has the paced-input check.
- `results/t06/raw/{dev,test}/<preset>/evaluation.json`: Per-clip reference/predicted intervals, scored frames, decision events, boundary matches, and aggregate errors.
- `results/t06/raw/{dev,test}/<preset>/benchmark.json`: Three unpaced fresh-process runs for the full split.
- `results/t06/raw/test/<preset>/conditions/*.json`: Three fresh-process runs per test condition. The benchmark loads only the files in its group, plus the fixed development warm-up clip when needed. RSS includes the resident runtime and preloaded workload; it must not be added across conditions. A reported zero process CPU time can reflect timer resolution on very short workloads.
- `results/t06/freeze.json`: Development evidence fingerprints, host, rankings, and the two frozen selections. `measurement-lock.json` binds the freeze to the measurement code and runtime. `test-complete.json` records the final ranking and a fingerprint for every held-out raw artifact.
- CSV `evaluation_source` and `benchmark_source` paths are relative to `results/t06/`. Raw JSON is retained locally but excluded from Git due to its size. The CSVs, chart, freeze, and rationale can be versioned independently of the raw WAVs.

The case examples are selected from timestamped predictions and reference labels; they report observable disagreements and do not infer unverified acoustic causes.

## Recorded verification

The run evaluated eight development presets and exactly two held-out configurations, with 123 clips per split. Both held-out configurations completed all 15 condition benchmarks, with three fresh processes per condition. The report verified the freeze, measurement lock, and all 36 held-out raw artifacts. An independent recalculation from per-clip counts reproduced the reported aggregate noise-only FPR and noisy-speech FNR for both engines. All 46 unit and integration tests passed on Python 3.12.10.
