import wave
from itertools import repeat
from pathlib import Path

from victor.engines.stt.recording import record_utterance

VOICE = b"\x00\x10" * 1280
QUIET = bytes(2560)


def test_wav_waits_for_speech_and_keeps_short_pauses(tmp_path: Path) -> None:
    path = str(tmp_path / "input.wav")
    phrase = VOICE * 40 + QUIET * 8 + VOICE + QUIET * 9
    with wave.open(path, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        out.writeframes(QUIET * 20 + phrase + VOICE)
    with wave.open(path, "rb") as source:
        audio = record_utterance(iter(lambda: source.readframes(1280), b""), VOICE.__eq__)
        assert audio.endswith(phrase)
        assert source.readframes(1280) == VOICE


def test_no_speech_or_interrupted_recording_is_discarded() -> None:
    assert not record_utterance(repeat(QUIET), VOICE.__eq__)
    assert not record_utterance([VOICE], VOICE.__eq__)


def test_continuous_noise_is_bounded() -> None:
    assert record_utterance(repeat(VOICE), VOICE.__eq__) == VOICE * 100
