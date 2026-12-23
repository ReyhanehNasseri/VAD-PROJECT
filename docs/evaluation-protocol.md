# VAD Evaluation Protocol — T02, Version 1

This protocol was written before the test set was built and does not present experimental results. The current plan assumes use of an existing library or model, as described in the [scope document](scope.md).

## 1. Research Question and Comparison Design

Given the same audio input in noisy conditions, which detects speech with fewer errors while keeping latency and resource use acceptable: WebRTC or Silero? Both use the same input pipeline and evaluator. Save the model or library version, settings, data ID, generation seed, run command, and measurement environment with the results.

## 2. Data and Splits

| Item | Minimum Plan |
|---|---|
| Clean speech | 8 distinct speakers; 3 independent clips of 10 to 20 seconds per speaker, each with at least two speech segments and silence at the start and end |
| Development and test splits | 4 speakers and 12 clean clips in each split; split before cutting clips or mixing in noise, grouping by speaker and original recording |
| Noisy speech | Versions of each clean clip mixed with three types of non-speech noise (fan/ventilation, rain, and traffic with no audible speech) at SNRs of 0, 5, and 10 dB; at least 108 noisy files per split |
| Noise without speech | At least one independent source clip of each type per split; 3 files of 10 to 20 seconds in development and 3 files in test; no original noise recording is shared across splits |

- Practical options for T03: record speech with informed consent for research use, or select a licensed public source with speaker IDs. Do not include volunteer recordings in the deliverable unless redistribution is permitted. These counts are minimums for the design, not claims about availability or statistical adequacy.
- Convert the input audio to mono, 16 kHz, 16-bit PCM. WebRTC receives the PCM samples; Silero receives the same samples rescaled to `float32`. Do not apply normalization or noise reduction specific to either method.
- Record human-reviewed labels for clean speech as `[start_sample, end_sample)` intervals. Mark boundaries by listening, using the waveform as an aid. Breathing, coughing, and noise without speech do not count as speech. Review at least 3 clean clips from each split a second time. Record and resolve ambiguities before freezing the dataset. Do not substitute labels from either engine for the reference labels.
- To generate noisy speech, add noise of the same duration and calculate its gain from speech and noise power **at reference speech samples**: `gain = sqrt(Pspeech / (Pnoise × 10^(SNR/10)))`. If the mix risks clipping, apply a single gain to the entire mixed signal. Keep the label times unchanged. Record the seed `2026`, the original recording and noise IDs, the cut point, the target and actual SNR, and the duration.
- Derived noisy clips are not statistically independent. This minimum experiment is descriptive: report the numbers of speakers and independent recordings and the duration of each category. Do not generalize the results to all languages, noise conditions, or hardware.
- After building the dataset, freeze the `manifest` and test labels. Do not use test results to tune the engines, revise the metrics, or change the selection rule.

## 3. Engines and Tuning

| Engine | Input Path and Development Options |
|---|---|
| WebRTC VAD | 20 ms frames at 16 kHz; four candidates with modes 0, 1, 2, and 3 |
| Silero VAD | Stateful processing of 512-sample chunks (32 ms at 16 kHz); four probability thresholds: `0.35`, `0.50`, `0.65`, `0.80` |

- Label each Silero chunk using its probability and a fixed threshold, not the whole-file interval extraction function. Do not apply external post-processing or additional smoothing to either engine; preserve each engine's built-in behavior. Reset the model or state between files. Zero-pad any final partial chunk and limit its output to the actual file duration; do not record that chunk's decision before the end of the file is reached.
- Tune each engine on the development split using **the same rule as in Section 6**. Run only the selected configuration for each engine on the test split. Record the exact version and model ID in T05. If the version does not support this protocol, document any change before evaluating the test split.

## 4. Detection Error and Latency Evaluation

