"""Subcommand execution handlers for V.I.C.T.O.R. CLI."""

import fcntl
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Optional, Tuple

from victor.core.config import get_config
from victor.core.ipc import (
    LISTEN_OFF_FLAG,
    LISTEN_PID_FILE,
    SpeakingLock,
    ensure_state_dir,
    notify_island,
)
from victor.core.router import IntentRouter
from victor.core.watcher import SystemWatcher
from victor.engines.llm.base import LLMEngine
from victor.engines.llm.claude_cli import ClaudeCLIEngine
from victor.engines.llm.ollama import OllamaEngine
from victor.engines.stt.recording import microphone, record_utterance
from victor.engines.tts.audio_effects import calculate_envelope
from victor.engines.tts.piper import PiperTTSEngine
from victor.engines.wakeword.openwakeword import OpenWakeWordEngine
from victor.plugins.base import VictorPlugin
from victor.plugins.clipboard import ClipboardPlugin
from victor.plugins.history import HistoryPlugin
from victor.plugins.hyprland import HyprlandPlugin
from victor.plugins.media import MediaPlugin
from victor.plugins.notes import NotesPlugin
from victor.plugins.phone import PhonePlugin
from victor.plugins.registry import PluginRegistry
from victor.plugins.tasks import TasksPlugin
from victor.plugins.vision import VisionPlugin

BUNDLED: tuple[type[VictorPlugin], ...] = (
    HyprlandPlugin,
    MediaPlugin,
    TasksPlugin,
    NotesPlugin,
    PhonePlugin,
    VisionPlugin,
    ClipboardPlugin,
    HistoryPlugin,
)


def setup_runtime() -> Tuple[IntentRouter, PiperTTSEngine]:
    """Assemble engines, registry, and intent router from active configuration."""
    cfg = get_config()
    reg = PluginRegistry()
    enabled_plugins = cfg.get("plugins.enabled", [p.name for p in BUNDLED])
    for plugin in BUNDLED:
        if plugin.name in enabled_plugins:
            reg.register(plugin(), cfg.get(f"plugins.{plugin.name}", {}))

    # Initialize LLM engine
    llm_type = cfg.get("engines.llm", "claude_cli")
    llm_engine: LLMEngine
    if llm_type == "ollama":
        llm_engine = OllamaEngine()
        llm_engine.initialize(cfg.get("engines.ollama", {}))
    else:
        llm_engine = ClaudeCLIEngine()
        llm_engine.initialize(cfg.get("engines.claude_cli", {}))

    router = IntentRouter(registry=reg, llm=llm_engine)

    # Initialize TTS engine
    tts = PiperTTSEngine()
    tts.initialize(cfg.get("engines.piper", {}))

    return router, tts


def speak(text: str, tts: Optional[PiperTTSEngine] = None) -> bool:
    """Synthesize and vocalize a spoken sentence synchronously."""
    if not text.strip():
        return False
    cfg = get_config()
    engine = tts
    if engine is None:
        engine = PiperTTSEngine()
        engine.initialize(cfg.get("engines.piper", {}))

    with tempfile.TemporaryDirectory() as tmp_dir:
        wav_path = f"{tmp_dir}/out.wav"
        if engine.synthesize_to_file(text, wav_path):
            with SpeakingLock():
                if cfg.island_component:
                    env, duration_ms = calculate_envelope(wav_path)
                    if env:
                        notify_island(
                            cfg.island_component, "speak", text, ",".join(map(str, env)), duration_ms
                        )
                return subprocess.run(["pw-play", wav_path], check=False).returncode == 0
        return False


def speak_async(text: str) -> None:
    """Trigger non-blocking speech playback in a background thread."""
    threading.Thread(target=speak, args=(text,), daemon=True).start()


def cmd_say(text: str) -> None:
    """Execute 'victor say <text>'."""
    speak(text)


def cmd_greet() -> None:
    """Execute 'victor greet' on login."""
    state_dir = ensure_state_dir()
    stamp = state_dir / "last-greet"
    today_str = date.today().isoformat()

    first_today = True
    if stamp.exists() and stamp.read_text().strip() == today_str:
        first_today = False
    stamp.write_text(today_str)

    cfg = get_config()
    city = cfg.get("location.city", "Jakarta")
    user_name = cfg.get("user.honorific", "sir")

    now = datetime.now()
    part = "morning" if 4 <= now.hour < 12 else "afternoon" if 12 <= now.hour < 18 else "evening"

    if not first_today:
        speak(f"Good {part}, {user_name}. Welcome back.")
        return

    # First login greeting of the day
    lines = [f"Good {part}, {user_name}. All systems are online."]
    if city:
        try:
            with urllib.request.urlopen(
                f"https://wttr.in/{urllib.parse.quote(city)}?format=j1", timeout=3
            ) as r:
                cur = json.load(r)["current_condition"][0]
                lines.append(
                    f"It is {cur['temp_C']} degrees outside, {cur['weatherDesc'][0]['value'].strip().lower()}."
                )
        except Exception:
            pass

    speak(" ".join(lines))


def cmd_brief() -> None:
    """Execute 'victor brief' (Super+J)."""
    cfg = get_config()
    user = cfg.get("user.honorific", "sir")
    now = datetime.now()
    hour = now.hour % 12 or 12
    ampm = "AM" if now.hour < 12 else "PM"
    time_str = f"{hour}:{now.minute:02d} {ampm}"

    pct, plugged = SystemWatcher.get_battery_status()
    batt_str = f"Battery at {pct} percent{', charging' if plugged else ''}."

    speak(f"It is {time_str}, {user}. {batt_str}")


