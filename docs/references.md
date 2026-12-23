# Literature Review and Paper Notes — T02

## Problem and Categories of Methods

- **Feature- and threshold-based methods:** One approach is to compare a frame's short-term energy against a threshold. This illustrates how VAD works, but energy alone cannot distinguish speech from high-energy noise. This method is not a third engine in the experiment.
- **Statistical methods:** These compare audio features under the non-speech and speech hypotheses. A classic reference is Sohn, J., Kim, N. S., & Sung, W. (1999). *A Statistical Model-Based Voice Activity Detection*. IEEE Signal Processing Letters, 6(1), 1–3. [DOI](https://doi.org/10.1109/97.736233). Cite this paper for the principles of statistical testing, not to attribute the WebRTC implementation to it.
- **Learning-based methods:** A trained model assigns a speech score to each input chunk. Silero is a practical example; its performance on the project's audio and noise must be measured rather than inferred from the developers' descriptions.

## Source-Based Comparison of the Engines Under Evaluation

| Feature | WebRTC VAD | Silero VAD |
|---|---|---|
| How it works | Subband energy features, an adaptive Gaussian mixture model for speech and noise, a likelihood test, and temporary retention of the speech state (hangover) | A pretrained neural model; the streaming path retains state and some prior audio context and produces a speech score for each chunk |
| Documented input | 16-bit PCM at 8, 16, 32, or 48 kHz with 10, 20, or 30 ms frames | Dual-rate model: 8 or 16 kHz; streaming chunks of 256 or 512 samples, respectively, both equivalent to 32 ms. Some ONNX files support only 16 kHz |
| Output in the experiment | Binary frame decision (0 or 1); modes 0 through 3 change how strict the detector is | Chunk score with a threshold applied; this is not the same as using `VADIterator` or the whole-file interval extraction function |
| Design advantage | No separate weights file or neural network runtime required; simple API for frame decisions | Adjustable score threshold; the model can run from a local file |
| Design limitation | The raw output provides no continuous probability to threshold; stricter modes may also reject speech, and hangover affects speech offsets | Requires a model file and runtime; state must be reset between files; the size of the model weights does not represent peak memory use |

**Primary sources for the engines:**

- WebRTC Project. [Statistical core (`vad_core.c`)](https://webrtc.googlesource.com/src/+/refs/heads/main/common_audio/vad/vad_core.c), [C interface](https://webrtc.googlesource.com/src/+/refs/heads/main/common_audio/vad/include/webrtc_vad.h), and [sample rate and frame length validation](https://webrtc.googlesource.com/src/+/refs/heads/main/common_audio/vad/webrtc_vad.c). The API description in the header does not mention 48 kHz, but the validation code accepts it and the implementation has a processing path for it. In T05, record the wrapper version and identify the native code actually used, distinguishing between the two.
- Silero Team. [v6.3 release](https://github.com/snakers4/silero-vad/releases/tag/v6.3), [loader code](https://github.com/snakers4/silero-vad/blob/v6.3/src/silero_vad/model.py), [ONNX and VADIterator implementation](https://github.com/snakers4/silero-vad/blob/v6.3/src/silero_vad/utils_vad.py), and [model file listing and sizes in bytes](https://api.github.com/repos/snakers4/silero-vad/contents/src/silero_vad/data?ref=v6.3). Release v6.3 is the reference for this review; T05 will record the exact model file and the version actually run.

## Candidate Data Sources for T03

| Source | Use in This Project | Caveat |
|---|---|---|
| [LibriSpeech — OpenSLR 12](https://www.openslr.org/12/) | 16 kHz read speech with speaker IDs; a starting option if local speech recordings are unavailable | CC BY 4.0 according to the distribution page; ASR timings do not substitute for frame-level VAD reference labels, and boundaries must be reviewed |
| [AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/), [timing and transcripts](https://groups.inf.ed.ac.uk/ami/corpus/transcription.shtml), [download and licensing](https://groups.inf.ed.ac.uk/ami/download/) | An option for meeting speech with timestamped transcripts and near- and far-microphone channels | Word timings are not a dedicated VAD reference; check for overlapping speakers and channel quality. CC BY 4.0 applies to the packages specified on the download page |
| Snyder, Chen, & Povey (2015), [MUSAN: A Music, Speech, and Noise Corpus](https://arxiv.org/abs/1510.08484); [OpenSLR 17](https://www.openslr.org/17/) | Noise source for creating controlled conditions | Some noise recordings contain indistinct crowd voices; listen to the files to verify the absence of speech. Check the license terms of each file before redistribution |
| [QUT-NOISE — official distribution and licensing](https://research.qut.edu.au/saivt/databases/qut-noise-databases-and-protocols/) | Environmental recordings and timing files; an option for independent noise recordings | The noise is listed under CC BY-SA and the generation code under BSD; check the package for the exact license version. TIMIT is not needed when using only the noise recordings and has a separate license |

In T02, no audio files were downloaded and no licenses were verified at the file level. T03 will record the actual source, version, license, and identifier of each recording.

## Contribution of the Project Paper

The paper's contribution is not a new algorithm but a reproducible comparison that reports three things separately: **frame-level errors, when speech boundary decisions become available, and processing cost**. Instead of quoting figures from the developers that cannot be compared directly, the project will evaluate both methods on the same input under the [evaluation protocol](evaluation-protocol.md). The data and noise conditions are limited, and the full provenance of the model's training data may not be known for individual recordings. The project's development/test split alone does not establish that there is no overlap with upstream training data.
