"""Transcribe one 16 kHz mono PCM utterance, releasing native model memory on exit."""

import sys
from contextlib import redirect_stdout

import numpy as np

from victor.core.config import get_config
from victor.engines.stt import FasterWhisperEngine

if __name__ == "__main__":
    engine = FasterWhisperEngine()
    with redirect_stdout(sys.stderr):
        ready = engine.initialize(get_config().get("engines.faster_whisper", {}))
    if not ready:
        raise SystemExit("Speech model unavailable. Run install.sh first.")
    pcm = np.frombuffer(sys.stdin.buffer.read(), dtype=np.int16).astype(np.float32) / 32768
    print(engine.transcribe(pcm))
