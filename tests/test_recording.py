import wave
from itertools import repeat
from pathlib import Path
from types import SimpleNamespace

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


def test_whisper_language_auto_and_overrides() -> None:
    from unittest.mock import patch

    import numpy as np

    from victor.engines.stt.faster_whisper import FasterWhisperEngine

    with patch("faster_whisper.WhisperModel") as model:
        engine = FasterWhisperEngine()
        transcribe = model.return_value.transcribe
        transcribe.return_value = (
            [],
            SimpleNamespace(duration_after_vad=1, language="en", language_probability=0.98),
        )
        for language, expected in [("auto", None), ("id", "id"), ("en", "en")]:
            assert engine.initialize({"language": language})
            engine.transcribe(np.ones(16000))
            assert transcribe.call_args.kwargs["language"] == expected

        assert engine.initialize({})
        for guess in ("en", "ru"):
            transcribe.reset_mock()
            transcribe.return_value = (
                [],
                SimpleNamespace(duration_after_vad=1, language=guess, language_probability=0.37),
            )
            engine.transcribe(np.ones(16000))
            assert [c.kwargs["language"] for c in transcribe.call_args_list] == [None, "id"]


def test_prefer_installed_whisper_offline() -> None:
    from unittest.mock import patch

    from victor.engines.stt.faster_whisper import FasterWhisperEngine

    local = Path.home() / ".local/share/victor/whisper-small"
    local.mkdir(parents=True, exist_ok=True)
    with patch("faster_whisper.WhisperModel") as model:
        assert FasterWhisperEngine().initialize({"model_size": "small"})
        assert model.call_args.args == (str(local),)
        assert model.call_args.kwargs["local_files_only"]


def test_silence_and_non_speech_never_reach_commands() -> None:
    from unittest.mock import patch

    import numpy as np

    from victor.engines.stt.faster_whisper import FasterWhisperEngine

    with patch("faster_whisper.WhisperModel") as model:
        engine = FasterWhisperEngine()
        assert engine.initialize({})
        decode = model.return_value.transcribe
        segment = SimpleNamespace(text="Buka Discord", no_speech_prob=0.1)
        info = SimpleNamespace(duration_after_vad=0, language="en", language_probability=0.33)
        decode.return_value = ([segment], info)
        assert not engine.transcribe(np.zeros(32000, dtype=np.float32))
        decode.assert_not_called()
        noise = np.random.default_rng(1).normal(0, 0.001, 32000).astype(np.float32)
        assert not engine.transcribe(noise)
        decode.assert_called_once()
        assert decode.call_args.kwargs["vad_filter"]
        assert "Bahasa Indonesia" in decode.call_args.kwargs["initial_prompt"]

        info.duration_after_vad = 1
        info.language_probability = 0.95
        segment.no_speech_prob = 0.9
        assert not engine.transcribe(noise)
        segment.no_speech_prob = 0.1
        assert engine.transcribe(noise) == "Buka Discord"

        decode.return_value = (
            [
                SimpleNamespace(text="jam berapa", no_speech_prob=0.1),
                SimpleNamespace(text="", no_speech_prob=0.7),
            ],
            SimpleNamespace(duration_after_vad=1, language="id", language_probability=0.9),
        )
        assert engine.transcribe(noise) == "jam berapa"