def cmd_done(status: str, pid: str, command_line: str) -> None:
    """Execute 'victor done <status> <pid> <cmd>' invoked by terminal shell hooks."""
    try:
        active_pid = json.loads(
            subprocess.run(["hyprctl", "activewindow", "-j"], capture_output=True, text=True).stdout or "{}"
        ).get("pid")
    except Exception:
        active_pid = None

    p = int(pid)
    while p > 1:
        if p == active_pid:
            return
        try:
            stat_line = Path(f"/proc/{p}/stat").read_text()
            p = int(stat_line.rsplit(")", 1)[-1].split()[1])
        except Exception:
            break

    name = command_line.split()[0].split("/")[-1] if command_line.strip() else "command"
    if name in ("sudo", "doas") and len(command_line.split()) > 1:
        name = command_line.split()[1]

    if status == "0":
        speak(f"The {name} command has finished, sir.")
    else:
        speak(f"The {name} command has failed, sir.")


def cmd_toggle() -> None:
    """Toggle wake-word listening on or off."""
    ensure_state_dir()
    if LISTEN_OFF_FLAG.exists():
        LISTEN_OFF_FLAG.unlink()
        speak("Listening enabled, sir.")
    else:
        LISTEN_OFF_FLAG.touch()
        speak("Listening disabled, sir.")


@contextmanager
def listener_signal() -> Iterator[threading.Event]:
    requested = threading.Event()
    with LISTEN_PID_FILE.open("a+") as pid_file:
        try:
            fcntl.flock(pid_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as err:
            raise SystemExit("Victor listener is already running.") from err
        previous_term = signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        previous = signal.signal(signal.SIGUSR1, lambda *_: requested.set())
        try:
            pid_file.truncate(0)
            pid_file.write(str(os.getpid()))
            pid_file.flush()
            yield requested
        finally:
            LISTEN_PID_FILE.unlink(missing_ok=True)
            signal.signal(signal.SIGUSR1, previous)
            signal.signal(signal.SIGTERM, previous_term)


def cmd_ask() -> None:
    """Only signal a live listener holding the PID lock."""
    try:
        with LISTEN_PID_FILE.open() as pid_file:
            pid = int(pid_file.read())
            try:
                fcntl.flock(pid_file, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                if pid > 1:
                    os.kill(pid, signal.SIGUSR1)
                    return
    except (OSError, ValueError):
        pass
    speak("My listening module is offline, sir.")


def cmd_watch() -> None:
    """Start hardware and peripheral monitor daemon."""
    cfg = get_config()
    watcher = SystemWatcher(alert_callback=speak_async, config=cfg.get("system_watch", {}))
    watcher.start()
    while True:
        time.sleep(1)


def transcribe(audio: bytes) -> str:
    """Keep Whisper's native allocations out of the idle listener."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "victor.engines.stt"],
            input=audio,
            stdout=subprocess.PIPE,
            timeout=30,
            check=True,
        )
    except (subprocess.SubprocessError, OSError) as err:
        print(f"Transcription failed: {err}", file=sys.stderr)
        return ""
    return result.stdout.decode().strip()


def cmd_listen() -> None:
    """Start continuous wake-word and audio recognition loop."""
    import numpy as np
    from openwakeword.vad import VAD

    from victor.engines.stt.faster_whisper import FasterWhisperEngine

    ensure_state_dir()
    with listener_signal() as requested:
        cfg = get_config()
        router, tts = setup_runtime()

        stt_engine: Optional[FasterWhisperEngine] = None
        if cfg.get("engines.faster_whisper.keep_model_loaded", False):
            stt_engine = FasterWhisperEngine()
            if not stt_engine.initialize(cfg.get("engines.faster_whisper", {})):
                raise SystemExit("Speech model unavailable. Run install.sh first.")

        wake_engine = OpenWakeWordEngine()
        if not wake_engine.initialize(cfg.get("engines.openwakeword", {})):
            raise SystemExit("Wake model unavailable. Run install.sh first.")
        vad = VAD()
        threshold = cfg.get("engines.openwakeword.threshold", 0.5)
        island = cfg.island_component
        followup = 0.0

        def voiced(chunk: bytes) -> bool:
            return bool(vad.predict(np.frombuffer(chunk, dtype=np.int16), frame_size=640) > 0.5)

        while True:
            ignore_listen_off = requested.is_set()
            mic_kwargs = {"ignore_listen_off": True} if ignore_listen_off else {}
            with closing(microphone(**mic_kwargs)) as chunks:
                if not followup:
                    for chunk in chunks:
                        if (
                            requested.is_set()
                            or wake_engine.predict(np.frombuffer(chunk, dtype=np.int16)) >= threshold
                        ):
                            break
                    else:
                        requested.clear()
                        wake_engine.reset()
                        time.sleep(1)
                        continue
                requested.clear()
                notify_island(island, "hear")
                vad.reset_states()
                audio = record_utterance(chunks, voiced, wait=followup or 4)
                followup = 0.0

            # Discard the capture pipe before transcription and playback.
            wake_engine.reset()
            if audio:
                notify_island(island, "think")
                if stt_engine is not None:
                    pcm = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768
                    transcription = stt_engine.transcribe(pcm)
                else:
                    transcription = transcribe(audio)
                if transcription:
                    response = router.route(transcription)
                    confirmed_action = router.confirmed_action
                    router.confirmed_action = None
                    if speak(response, tts):
                        time.sleep(0.25)
                        followup = cfg.get("conversation.followup_seconds", 6)
                        if confirmed_action is not None:
                            threading.Timer(2.0, confirmed_action).start()
            if not followup:
                router.pending_confirmation = None
            notify_island(island, "idle")
