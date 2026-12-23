# T05 — Prepare Both Engines

**Prerequisites:** T01, T02, and T04.

## Work

- Put both implementations behind a shared contract: accept audio and return speech intervals and the times when their boundaries can be reported. Handle the internal format, frame packing, and input conversion as required by each engine.
- Record library versions, the model ID, sample rate, frame length, and relevant settings such as sensitivity, thresholds, and trailing-silence rules. Reset processing state between independent files.
- If the existing interface only returns results after processing the entire file, measure decision times through the frame-by-frame processing path. Do not infer when decisions were available from whole-file output labels.

**Suggested deliverables:** Two runnable engines, versioned dependencies, and basic smoke tests.

**Acceptance criteria:** Both engines run on sample inputs and produce valid output that the same evaluator can consume. Each engine's settings are traceable in the output or run log.
