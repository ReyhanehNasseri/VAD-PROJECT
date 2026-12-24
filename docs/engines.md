# Local VAD Engine Adapters — T05

Both engines consume the same mono, little-endian, 16-bit PCM at 16 kHz, through the [shared evaluator contract](evaluator.md). Each call returns the current chunk's speech decision. The evaluator derives intervals and logs decision availability from the actual chunk stream; neither adapter uses a whole-file timestamp API or adds external smoothing.

| Engine | Pinned implementation | Frame | Development candidates |
|---|---|---|---|
| WebRTC VAD | `webrtcvad-wheels==2.0.14`, native `webrtcvad.Vad` | 320 samples / 20 ms | Modes `0`, `1`, `2`, `3` |
| Silero VAD | Silero `v6.3`, 16 kHz ONNX opset 15; `onnxruntime==1.23.2` on CPU; `numpy==2.2.6` | 512 samples / 32 ms | Thresholds `0.35`, `0.50`, `0.65`, `0.80` |

- **WebRTC:** Uses the native Boolean decision and native hangover. The adapter resets adaptivity and hangover by creating a fresh native VAD instance for each clip. Its run metadata identifies the installed wheel, mode, chunk duration, and native hangover limits for that mode.
- **Silero:** Scales `int16` PCM by `1/32768` to `float32`, prepends 64 samples of past context, and passes the recurrent state through each ONNX call. State and context are zeroed at the start of each independent clip. A chunk is speech when its score meets or exceeds the configured threshold. ONNX Runtime uses CPU execution with one intra-op and one inter-op thread and sequential execution.
- The final chunk is zero-padded by the shared runner; its arrival time and reported intervals remain bounded by the original clip length.
- All eight candidates are versioned under [`configs/engines/`](../configs/engines). The evaluator stores the requested settings and the adapter's runtime metadata. The preset filenames are identifiers, not a ranking. T06 will tune and select on development data before opening the held-out split.

## Setup and verification

Tested on Windows x64 with Python 3.12.10. From the project root, using an installed Python rather than the Microsoft Store alias:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-engines.txt
.\.venv\Scripts\python.exe -m vad_engines.fetch_model
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_vad_*.py' -v
```

Initial dependency and model acquisition may use the network. To stage the model from an existing local copy, use `python -m vad_engines.fetch_model --from-file PATH`. The adapter validates the artifact on load and never downloads anything during inference. The model stays under `models/` and is ignored by Git. A fresh clone without the model or the local T03 data may skip dependent smoke tests; a full verification requires both.

## Silero model identity

- Release: [`v6.3`](https://github.com/snakers4/silero-vad/releases/tag/v6.3), commit `63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01`.
- File: `models/silero_vad_16k_op15.onnx`, 1,250,932 bytes.
- SHA-256: `59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b`.
- Sources: [pinned ONNX artifact](https://github.com/snakers4/silero-vad/blob/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01/src/silero_vad/data/silero_vad_16k_op15.onnx), [upstream state/context wrapper](https://github.com/snakers4/silero-vad/blob/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01/src/silero_vad/utils_vad.py), [Silero license](https://github.com/snakers4/silero-vad/blob/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01/LICENSE), and [WebRTC wheel source and license information](https://pypi.org/project/webrtcvad-wheels/2.0.14/).

## T05 evidence

All 32 evaluator and adapter tests passed with the pinned runtimes and local model installed. Both real adapters produced onset and offset decisions accepted by the same evaluator on one reviewed clean development WAV, and repeating the clip after reset reproduced the same sequence of speech decisions. All eight presets initialized and processed a silence chunk. The model was fetched from the pinned source and verified by SHA-256. No held-out audio was processed, no full comparison was run, and no detector was selected.
