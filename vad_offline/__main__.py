"""Detect speech in a 16 kHz mono PCM WAV using the fixed Silero preset."""

import argparse
import json
from pathlib import Path
import struct
import wave

from vad_engines import model_asset, silero_engine


_CONFIGURATION_ID = "silero-threshold-035"
_PRESET_PATH = Path(__file__).resolve().parents[1] / "configs" / "engines" / f"{_CONFIGURATION_ID}.json"
_SAMPLE_RATE = 16_000
_CHUNK_SAMPLES = 512
_SAMPLE_BYTES = 2
_WAV_FORMAT_ERROR = "Expected an uncompressed mono 16-bit PCM WAV at 16 kHz"


def _read_threshold():
    preset = json.loads(_PRESET_PATH.read_text(encoding="utf-8"))
    if preset != {
        "id": _CONFIGURATION_ID,
        "engine": "silero",
        "version": model_asset.MODEL_VERSION,
        "factory": "vad_engines.silero_engine:create",
        "settings": {"threshold": 0.35},
    }:
        raise ValueError(f"Invalid preset at {_PRESET_PATH}; expected {_CONFIGURATION_ID} with threshold 0.35")
    return preset["settings"]["threshold"]


def _local_model_path(value):
    if "://" in value or value.startswith(("\\\\", "//")):
        raise argparse.ArgumentTypeError("--model requires a local file path")
    return Path(value)


def _validate_wav_header(source):
    """Check exact PCM bit depth and data bounds not exposed by wave."""
    file_end = source.seek(0, 2)
    source.seek(0)
    riff, riff_size, wave_id = struct.unpack("<4sI4s", source.read(12))
    riff_end = riff_size + 8
    if riff != b"RIFF" or wave_id != b"WAVE" or riff_end > file_end:
        raise wave.Error("invalid or truncated RIFF/WAVE header")

    saw_format = False
    while source.tell() + 8 <= riff_end:
        chunk_id, chunk_size = struct.unpack("<4sI", source.read(8))
        chunk_end = source.tell() + chunk_size + chunk_size % 2
        if chunk_end > riff_end:
            raise wave.Error("chunk extends beyond the RIFF boundary")
        if chunk_id == b"fmt ":
            if saw_format or chunk_size < 16:
                raise wave.Error("invalid fmt chunk")
            format_tag, _, _, _, block_align, bits_per_sample = struct.unpack("<HHIIHH", source.read(16))
            if bits_per_sample != 16 or block_align != _SAMPLE_BYTES:
                raise ValueError(_WAV_FORMAT_ERROR)
            if format_tag == 0xFFFE:  # WAVE_FORMAT_EXTENSIBLE; wave checks the PCM subtype.
                if chunk_size < 40:
                    raise wave.Error("incomplete extensible fmt chunk")
                _, valid_bits = struct.unpack("<HH", source.read(4))
                if valid_bits != 16:
                    raise ValueError(_WAV_FORMAT_ERROR)
            saw_format = True
        elif chunk_id == b"data":
            if not saw_format or chunk_size % _SAMPLE_BYTES:
                raise wave.Error("missing fmt chunk or incomplete PCM sample")
            source.seek(0)
            return
        source.seek(chunk_end)
    raise wave.Error("missing data chunk")


def _intervals(reader, engine, num_samples):
    intervals = []
    speech_start = None
    chunk_bytes = _CHUNK_SAMPLES * _SAMPLE_BYTES

    def close_interval(end):
        intervals.append({
            "start_seconds": speech_start / _SAMPLE_RATE,
            "end_seconds": end / _SAMPLE_RATE,
        })

    for start in range(0, num_samples, _CHUNK_SAMPLES):
        frame_samples = min(_CHUNK_SAMPLES, num_samples - start)
        pcm = reader.readframes(frame_samples)
        if len(pcm) != frame_samples * _SAMPLE_BYTES:
            raise ValueError("Malformed WAV: PCM data ends before the declared sample count")
        if engine.classify(pcm.ljust(chunk_bytes, b"\x00")):
            if speech_start is None:
                speech_start = start
        elif speech_start is not None:
            close_interval(start)
            speech_start = None

    if speech_start is not None:
        close_interval(num_samples)
    return intervals


def _detect(input_path, model_path):
    with input_path.open("rb") as source:
        _validate_wav_header(source)
        with wave.open(source, "rb") as reader:
            if (reader.getcomptype(), reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (
                "NONE", 1, _SAMPLE_BYTES, _SAMPLE_RATE
            ):
                raise ValueError(_WAV_FORMAT_ERROR)
            num_samples = reader.getnframes()
            threshold = _read_threshold()
            engine = silero_engine.create({"threshold": threshold, "model_path": model_path})
            intervals = _intervals(reader, engine, num_samples)

    return {
        "schema": 1,
        "input": input_path.name,
        "engine": "silero",
        "configuration_id": _CONFIGURATION_ID,
        "threshold": threshold,
        "model_sha256": model_asset.MODEL_SHA256,
        "sample_rate_hz": _SAMPLE_RATE,
        "num_samples": num_samples,
        "duration_seconds": num_samples / _SAMPLE_RATE,
        "speech_intervals": intervals,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m vad_offline", description=__doc__, allow_abbrev=False)
    parser.add_argument("input", type=Path, metavar="INPUT.wav", help="Input WAV file")
    parser.add_argument("--output", type=Path, metavar="OUT.json", required=True, help="New JSON output file")
    parser.add_argument("--model", type=_local_model_path, metavar="FILE", default=model_asset.DEFAULT_MODEL_PATH,
                        help="Local copy of the pinned Silero ONNX model")
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            raise FileExistsError(f"Output already exists: {args.output}")
        result = _detect(args.input, args.model)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(result, output, allow_nan=False, indent=2)
            output.write("\n")
    except (wave.Error, EOFError, struct.error) as exc:
        detail = str(exc) or "incomplete WAV header or data"
        parser.exit(2, f"error: invalid or unsupported WAV: {detail}\n")
    except ImportError as exc:
        parser.exit(2, f"error: Silero dependency unavailable: {exc}; see requirements-offline.txt. "
                       "On Windows, ONNX Runtime also needs the Microsoft Visual C++ v14 x64 Redistributable.\n")
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
