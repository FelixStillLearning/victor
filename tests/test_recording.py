import numpy as np

from victor.engines.stt.recording import speech_ended


def test_speech_ended_keeps_speech_and_stops_after_silence() -> None:
    speech = np.full(1280, 5000, dtype=np.int16).tobytes()
    silence = bytes(1280 * 2)

    assert speech_ended([speech, silence, silence], silence_chunks=2) == speech + silence * 2
