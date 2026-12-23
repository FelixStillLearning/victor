import json
import os
import signal
from unittest.mock import Mock, patch

from tests.conftest import FakeSystem
from victor.cli import commands
from victor.core.ipc import LISTEN_PID_FILE
from victor.engines.stt.recording import mic_busy, microphone


def test_mic_ignores_own_process_and_monitor(system: FakeSystem) -> None:
    system.outputs["pactl -f json list sources"] = json.dumps(
        [{"index": 1, "name": "mic"}, {"index": 2, "name": "sink.monitor"}]
    )
    system.outputs["pactl -f json list source-outputs"] = json.dumps(
        [
            {"source": 1, "properties": {"application.process.id": "123"}},
            {"source": 2, "properties": {"application.process.id": "321"}},
        ]
    )
    assert not mic_busy(123)
    assert mic_busy(None)


def test_playback_stops_capture_and_reaps_recorder() -> None:
    rec = Mock()
    rec.stdout.read.return_value = bytes(2560)
    with (
        patch("victor.engines.stt.recording.mic_busy", return_value=False),
        patch("victor.engines.stt.recording.is_speaking", side_effect=[False, True]),
        patch("subprocess.Popen", return_value=rec),
    ):
        assert list(microphone()) == []
    rec.kill.assert_called_once()
    rec.wait.assert_called_once()


def test_ask_signals_running_listener_only() -> None:
    with patch.object(commands, "speak") as speak, patch("os.kill") as send:
        LISTEN_PID_FILE.write_text("123")
        commands.cmd_ask()
        send.assert_not_called()
        speak.assert_called_once()
        LISTEN_PID_FILE.unlink()
        with commands.listener_signal() as requested:
            commands.cmd_ask()
            send.assert_called_once_with(os.getpid(), signal.SIGUSR1)
            signal.raise_signal(signal.SIGUSR1)
            assert requested.is_set()
        assert not LISTEN_PID_FILE.exists()


def test_followup_reopens_mic_after_playback_and_times_out() -> None:
    from collections.abc import Iterator

    import pytest

    active = False

    def stream() -> Iterator[bytes]:
        nonlocal active
        active = True
        try:
            while True:
                yield bytes(2560)
        finally:
            active = False

    def playback(*args: object) -> bool:
        assert not active
        return True

    router = Mock()
    with (
        patch.object(commands, "setup_runtime", return_value=(router, Mock())),
        patch.object(commands, "microphone", side_effect=stream),
        patch.object(commands, "OpenWakeWordEngine") as wake,
        patch("openwakeword.vad.VAD"),
        patch.object(commands, "transcribe", return_value="jam berapa"),
        patch.object(commands, "speak", side_effect=playback) as say,
        patch.object(commands, "record_utterance", side_effect=[bytes(2560), bytes(2560), b""]) as record,
        pytest.raises(KeyboardInterrupt),
    ):
        wake.return_value.predict.side_effect = [1, KeyboardInterrupt]
        commands.cmd_listen()
    assert [c.kwargs["wait"] for c in record.call_args_list] == [4, 6, 6]
    assert say.call_count == 2
    assert router.pending_confirmation is None


def test_failed_transcription_never_becomes_a_command() -> None:
    import subprocess

    with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "stt", output=b"error")):
        assert commands.transcribe(bytes(2560)) == ""


def test_failed_voice_output_cannot_open_confirmation_window() -> None:
    tts = Mock()
    tts.synthesize_to_file.return_value = False
    assert not commands.speak("Shall I restart the workstation, sir?", tts)
    tts.synthesize_to_file.return_value = True
    with patch("subprocess.run", return_value=Mock(returncode=1)):
        assert not commands.speak("Shall I restart the workstation, sir?", tts)


def test_failed_speak_clears_confirmed_action() -> None:
    from collections.abc import Iterator

    import pytest

    def stream() -> Iterator[bytes]:
        while True:
            yield bytes(2560)

    action = Mock()
    router = Mock()
    router.confirmed_action = action
    with (
        patch.object(commands, "setup_runtime", return_value=(router, Mock())),
        patch.object(commands, "microphone", side_effect=stream),
        patch.object(commands, "OpenWakeWordEngine") as wake,
        patch("openwakeword.vad.VAD"),
        patch.object(commands, "transcribe", side_effect=["iya", "jam berapa"]),
        patch.object(commands, "speak", side_effect=[False, True]),
        patch.object(commands, "record_utterance", side_effect=[bytes(2560), bytes(2560), b""]),
        patch("threading.Timer") as timer,
        pytest.raises(KeyboardInterrupt),
    ):
        wake.return_value.predict.side_effect = [1, 1, KeyboardInterrupt]
        commands.cmd_listen()
    assert router.confirmed_action is None
    timer.assert_not_called()
    action.assert_not_called()


def test_microphone_ignore_listen_off_yields_chunks_while_disabled() -> None:
    from victor.core.ipc import LISTEN_OFF_FLAG, ensure_state_dir

    ensure_state_dir()
    LISTEN_OFF_FLAG.touch()
    rec = Mock()
    rec.stdout.read.side_effect = [bytes(2560), b""]
    try:
        with (
            patch("victor.engines.stt.recording.mic_busy", return_value=False),
            patch("victor.engines.stt.recording.is_speaking", return_value=False),
            patch("subprocess.Popen", return_value=rec),
        ):
            assert list(microphone()) == []
            assert list(microphone(ignore_listen_off=True)) == [bytes(2560)]
    finally:
        LISTEN_OFF_FLAG.unlink(missing_ok=True)


def test_duplicate_listener_exits_before_loading_models() -> None:
    import pytest

    with (
        commands.listener_signal(),
        patch.object(commands, "setup_runtime") as setup_runtime,
        pytest.raises(SystemExit, match="already running"),
    ):
        commands.cmd_listen()
    setup_runtime.assert_not_called()


def test_keep_model_loaded_transcribes_in_process() -> None:
    from collections.abc import Iterator

    import pytest

    def stream() -> Iterator[bytes]:
        while True:
            yield bytes(2560)

    cfg = Mock()
    cfg.island_component = ""
    cfg.get.side_effect = lambda key, default=None: (
        True if key == "engines.faster_whisper.keep_model_loaded" else default
    )
    router = Mock(confirmed_action=None)
    with (
        patch.object(commands, "get_config", return_value=cfg),
        patch.object(commands, "setup_runtime", return_value=(router, Mock())),
        patch.object(commands, "microphone", side_effect=stream),
        patch.object(commands, "OpenWakeWordEngine") as wake,
        patch("openwakeword.vad.VAD"),
        patch("victor.engines.stt.faster_whisper.FasterWhisperEngine") as stt_cls,
        patch.object(commands, "transcribe") as subprocess_stt,
        patch.object(commands, "speak", return_value=False),
        patch.object(commands, "record_utterance", return_value=bytes(2560)),
        pytest.raises(KeyboardInterrupt),
    ):
        stt_cls.return_value.initialize.return_value = True
        stt_cls.return_value.transcribe.return_value = "jam berapa"
        wake.return_value.predict.side_effect = [1, KeyboardInterrupt]
        commands.cmd_listen()
    stt_cls.return_value.transcribe.assert_called_once()
    subprocess_stt.assert_not_called()
