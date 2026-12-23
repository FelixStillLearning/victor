"""Text-to-speech engines package."""

from victor.engines.tts.audio_effects import apply_audio_filter, calculate_envelope
from victor.engines.tts.base import TTSEngine
from victor.engines.tts.piper import PiperTTSEngine

__all__ = ["TTSEngine", "PiperTTSEngine", "calculate_envelope", "apply_audio_filter"]
