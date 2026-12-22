"""Small PCM helpers used by the live listener and WAV tests."""

from collections.abc import Iterable

import numpy as np


def speech_ended(chunks: Iterable[bytes], silence_chunks: int = 12, threshold: float = 0.012) -> bytes:
    """Collect chunks through speech and stop after sustained silence."""
    frames: list[bytes] = []
    silent = 0
    for chunk in chunks:
        frames.append(chunk)
        samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768
        silent = silent + 1 if samples.size == 0 or np.sqrt(np.mean(samples * samples)) < threshold else 0
        if silent >= silence_chunks:
            break
    return b"".join(frames)
