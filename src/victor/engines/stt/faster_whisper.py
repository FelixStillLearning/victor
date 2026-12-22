"""Faster-Whisper CTranslate2 transcription engine."""

from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from victor.engines.stt.base import STTEngine


class FasterWhisperEngine(STTEngine):
    """Transcription engine utilizing Faster-Whisper and CTranslate2."""

    def __init__(self) -> None:
        self.model = None
        self.language = "auto"

    def initialize(self, config: Dict[str, Any]) -> bool:
        self.language = config.get("language", "auto")
        model_size = config.get("model_size", "small")
        local_model = Path.home() / ".local/share/victor/whisper-small"
        if model_size == "small" and local_model.is_dir():
            model_size = str(local_model)
        device = config.get("device", "cpu")
        compute_type = config.get("compute_type", "int8")
        threads = config.get("threads", 8)

        try:
            from faster_whisper import WhisperModel

            self.model = WhisperModel(
                model_size,
                device=device,
                compute_type=compute_type,
                cpu_threads=threads,
                local_files_only=True,
            )
            return True
        except Exception as err:
            print(f"Warning: Failed to load Faster-Whisper model: {err}")
            return False

    def transcribe(self, audio_data: np.ndarray, language: Optional[str] = None) -> str:
        if self.model is None:
            return ""
        try:
            language = language or self.language
            segments, info = self.model.transcribe(
                audio_data,
                language=None if language in (None, "auto") else language,
                beam_size=1,
                condition_on_previous_text=False,
                initial_prompt="Hey Jarvis. Jam berapa sekarang? Buka Discord, catat, putar lagu, pindah ke workspace. What time is it? Open Spotify, next song.",
            )
            # Short Indonesian commands are often misclassified as weak English.
            if (
                language == "auto"
                and info.language != "id"
                and (info.language != "en" or info.language_probability < 0.5)
            ):
                return self.transcribe(audio_data, language="id")
            return " ".join(s.text for s in segments).strip()
        except Exception:
            return ""
