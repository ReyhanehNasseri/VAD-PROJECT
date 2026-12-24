# Shared VAD Evaluator — T04

The evaluator implements the [evaluation protocol](evaluation-protocol.md). It uses Python 3.10+ and the standard library. Installing a detector is not required to run the evaluator tests. The [T05 adapter guide](engines.md) covers setup and versioned configurations; detector results and ranking belong to T06.

## Run the tools

From the project root, use a working Python interpreter (verified with Python 3.12.10). Replace `python` with its absolute path if Windows resolves it to the Microsoft Store alias.

```bash
python -m unittest discover -s tests -p "test_vad_*.py" -v
```

The following commands are the workflow for an actual detector once its T05 adapter and configuration are available. `config.json` is a placeholder for that configuration. The first clean recording in the frozen development manifest is automatically selected for warm-up and the paced-input check, so both detectors use the same clip. Output files are created only at new paths.

```bash
python -m vad_eval trace --manifest data/prepared/manifest.json --split dev --config config.json --output dev-trace.json
python -m vad_eval evaluate --manifest data/prepared/manifest.json --split dev --trace dev-trace.json --output dev-evaluation.json
python -m vad_eval benchmark --manifest data/prepared/manifest.json --split dev --config config.json --output dev-benchmark.json
```

- **Trace:** Saves measured per-chunk processing time and speech decisions. The simulator and paced check both start after the fixed warm-up, with engine state reset. Development traces always include a paced run and the signed difference from simulated decision availability at each boundary. A difference is reported only if both runs produce identical decisions. Test traces are not played in paced mode and still warm up using only development audio.
- **Evaluate:** Requires exactly one trace for each clip in the named split and verifies the manifest digest. Saves reference and predicted intervals, raw chunk timings and decision events, frame counts, individual matches and unmatched boundaries, and pooled metrics. Missing ratios or latency statistics are JSON `null`. The code never reads WAV files when evaluating an existing trace.
- **Benchmark:** Launches three fresh processes with the same ordered workload and the fixed development-only warm-up clip. Each run preloads and checks the WAVs before measuring model or library initialization, warm-up, and unpaced processing separately. The timed loop includes chunk slicing, padding, conversion in the adapter, and inference. It records wall time, process CPU time, host and engine metadata, and lifetime peak process RSS, which includes the loaded audio, runtime, and model. On Windows, the memory metric is `PeakWorkingSetSize`. Raw runs and medians are retained.

Use the frozen `human_review_declared` manifest, not `data/preview/`. The runner checks the supplied manifest sidecar when present and checks the SHA-256 of every WAV it reads. Hold out the test split until T06 after configuration selection on development data.

## Adapter contract for T05

A configuration object has string fields `id`, `engine`, `version`, and `factory`, plus an optional `settings` object. The factory is a trusted, local `module:function` callable that receives `settings` and returns an object with:

- `chunk_samples`: Fixed number of samples per call.
- `reset()`: Clear state at each independent clip without reloading the engine.
- `classify(pcm: bytes) -> bool`: Consume one complete chunk of little-endian 16-bit signed mono PCM at 16 kHz and immediately return whether it contains speech. Do required engine conversion inside this call. The runner zero-pads the final chunk, but its arrival and interval end remain tied to the original clip length.
- `metadata() -> dict`: Return stable runtime details without running inference. Include effective thread count (`threads`, a positive integer) or explain why that count could not be set or verified (`thread_limit_reason`, a nonempty string). Include model and runtime IDs when applicable. Configure a single engine thread where supported.

The evaluated raw detectors both have causal per-chunk output. The harness estimates a transition at the start of the first chunk whose label changes and records availability at that chunk's simulated processing end. It does not invent transitions at file edges. A detector with additional lookahead or backdating would need a richer event contract before use; it must not encode such events as immediate chunk labels.

## Verification

All 24 unit and integration tests passed on Windows with Python 3.12.10. They use synthetic data and deterministic fake decisions and cover known FPR/FNR values, midpoint alignment, incomplete final cells and chunks, noise-only and missing ratios, ordered boundary matching and ties, signed early/late results, queued processing, paced-input validation, frozen-manifest checks, and the three-process benchmark. The SHA-256 of the actual frozen manifest and its 123 development entries were also verified. No project WAVs were evaluated or benchmarked in T04.
