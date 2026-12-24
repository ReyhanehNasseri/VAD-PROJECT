# Voice Activity Detection (VAD)

This undergraduate project compares WebRTC VAD and Silero VAD on clean speech, noisy speech, and noise without speech. It measures detection errors, the delay in reporting speech boundaries, and computing resources. The offline application uses **Silero VAD v6.3 with a threshold of 0.35**, the configuration selected in the [held-out evaluation](docs/selection.md).

The application detects **when speech occurs**. It does not transcribe audio or identify speakers.

## Get a result

Use a **mono, 16 kHz, 16-bit PCM WAV**. Convert other audio formats first using an audio editor or a separate converter. Pick a new path for each JSON result: the application will not overwrite an existing file.

### Option 1: Run the Windows package

Obtain `VAD-Offline-Windows.zip` from the project maintainer; it is not part of a Git clone. Extract the entire archive. On Windows x64, the package includes Python, the required Python packages, the local model, and a sample WAV. The [Microsoft Visual C++ v14 x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) must already be installed. After that, no internet connection is needed.

Open **Command Prompt** inside the extracted `VAD-Offline-Windows` folder:

```bat
run-vad.cmd samples\sample.wav --output sample-result.json
type sample-result.json
```

To use your own audio, replace `samples\sample.wav` with its path. Quote the path if it contains spaces.

### Option 2: Run from a Git clone

Install CPython 3.12 x64 first. In **PowerShell**, open the cloned repository and run these commands. Replace `C:\Audio\your-file.wav` with your WAV path. Initial package and model setup needs internet access; inference does not.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-offline.txt
.\.venv\Scripts\python.exe -m vad_engines.fetch_model
.\.venv\Scripts\python.exe -m vad_offline "C:\Audio\your-file.wav" --output speech-result.json
Get-Content speech-result.json
```

Use an installed Python interpreter for the first command, not the Windows Store alias. The fetch command verifies the pinned model and stores it under `models/`; the program reads that local copy.

## Read the JSON

The result includes the input name, duration, selected configuration, and `speech_intervals`. Each interval gives its start and end in seconds from the beginning of the audio. For example, this is an excerpt from the bundled sample result:

```json
{
  "speech_intervals": [
    {
      "start_seconds": 0.512,
      "end_seconds": 4.096
    }
  ]
}
```

An empty list means no speech was detected.

## Reproduce the experiment

You do not need the project dataset to run the application on your own WAV. To reproduce the study, obtain and prepare the audio and reviewed labels using the [dataset guide](data/README.md), then follow the [experiment workflow](docs/experiment.md). The clone does not include the audio dataset, model weights, Windows ZIP, or large raw experiment logs.

See the [offline guide](docs/offline.md) for build and verification details, and [PLAN.md](PLAN.md) for project status.
