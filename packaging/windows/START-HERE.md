# VAD Offline — Windows x64

This archive includes Python, the required Python packages, and the local Silero model. Extract the **whole folder** before running it. Python on `PATH` and internet access are not required.

**Windows prerequisite:** ONNX Runtime needs the Microsoft Visual C++ v14 x64 Redistributable. If it is already installed, no additional setup is needed. Otherwise obtain the [official x64 installer](https://aka.ms/vc14/vc_redist.x64.exe) and install it once before running VAD. That installer is separate from this archive; download it beforehand if the target computer must remain offline.

Open Command Prompt in the extracted folder and run:

```bat
run-vad.cmd samples\sample.wav --output sample-result.json
```

For your own audio:

```bat
run-vad.cmd "C:\path to\your.wav" --output "C:\path to\speech.json"
```

Input must be a **mono 16 kHz 16-bit PCM WAV**. If necessary, convert it in your audio editor or with a separately installed FFmpeg before running VAD. The program writes a new JSON file with speech start and end times in seconds; it will not overwrite an existing output file. An empty `speech_intervals` array means no speech was detected. The example output for the included audio is in `samples/sample.expected.json`.

The bundled model is `models/silero_vad_16k_op15.onnx`. Keep it with the program. The release uses the selected Silero VAD v6.3 configuration, `silero-threshold-035`, on CPU. This is a speech detector, not a transcript or speaker-identification tool.

See `THIRD-PARTY-NOTICES.md`, `licenses/`, and the license files in `vendor/`.
