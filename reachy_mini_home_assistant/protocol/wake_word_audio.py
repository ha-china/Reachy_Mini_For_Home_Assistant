"""Wake word audio for Home Assistant second verification (WAKE_WORD_AUDIO).

While Home Assistant asks for it (``SubscribeVoiceAssistantRequest`` flag
``WAKE_WORD_AUDIO``), the app keeps the last 1.5 s of microphone audio. On a
detection it sends the start request with the size of that audio, the score and
the threshold, followed right away by the buffered audio and then the live
audio. Home Assistant accepts the wake word (``WAKE_WORD_END``) or rejects it
(``WAKE_WORD_REJECTED``).

The behavior follows the ESPHome firmware (esphome/esphome#21885) and the
Voice PE (esphome/home-assistant-voice-pe#653); the pure helpers mirror
reference/linux-voice-assistant's ``wake_word_audio.py`` in mono, because this
app does not report ``MULTI_CHANNEL_AUDIO``.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass

# pylint: disable=no-name-in-module
from aioesphomeapi.api_pb2 import (  # type: ignore[attr-defined]
    VoiceAssistantAudio,
    VoiceAssistantAudioSettings,
    VoiceAssistantRequest,
)
from aioesphomeapi.model import VoiceAssistantSubscriptionFlag

_LOGGER = logging.getLogger(__name__)

BUFFER_SECONDS = 1.5
"""How much audio before a detection is sent (the ESPHome / Voice PE default)."""

VERIFICATION_TIMEOUT_SECONDS = 2.0
"""How long to wait for Home Assistant's verdict before aborting the run."""

ERROR_SHOWN_SECONDS = 1.0
"""How long a verification timeout error is shown before going idle."""

VERIFICATION_TIMEOUT_CODE = "wake-word-verification-timeout"

# Home Assistant sends this to satellites that lost a wake word to another one
# (homeassistant/components/assist_pipeline, DuplicateWakeUpDetectedError).
DUPLICATE_WAKE_UP_CODE = "duplicate_wake_up_detected"

_BYTES_PER_SAMPLE = 2
_SAMPLE_RATE = 16000
_BUFFER_BYTES = int(BUFFER_SECONDS * _SAMPLE_RATE) * _BYTES_PER_SAMPLE
_SEND_CHUNK_BYTES = 2048


@dataclass(frozen=True)
class WakeWordDetection:
    """Score information of one wake word detection."""

    wake_word_id: str
    score: float
    threshold: float


def is_wake_word_audio_requested(flags: int | None) -> bool:
    """Whether the voice assistant subscription asks for wake word audio.

    :param flags: ``flags`` of the ``SubscribeVoiceAssistantRequest``, None if
        the connection is not subscribed.
    """
    return flags is not None and bool(flags & VoiceAssistantSubscriptionFlag.WAKE_WORD_AUDIO)


def buffer_wake_word_audio(buffer: tuple[bytes, ...], chunk: bytes, buffering: bool) -> tuple[bytes, ...]:
    """Add a block of microphone audio to the buffer, or empty the buffer while paused.

    :param buffer: The buffer so far, oldest block first.
    :param chunk: The new 16-bit mono PCM block.
    :param buffering: False while the feature is off, the microphone is muted
        or a pipeline runs.
    :return: The new buffer; it holds at least 1.5 s once that much was
        recorded, plus at most one block.

    A paused buffer starts empty when it resumes, so audio from before a pause
    is never joined to audio after it.
    """
    if not buffering:
        if buffer:
            _LOGGER.debug("Wake word audio buffer paused, %d bytes dropped", sum(len(old) for old in buffer))
        return ()

    chunks = buffer + (chunk,)
    while len(chunks) > 1 and _total_bytes(chunks[1:]) >= _BUFFER_BYTES:
        chunks = chunks[1:]
    return chunks


def take_wake_word_audio(buffer: tuple[bytes, ...], wake_word_id: str) -> bytes | None:
    """The last 1.5 s of the buffer, for the start request of a detection.

    :param buffer: The buffer so far.
    :param wake_word_id: Id of the detected wake word, for the log.
    :return: The audio, or None if the buffer is empty.
    """
    audio = b"".join(buffer)[-_BUFFER_BYTES:]
    if not audio:
        _LOGGER.debug("No wake word audio for '%s': the buffer is empty", wake_word_id)
        return None
    return audio


def pipeline_audio_settings() -> VoiceAssistantAudioSettings:
    """Audio settings that leave the microphone audio unchanged.

    Home Assistant applies these settings to the microphone audio. Without
    them protobuf sends a volume multiplier of 0.0 and Home Assistant mutes
    the audio. The app processes audio on the XVF3800, so it asks for no
    further processing.
    """
    return VoiceAssistantAudioSettings(noise_suppression_level=0, auto_gain=0, volume_multiplier=1.0)


def start_request(
    wake_word_phrase: str,
    detection: WakeWordDetection,
    audio: bytes,
    conversation_id: str | None = None,
) -> VoiceAssistantRequest:
    """The start request of a run whose wake word Home Assistant verifies.

    :param wake_word_phrase: Name of the wake word in Home Assistant.
    :param detection: The detection, its id is the app's wake word id.
    :param audio: The audio before the detection, sent right after the request.
    :param conversation_id: Conversation tracking id, if any.
    """
    request = VoiceAssistantRequest(
        start=True,
        wake_word_phrase=wake_word_phrase,
        wake_word_id=detection.wake_word_id,
        wake_word_audio_bytes=len(audio),
        wake_word_probability=detection.score,
        wake_word_probability_cutoff=detection.threshold,
        audio_settings=pipeline_audio_settings(),
    )
    if conversation_id:
        request.conversation_id = conversation_id
    return request


def audio_messages(audio: bytes) -> list[VoiceAssistantAudio]:
    """The audio before a detection, split into equally sized messages.

    :param audio: The audio before the detection.
    """
    samples = len(audio) // _BYTES_PER_SAMPLE
    count = min(math.ceil(len(audio) / _SEND_CHUNK_BYTES), samples)
    return [VoiceAssistantAudio(data=_part(audio, index, count)) for index in range(count)]


def _total_bytes(chunks: tuple[bytes, ...]) -> int:
    return sum(len(chunk) for chunk in chunks)


def _part(pcm: bytes, index: int, count: int) -> bytes:
    """Part ``index`` of ``count`` nearly equal parts, cut between samples."""
    samples = len(pcm) // _BYTES_PER_SAMPLE
    return pcm[(samples * index // count) * _BYTES_PER_SAMPLE : (samples * (index + 1) // count) * _BYTES_PER_SAMPLE]
