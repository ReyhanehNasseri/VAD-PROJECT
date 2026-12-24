# T06 — Detector Selection

**Selected for T07: `silero-threshold-035`.** It satisfied all predefined requirements.
It failed 0 of the four targets; `webrtc-mode-3` failed 1.

Development selected `webrtc-mode-3` and `silero-threshold-035`. The two selections were frozen before the held-out run; no other preset was evaluated on test.

See the [development freeze](../results/t06/freeze.json), [development ranking](../results/t06/development-ranking.csv), [test ranking](../results/t06/test-ranking.csv), and [all test conditions](../results/t06/test-by-condition.csv). The CSV source columns point to the raw JSON files under the results directory.

## Held-out selection

| Candidate | Noise-only FPR | Noisy FNR | Onset / offset match rate | Onset / offset p90 (ms) | Full-split RTF | Full-split peak RSS (MiB) | Failed criteria |
|---|---:|---:|---:|---:|---:|---:|---|
| `silero-threshold-035` | 0.00% | 9.75% | 100.00% / 97.50% | 146.16 / 140.17 | 0.00498 | 107.75 | None |
| `webrtc-mode-3` | 99.57% | 5.98% | 46.67% / 47.50% | 130.00 / 220.00 | 0.00018 | 78.61 | boundary_match_rates |

The [fixed rule](evaluation-protocol.md#6-fixed-selection-rule) applies the noisy FNR, boundary-match, latency, and RTF limits before ranking by noise-only FPR. If no method qualifies, the number of failed requirements comes first. Ties proceed through noisy FNR, the larger boundary latency percentile, full-split RTF, peak RSS, and then candidate ID. The code uses unrounded metrics.

## Held-out condition rollups

| Candidate | Condition | Files | Accuracy | FPR | FNR | Missed onset / offset | Wall s | CPU s | Peak RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `webrtc-mode-3` | clean | 12 | 92.85% | 7.45% | 7.10% | 0 / 0 | 0.0274 | 0.0312 | 31.08 |
| `webrtc-mode-3` | noisy_speech | 108 | 84.75% | 72.95% | 5.98% | 192 / 189 | 0.2924 | 0.2812 | 71.71 |
| `webrtc-mode-3` | noise_only | 3 | 0.43% | 99.57% | N/A | 0 / 0 | 0.0104 | 0.0156 | 27.90 |
| `silero-threshold-035` | clean | 12 | 95.25% | 16.03% | 2.94% | 1 / 2 | 0.8218 | 0.8125 | 60.22 |
| `silero-threshold-035` | noisy_speech | 108 | 90.06% | 11.13% | 9.75% | 0 / 9 | 7.4375 | 7.4219 | 100.68 |
| `silero-threshold-035` | noise_only | 3 | 100.00% | 0.00% | N/A | 0 / 0 | 0.3021 | 0.3125 | 57.02 |

The detailed CSV also reports each noise/SNR cell, each noise-only class, signed timing medians, p90 latency, extra transitions, file counts, and evaluated duration. `N/A` means the denominator or the matching population is absent, not that the value is zero.

## Error examples

The following cases are selected reproducibly from [the raw predictions](../results/t06/failure-examples.json). These are label/prediction disagreements; no acoustic cause is inferred from the numbers alone.

### `webrtc-mode-3`
- Longest contiguous noise-only false alarm: `noise-fan-ac`, 0.000–20.000 s on the scoring grid.
- Largest missed portion of a noisy reference interval: `mixed-libri-8555-292519-0003-fan-10`, 7.550–14.140 s; 2.010 s missed.
- Largest absolute error among matched noisy boundaries: `mixed-libri-4992-41797-0009-traffic-5`, offset at 7.600 s; signed error 500.00 ms.

### `silero-threshold-035`
- Longest contiguous noise-only false alarm: none in the evaluated clips.
- Largest missed portion of a noisy reference interval: `mixed-libri-8555-284447-0015-rain-0`, 2.500–6.370 s; 3.742 s missed.
- Largest absolute error among matched noisy boundaries: `mixed-libri-8555-292519-0003-rain-0`, offset at 4.680 s; signed error -424.00 ms.

## Timing and limitations

- Same host and one engine thread for both: Intel(R) Core(TM) i7-7700HQ CPU @ 2.80GHz; Windows-10-10.0.19045-SP0.
- Whole-split and condition-level resources come from three fresh processes per measurement. Peak RSS includes preloaded audio and runtime; peaks are not additive across conditions. Cold-load and warm-up are stored separately from unpaced processing.
- Paced check used the same development clip (`clean-libri-2412-153947-0014`) and both engines produced the same decisions as their own simulated traces. Primary study latency is simulated, not a microphone measurement.
- `webrtc-mode-3`: 24 checked transitions; maximum absolute difference 1.16 ms.
- `silero-threshold-035`: 8 checked transitions; maximum absolute difference 1.80 ms.
- Mixed clips share source utterances. The study is descriptive and does not establish broader performance across datasets, recording hardware, or languages.

![Held-out VAD error and latency summary](../results/t06/held-out-summary.svg)