- **Shared timeline:** Use a 10 ms grid. For both the reference and prediction, label each cell according to its midpoint. Exclude any final partial cell from frame-level metrics. Compare boundaries using the original interval times, not the 10 ms grid.
- **Frame-level error:** `Accuracy = (TP+TN)/(TP+TN+FP+FN)`, `FPR = FP/(FP+TN)`, and `FNR = FN/(FN+TP)`. Sum the counts within each category before computing ratios. Record `N/A` if a denominator is zero. FPR is the primary metric for noise-only audio. Report results for clean speech, for each combination of noise type and SNR, and for each noise-only type. Also compute the aggregate noisy-speech result for the selection rule.
- **Boundary matching:** Match onsets and offsets separately, within the same file, one to one and in chronological order, using a ±500 ms window. First maximize the number of matches, then minimize the sum of absolute differences in boundary times. If both criteria tie, give priority to the earlier matches in chronological order. An unmatched reference boundary is a miss; an unmatched predicted boundary is an extra boundary. A file edge is not an observed transition and is not evaluated as an onset or offset.
- **Two timing measures per boundary:** `boundary error = estimated boundary time − reference time`; `decision latency = time the decision became available − reference time`. For latency measurements across the dataset, simulate audio arriving at its natural rate, but use a monotonic clock to measure the actual time spent processing and producing output for each chunk: `chunk processing end time = max(chunk arrival end time, previous chunk processing end time) + chunk processing duration`. A boundary's decision time is the processing end time of the chunk that made the decision available. This accounts for waiting for the next chunk or any processing backlog. To check the simulation, also run a fixed sample from the development split with actual paced audio input and record the difference. The paper's primary latency metric is decision latency with simulated audio arrival, not latency measured on a microphone or a physical device.
- For each boundary type, report counts of matched, missed, and extra boundaries, the median signed boundary error, the median signed decision latency, and the 90th percentile of non-negative decision latency (`max(0, delay)`, using the nearest-rank method). Boundaries reported early retain their signed errors; failed detections are not assigned zero or silently omitted.

## 5. Speed and Resource Use

- The speed test is separate from the paced-input test: process all chunks without artificial waits. Load inputs before timing, but include the conversion from standard PCM to the engine's internal representation in the timed path.
- Run the SDK and model locally. Record the operating system, CPU, RAM, environment and library versions, and thread count. Run both engines on the same machine and CPU, using a single engine thread if supported and without deliberately running other workloads at the same time. If the thread count cannot be limited, report the count or the limitation.
- The proposed reference environment is the machine used for this session: Windows 10 Pro N 64-bit (build 19045), Intel Core i7-7700HQ (4 cores, 8 logical threads), and 15.9 GiB RAM. These specifications were read from the system; neither a working Python environment nor benchmark execution has been verified. If the test machine changes, run both engines on the new machine under the same conditions.
- Run each method three times independently, in a separate process each time. Record cold load time separately, use a fixed warm-up input outside the timed portion, and then run the same files in a fixed order. Report the median wall-clock time per second of audio (RTF), CPU time per second of audio, and peak process RSS. RSS includes the runtime and model. If the operating system tool supplies a substitute metric, record its name and what it measures.

## 6. Fixed Selection Rule

These thresholds are **project targets**, not industry standards. First, evaluate each candidate against these four criteria on the split appropriate to the decision (development for tuning, test for final selection):

1. Aggregate FNR for noisy speech must be at most **15%**.
2. For noisy speech, at least **80%** of reference boundaries of each type must be matched (onsets and offsets separately).
3. The 90th percentile of non-negative decision latency for noisy speech must be at most **350 ms** for both onsets and offsets.
4. The median RTF for processing without waits on the target machine must be at most **1**.

- Among candidates that meet all criteria, prefer the lower **aggregate noise-only FPR**. Break ties, in order, by lower noisy-speech FNR, a lower maximum of the onset and offset latency percentiles, lower RTF, lower RSS, and finally candidate ID in lexicographic order. Compare raw values before rounding.
- If no candidate meets all the criteria, report that no method meets all the project targets. For the deliverable, select the candidate that fails the fewest criteria and break ties using the same order above. A criterion does not pass if its value cannot be computed. A missing ranking metric ranks below a computed value.
- Freeze the rule, thresholds, and configurations before the first test run. If the development pilot requires a change, record the change and its rationale under version control and keep the test split unseen.

## 7. Reproducible Outputs

For each file, the raw output includes the data and configuration IDs, labels and predicted intervals, decision events and logged times, error counts, and noise category. Alongside the tables, record the data inventory and how to access the data legally, configuration versions, model file version and ID, the environment, and the command to regenerate the tables. This specifies the delivery format for later stages; running the experiment is not part of T02.
