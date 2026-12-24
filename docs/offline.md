# T07 — Offline Silero VAD

The Windows x64 application uses [the detector selected in T06](selection.md): Silero VAD v6.3, CPU inference, threshold `0.35`. It reads the bundled model from disk and detects speech a chunk at a time. It does not download models or packages while running.

## Run the Windows release

The local deliverable is `dist/VAD-Offline-Windows.zip` (47,747,736 bytes; SHA-256 `1185baae62cf47f79aecf4c5e8d7b95feea675277e5bea1ec6914ebf4c4a1766`). Extract the entire archive, open Command Prompt in the extracted `VAD-Offline-Windows` folder, and run:

```bat
run-vad.cmd samples\sample.wav --output sample-result.json
```

Python, the pinned Python dependencies, the local ONNX file, the sample WAV, its expected output, and attribution notices are included. The **Microsoft Visual C++ v14 x64 Redistributable** is an OS prerequisite for ONNX Runtime; it is not bundled. If missing, install the [official Microsoft x64 redistributable](https://aka.ms/vc14/vc_redist.x64.exe) beforehand. On the project machine it is already installed (`14.40.33816.0`). No Python installation or network access is needed at execution time.

For other files, pass the WAV path and a new JSON output path. WAV input must be uncompressed 16-bit PCM, mono, and 16 kHz. Convert other WAV formats first using an audio editor or a separately installed converter. Output includes the original duration and half-open `speech_intervals` with `start_seconds` and `end_seconds`; an empty list means no speech was detected. For the included 12.795-second sample there are four intervals. The first is `{"start_seconds": 0.512, "end_seconds": 4.096}`.

The JSON also records the frozen configuration ID, threshold, input name, sample count, and model SHA-256. The program rejects malformed input, missing or invalid models, and attempts to overwrite a result. It is not a transcription or speaker-identification tool.

## Run from source or rebuild

For source execution, use CPython 3.12 x64 with `requirements-offline.txt` installed. An initial setup can download from package and model sources; the packaged application does not perform this setup. Stage the local model with `python -m vad_engines.fetch_model`, or use that module's `--from-file` option to import a verified local copy. Then run:

```powershell
python -m vad_offline .\data\raw\libri-2412-153947-0014.wav --output .\sample-result.json
```

The source CLI accepts an optional `--model FILE` for a different local location of the exact pinned artifact; this does not allow a different model or change the threshold.

To rebuild the release, extract the [official Python 3.12.10 x64 NuGet package](https://www.nuget.org/packages/python/3.12.10) to get its `tools/` runtime, install `requirements-offline.txt` into an empty local target with `pip install --target`, and obtain the [pinned Silero license](https://raw.githubusercontent.com/snakers4/silero-vad/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01/LICENSE). From the repository root, run the builder with these paths and a new output ZIP:

```powershell
python scripts/build_offline_windows.py --python-root C:\build\python\tools --dependency-root C:\build\vad-deps --model .\models\silero_vad_16k_op15.onnx --silero-license C:\build\Silero-LICENSE.txt --sample .\data\raw\libri-2412-153947-0014.wav --output .\dist\VAD-Offline-Windows.zip
```

The builder checks the dependency versions, sample hash, license hash, and the relocated runtime's Python version, and invokes the packaged program before creating the ZIP. Portable Python has its import paths restricted to the bundled runtime, application, and dependencies.

## Offline evidence

The packaged sample was run after clean extraction in a Windows AppContainer with **zero capabilities**, no inherited package paths, and a new session directory standing in for the user home and caches. An unrestricted control reached a local listener; the restricted process could not connect to that same listener. Its result matched the packaged expected JSON byte for byte (`SHA-256 0f3d2bc58eeefa9780f80b1fc1029bc5116e861a3655005594d448b193d23967`). This isolates the program without changing host networking; the verified Windows host already had the Microsoft runtime prerequisite. A separate relocation test invoked `run-vad.cmd` in a path containing spaces and matched the same JSON.

Recheck a trusted local archive with:

```powershell
python scripts/check_offline_windows.py .\dist\VAD-Offline-Windows.zip
```

The verifier creates a temporary AppContainer and applies access permissions only to a temporary extracted copy. It does not change the host firewall, the interface state, or the original project files.
