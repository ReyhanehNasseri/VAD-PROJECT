"""Streaming adapter for the WebRTC VAD bundled in webrtcvad-wheels."""

from array import array
from importlib.metadata import version
from sys import byteorder


_PACKAGE = "webrtcvad-wheels"
_PINNED_VERSION = "2.0.14"
_SAMPLE_RATE = 16_000
_CHUNK_MS = 20
_CHUNK_SAMPLES = 320

# Built-in overhang limits from the bundled vad_core.c, for 20 ms frames.
_HANGOVER_FRAMES = ((4, 7), (4, 7), (3, 5), (3, 5))


class _WebRtcEngine:
    chunk_samples = _CHUNK_SAMPLES

    def __init__(self, vad_factory, mode: int, package_version: str):
        self._vad_factory = vad_factory
        self._mode = mode
        self._package_version = package_version
        self.reset()

    def reset(self) -> None:
        # A fresh native instance resets both adaptive state and hangover.
        self._vad = self._vad_factory(self._mode)

    def classify(self, pcm: bytes) -> bool:
        if type(pcm) is not bytes:
            raise TypeError("WebRTC VAD expects bytes containing signed 16-bit PCM")
        if len(pcm) != self.chunk_samples * 2:
            raise ValueError("WebRTC VAD expects exactly 640 bytes (320 samples at 16 kHz)")
        if byteorder == "big":
            samples = array("h")
            samples.frombytes(pcm)
            samples.byteswap()
            pcm = samples.tobytes()
        return self._vad.is_speech(pcm, _SAMPLE_RATE)

    def metadata(self) -> dict:
        short, long = _HANGOVER_FRAMES[self._mode]
        return {
            "package": _PACKAGE,
            "version": self._package_version,
            "runtime": "webrtcvad.Vad via _webrtcvad",
            "native_source": "Bundled cbits/webrtc/common_audio/vad/vad_core.c",
            "threads": 1,
            "mode": self._mode,
            "sample_rate_hz": _SAMPLE_RATE,
            "chunk_samples": self.chunk_samples,
            "chunk_ms": _CHUNK_MS,
            "hangover": {
                "source": "native WebRTC VAD",
                "unit": "20 ms frames",
                "after_at_most_six_speech_frames": short,
                "after_more_than_six_speech_frames": long,
                "adapter_smoothing": False,
            },
        }


def create(settings: dict) -> _WebRtcEngine:
    """Create an independent stream; optional integer mode defaults to 0."""
    if settings.keys() - {"mode"}:
        raise ValueError("WebRTC VAD accepts only the 'mode' setting")
    mode = settings.get("mode", 0)
    if type(mode) is not int or not 0 <= mode <= 3:
        raise ValueError("WebRTC VAD mode must be an integer from 0 to 3")

    package_version = version(_PACKAGE)
    if package_version != _PINNED_VERSION:
        raise RuntimeError(
            f"WebRTC VAD requires {_PACKAGE}=={_PINNED_VERSION}; found {package_version}"
        )
    import webrtcvad

    return _WebRtcEngine(webrtcvad.Vad, mode, package_version)
