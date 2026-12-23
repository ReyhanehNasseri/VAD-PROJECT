# T04 — Build the Shared Evaluation Tool

**Prerequisites:** T02.

## Work

- Compare reference labels and engine output on a shared timeline according to the protocol. Calculate TP/TN/FP/FN counts, overall accuracy, `FPR = FP/(FP+TN)`, and `FNR = FN/(FN+TP)`. When the denominator is zero, report the metric as “unavailable,” not zero.
- Record two separate timestamps: **the estimated boundary time** and **the time when the decision can actually be reported during frame-by-frame processing, accounting for buffering and lookahead**. Specify the interval-matching rules and the sign convention for early and late boundaries. Count missed and extra boundaries separately and do not treat them as zero latency.
- Measure wall-clock time and its ratio to audio duration, CPU time, and peak process memory in the documented environment. Report cold-load time separately from processing time after warm-up.

**Suggested deliverables:** The evaluator, a timing and resource logger, machine-readable output, and small tests.

**Acceptance criteria:** Tests with known expected results pass for FPR/FNR, noise-only input, early and late boundaries, a missed segment, and frame alignment. Save raw output so the metrics can be checked.
