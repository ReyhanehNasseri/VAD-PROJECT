"""Identity and local validation of the pinned Silero VAD artifact."""

import hashlib
from pathlib import Path

MODEL_VERSION = "v6.3"
MODEL_REVISION = "63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01"
MODEL_NAME = "silero_vad_16k_op15.onnx"
MODEL_SIZE = 1_250_932
MODEL_SHA256 = "59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b"
MODEL_URL = (
    f"https://raw.githubusercontent.com/snakers4/silero-vad/{MODEL_REVISION}/"
    f"src/silero_vad/data/{MODEL_NAME}"
)
DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / MODEL_NAME


def verify_model(payload):
    if len(payload) != MODEL_SIZE or hashlib.sha256(payload).hexdigest() != MODEL_SHA256:
        raise ValueError(f"Silero model size or SHA-256 mismatch; expected {MODEL_NAME} from {MODEL_VERSION}")
    return payload


def read_model(path):
    path = Path(path)
    try:
        with path.open("rb") as file:
            return verify_model(file.read(MODEL_SIZE + 1))
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Silero model not found at {path}; prepare the local file with python -m vad_engines.fetch_model"
        ) from exc
