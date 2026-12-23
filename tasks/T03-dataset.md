# T03 — Prepare the Dataset

**Prerequisites:** T02.

## Work

- Obtain labeled speech and environmental noise with documented sources and licenses. Manually check the start and end times of speech intervals in a few samples.
- Prepare clean speech, speech with noise, and noise without speech according to the protocol. Record the audio or noise source, original file ID, dataset split, SNR, duration, and label path in the dataset manifest.
- Separate the tuning and test data by speaker and original recording before cutting files or adding noise. If speaker IDs are unavailable, choose more suitable data or document the limitation and the alternative method in the protocol before testing.
- Make dataset generation reproducible with fixed settings and a fixed random seed. Do not include files without redistribution permission in the submission package.

**Suggested deliverables:** `data/README.md`, the dataset manifest, labels, and the preparation script.

**Acceptance criteria:** Each file has valid labels with timestamps within its duration. Noise-only files have no speech labels. An automated check confirms there is no prohibited overlap between splits.
