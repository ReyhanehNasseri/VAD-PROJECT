# T06 — Run the Final Experiment and Select an Engine

**Prerequisites:** T03, T04, and T05.

## Work

- Choose settings using only the tuning data, then record and freeze them before testing. Run both engines on the test split using identical data, hardware, and evaluation methods. Record the processing thread count for each run.
- Report accuracy, FPR/FNR, processing time, CPU time, memory usage, and speech onset and offset latency for each condition. For noise-only input, report FPR and mark FNR as unavailable. Include the file count or evaluated duration and the number of missed boundaries alongside the results.
- Examine examples of noise misclassified as speech, missed speech, and incorrect boundaries. Select the algorithm using the predefined rule and the evidence. If neither meets the criteria, explain why and report the trade-off.

**Suggested deliverables:** `results/` for raw output, tables, and charts; `docs/selection.md` for the rationale.

**Acceptance criteria:** Each key figure can be reproduced from a specific raw output. Any differences in data, timing methods, or settings are disclosed. The selection rationale cites the results and the selection rule.
