# T02 — Review Sources and Design the Experiment

**Prerequisites:** T01.

## Work

- Use official documentation and verifiable scientific sources to document the principles, limitations, settings, and processing steps of both methods. Keep an identifier or link for each source.
- Define the conditions: clean speech, noisy speech at several specified levels, and noise without speech. Before final testing, record the minimum number of files, noise types, SNR levels, and how the data will be split.
- Specify the evaluation time axis, labeling method, alignment rules, metric definitions, and how resource usage will be measured.
- Record the selection rule in advance: prioritize reducing false speech detections caused by noise, with acceptable limits for missed speech and latency. Set numeric thresholds or the comparison rule before seeing the final test results.

**Suggested deliverables:** `docs/references.md` and `docs/evaluation-protocol.md`.

**Acceptance criteria:** Another person can tell what is being compared, with which data and settings, in which environment, and under what rule. The selection criterion or priority does not change after the test results are seen.
