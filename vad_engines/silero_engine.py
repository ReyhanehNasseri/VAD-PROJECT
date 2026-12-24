"""Stateful Silero VAD v6.3 ONNX adapter for 16 kHz PCM."""

import math
from pathlib import Path

from .model_asset import DEFAULT_MODEL_PATH, MODEL_NAME, MODEL_REVISION, MODEL_SHA256, MODEL_VERSION, read_model

_ONNXRUNTIME_VERSION = "1.23.2"
_NUMPY_VERSION = "2.2.6"


class SileroEngine:
    sample_rate_hz = 16_000
    chunk_samples = 512
    _context_samples = 64

    def __init__(self, threshold, model_path):
        if type(threshold) not in (int, float) or not math.isfinite(threshold) or not 0 < threshold < 1:
            raise ValueError("Silero threshold must be a finite number strictly between 0 and 1")
        payload = read_model(model_path)
        import numpy as np
        import onnxruntime as ort

        if ort.__version__ != _ONNXRUNTIME_VERSION or np.__version__ != _NUMPY_VERSION:
            raise RuntimeError(
                f"Silero requires onnxruntime=={_ONNXRUNTIME_VERSION} and numpy=={_NUMPY_VERSION}; "
                f"found onnxruntime=={ort.__version__} and numpy=={np.__version__}"
            )
        self._threshold = float(threshold)
        self._np = np
        self._runtime_version = ort.__version__
        options = ort.SessionOptions()
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            payload, sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._sr = np.array(self.sample_rate_hz, dtype=np.int64)
        self.reset()

    def reset(self):
        self._state = self._np.zeros((2, 1, 128), dtype=self._np.float32)
        self._context = self._np.zeros((1, self._context_samples), dtype=self._np.float32)

    def classify(self, pcm):
        if not isinstance(pcm, bytes) or len(pcm) != 2 * self.chunk_samples:
            raise ValueError(f"Silero requires exactly {2 * self.chunk_samples} bytes of PCM per chunk")
        np = self._np
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / np.float32(32_768)
        model_input = np.concatenate((self._context, samples.reshape(1, self.chunk_samples)), axis=1)
        score, state = self._session.run(None, {"input": model_input, "state": self._state, "sr": self._sr})
        probability = float(score.item())
        if not 0.0 <= probability <= 1.0:
            raise ValueError("Silero returned an invalid speech probability")
        self._state = state
        self._context = model_input[:, -self._context_samples:].copy()
        return probability >= self._threshold

    def metadata(self):
        return {
            "threads": 1,
            "runtime": "onnxruntime",
            "runtime_version": self._runtime_version,
            "numpy_version": self._np.__version__,
            "provider": "CPUExecutionProvider",
            "model": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "model_revision": MODEL_REVISION,
            "model_sha256": MODEL_SHA256,
            "sample_rate_hz": self.sample_rate_hz,
            "chunk_samples": self.chunk_samples,
            "chunk_ms": 32,
            "threshold": self._threshold,
            "trailing_silence": "no external smoothing or hangover; use the current frame score",
        }


def create(settings):
    unknown = set(settings) - {"threshold", "model_path"}
    if unknown:
        raise ValueError(f"Unsupported Silero settings: {', '.join(sorted(unknown))}")
    path = Path(settings["model_path"]) if "model_path" in settings else DEFAULT_MODEL_PATH
    return SileroEngine(settings.get("threshold", 0.50), path)
