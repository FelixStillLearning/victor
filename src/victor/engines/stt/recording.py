"""16 kHz mono PCM capture and utterance boundaries."""

import json
import subprocess
import time
from collections.abc import Callable, Generator, Iterable
from typing import Any

from victor.core.ipc import LISTEN_OFF_FLAG, is_speaking

CHUNK = 1280  # 80 ms


def mic_busy(own_pid: int | None) -> bool:
    """Ignore speaker monitors and Victor's own parec stream."""

    def streams(kind: str) -> list[dict[str, Any]]:
        result = subprocess.run(
            ["pactl", "-f", "json", "list", kind], capture_output=True, timeout=2, check=True
        )
        return list(json.loads(result.stdout))

    try:
        outputs = streams("source-outputs")
        other = [
            o
            for o in outputs
            if not o.get("corked")
            and (
                own_pid is None or str(o.get("properties", {}).get("application.process.id")) != str(own_pid)
            )
        ]
        if not other:
            return False
        monitors = {str(s["index"]) for s in streams("sources") if str(s["name"]).endswith(".monitor")}
        return any(str(o["source"]) not in monitors for o in other)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return True


def microphone(ignore_listen_off: bool = False) -> Generator[bytes, None, None]:
    """End the stream on interruption so no queued speech survives a pause."""
    if (not ignore_listen_off and LISTEN_OFF_FLAG.exists()) or is_speaking() or mic_busy(None):
        return
    rec = subprocess.Popen(
        ["parec", "--raw", "--rate=16000", "--channels=1", "--format=s16le", "--latency-msec=80"],
        stdout=subprocess.PIPE,
    )
    try:
        assert rec.stdout is not None
        next_check = time.monotonic() + 1
        while True:
            chunk = rec.stdout.read(CHUNK * 2)
            if (
                len(chunk) != CHUNK * 2
                or is_speaking()
                or (not ignore_listen_off and LISTEN_OFF_FLAG.exists())
            ):
                return
            if time.monotonic() >= next_check:
                if mic_busy(rec.pid):
                    return
                next_check = time.monotonic() + 1
            yield chunk
    finally:
        rec.kill()
        rec.wait()
        if rec.stdout:
            rec.stdout.close()


def record_utterance(chunks: Iterable[bytes], voiced: Callable[[bytes], bool], wait: float = 4) -> bytes:
    """Wait for speech, then stop after 720 ms of silence or eight seconds."""
    frames: list[bytes] = []
    silent = 0
    started = False
    for i, chunk in enumerate(chunks, 1):
        frames.append(chunk)
        if voiced(chunk):
            started = True
            silent = 0
        elif started:
            silent += 1
        else:
            if i * CHUNK >= wait * 16000:
                return b""
            frames = frames[-3:]  # Keep the onset while Silero detects speech.
        if silent >= 9 or len(frames) >= 100:
            return b"".join(frames)
    return b""
