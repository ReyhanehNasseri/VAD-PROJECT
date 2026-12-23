# VAD Dataset Preparation — T03

## Status and final review

- **T03 is complete.** The user recorded listening-based review of 24 speech files and six noise files in `inventory.reviewed.json`. All 24 speech files received a second review, and the annotated intervals changed in two clips.
- The final dataset is in `prepared/`. Use `prepared/manifest.json`, marked `human_review_declared`, for evaluation rather than `preview/manifest.json`. The frozen manifest SHA-256 is `7fded0dd135c7eb8bb6c0a6db275e89faf71fbf2c7d8f03bcc33709e7dfc8b81`. Split counts, agreement with the reviewed annotations, SNR, source and speaker separation, and checksums for all 246 WAV files were verified.
- Original files in `sounds/` were not modified. Twelve test clips came from the local `test-clean` package and twelve development clips from the LibriSpeech mirror. The [selection list](speech-selection.csv) has four speakers and twelve distinct chapters per split. Chapter IDs identify source groups; independence of physical recording sessions was not verified.
- The 24 speech and six noise files were converted to mono 16 kHz WAV. Preliminary speech labels came from pinned word alignments, merging gaps of up to 250 ms. Alignment alone does not constitute listening review. Noise windows and attributions are recorded in the inventory.
- `preview/manifest.json` covers **246 files derived from real audio**: twelve clean, 108 noisy speech, and three noise-only clips per split. Its `provisional_not_for_evaluation` status means it is not suitable for the final evaluation or paper.
- If preparing the data again, open the local `review.html` page to play audio, edit intervals, and record approvals. If speech is audible in a noise clip, do not approve it; report its ID. Review at least three speech clips in each split a second time. The command below created the frozen dataset from `inventory.reviewed.json`. Use a fresh output path for reproduction so the frozen copy is left unchanged.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\prepare-dataset.ps1 -Inventory .\data\inventory.reviewed.json -Output .\data\prepared
```

The script normally rejects unreviewed data. `-Preview` is only for provisional output and explicitly marks the manifest as such. `inventory.example.json` is a fictional example of the input format.

## 1. Obtain and annotate real audio

1. Follow the [protocol](../docs/evaluation-protocol.md): obtain three independent 10–20 second clean clips for each of eight distinct speakers. Put four speakers in `dev` and the other four in `test`. For each split and noise class (`fan`, `rain`, `traffic`), obtain at least one independent noise recording as long as the longest speech clip in that split. Do not enter the same original recording twice. Assign speakers and original recordings to splits before trimming or mixing.
2. Record the dataset version or ID, source URL, license, and attribution for public material. See the [candidate files and download links](source-candidates.md) and the [references](../docs/references.md). For local recordings, keep research consent separate and private and only use a non-identifying ID in the inventory. Set `redistributable` to `true` only when the required redistribution of raw audio or derivatives is permitted. Verify licenses and attribution requirements independently before packaging.
3. Convert audio to mono, 16-bit PCM WAV at 16,000 Hz and place it in `data/raw/`. Annotate the converted file. Read the cursor position in samples, or multiply seconds by 16,000 and round to the nearest integer.
4. Use listening and the waveform to locate boundaries. Each speech file must contain at least two distinct speech intervals and actual non-speech at the beginning and end. Intervals use `[start_sample, end_sample)`. Review at least three clean clips from every split a second time. Play each noise clip in full and confirm that it contains no speech. Only set `reviewed`, `reviewed_twice`, or `no_speech_reviewed` after the corresponding review. The script checks the declaration; it does not listen to the audio.
5. Copy `inventory.example.json` to `inventory.local.json` and replace the sample rows with actual sources. Each `recording_id` identifies the original recording, not a cut; do not assign a new ID to bypass duplicate detection. To regenerate the local review page from this inventory, run `scripts/export-t03-review.ps1`.

## 2. Run and reproduce the dataset preparation

From the project root, run this in Windows PowerShell 5.1 after recording the review flags in the inventory:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\prepare-dataset.ps1 -Inventory .\data\inventory.local.json -Output .\data\prepared-reproduction
```

The execution policy applies only to the process started by the command. The tool requires neither Python, extra packages, nor network access. Existing output is not overwritten. To reproduce the frozen dataset specifically, use the same `inventory.reviewed.json` input, run to a fresh path, and compare `manifest.sha256`. WAV outputs are grouped under `dev/` and `test/`. `manifest.json` records labeled intervals, speaker and recording IDs, noise category and offset, SNR, duration, provenance, licensing, and WAV checksums. SNR is measured on the scaled components before PCM quantization. Each clean clip and its noisy variants share the same reference boundaries. `noise_only` records have no speech intervals.

The minimum design produces **246 WAV files**: 24 clean, 216 noisy speech, and six noise-only. Freeze the input inventory, tool version, and manifest checksum for reproducibility. Do not package data with unclear redistribution rights, including derived mixes. `.gitignore` excludes the default local data paths to prevent accidental staging.

## 3. Software test

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\test-prepare-dataset.ps1
```

The test uses synthetic WAV fixtures in a temporary directory and removes them afterward. It checks SNR mixing, counts, labels, leakage between splits, rejection of invalid boundaries, and reproducibility. Passing the test does not establish that real data has been sourced or reviewed.
