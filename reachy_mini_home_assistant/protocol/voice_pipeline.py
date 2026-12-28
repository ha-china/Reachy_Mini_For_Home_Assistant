"""Voice pipeline helpers for `VoiceSatelliteProtocol`."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from aioesphomeapi.model import VoiceAssistantEventType, VoiceAssistantTimerEventType

if TYPE_CHECKING:
    from aioesphomeapi.api_pb2 import VoiceAssistantTimerEventResponse  # type: ignore[attr-defined]

    from .satellite import VoiceSatelliteProtocol

_LOGGER = logging.getLogger(__name__)
_THINKING_SOUND = Path(__file__).resolve().parent.parent / "sounds" / "processing.wav"


def handle_voice_event(
    protocol: VoiceSatelliteProtocol, event_type: VoiceAssistantEventType, data: dict[str, str]
) -> None:
    _LOGGER.debug("Voice event: type=%s, data=%s", event_type.name, data)

    # After an abort (stop word, reject, timeout) the remaining events of the
    # run are ignored until its RUN_END or the next RUN_START.
    if getattr(protocol, "_run_aborted", False) and event_type != VoiceAssistantEventType.VOICE_ASSISTANT_RUN_START:
        _LOGGER.debug("Ignoring voice event %s of the aborted run", event_type.name)
        if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_RUN_END:
            protocol._run_aborted = False
            protocol._run_requested = False
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_RUN_START:
        protocol._pipeline_active = True
        protocol._is_streaming_audio = True
        protocol._tts_url = data.get("url")
        protocol._tts_played = False
        protocol._continue_conversation = False
        protocol._reachy_on_listening()
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_WAKE_WORD_END:
        # Home Assistant accepted the wake word: stop waiting for the verdict
        # and start ducking now (a verified run starts without ducking).
        if protocol._cancel_verdict("accepted"):
            protocol.duck()
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_WAKE_WORD_REJECTED:
        if not protocol._cancel_verdict("rejected"):
            _LOGGER.debug("Ignoring wake word rejection, no verdict was pending")
            return
        # Home Assistant ends the run itself; stop streaming and go idle quietly.
        protocol._is_streaming_audio = False
        protocol._run_requested = False
        protocol._run_aborted = True
        protocol._pipeline_active = False
        protocol._reachy_on_idle()
        return

    if event_type in (
        VoiceAssistantEventType.VOICE_ASSISTANT_STT_VAD_END,
        VoiceAssistantEventType.VOICE_ASSISTANT_STT_END,
    ):
        protocol._is_streaming_audio = False
        protocol._reachy_on_thinking()
        # Play optional thinking sound
        if protocol.state.preferences.thinking_sound_enabled:
            protocol.state.tts_player.play(str(_THINKING_SOUND))
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_INTENT_START:
        _LOGGER.debug("Intent processing started")
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_ERROR:
        _LOGGER.warning("Voice pipeline error: %s", data)
        protocol._cancel_verdict("error")
        protocol._pipeline_active = False
        protocol._is_streaming_audio = False
        protocol._tts_played = False
        protocol._continue_conversation = False
        protocol.unduck()
        protocol._reachy_on_idle()
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_INTENT_PROGRESS:
        if data.get("tts_start_streaming") == "1":
            protocol.play_tts()
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_INTENT_END:
        if data.get("continue_conversation") == "1":
            protocol._continue_conversation = True
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_TTS_START:
        _LOGGER.debug("TTS_START event received, triggering speaking animation")
        protocol._reachy_on_speaking()
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_TTS_END:
        protocol._tts_url = data.get("url")
        protocol.play_tts()
        return

    if event_type == VoiceAssistantEventType.VOICE_ASSISTANT_RUN_END:
        protocol._is_streaming_audio = False
        protocol._run_requested = False
        protocol._run_aborted = False
        protocol._cancel_verdict("run ended")
        if not protocol._tts_played:
            protocol._pipeline_active = False
            protocol._tts_finished()
        protocol._tts_played = False


def handle_timer_event(
    protocol: VoiceSatelliteProtocol,
    event_type: VoiceAssistantTimerEventType,
    msg: VoiceAssistantTimerEventResponse,
) -> None:
    _LOGGER.debug("Timer event: type=%s", event_type.name)
    if event_type == VoiceAssistantTimerEventType.VOICE_ASSISTANT_TIMER_FINISHED and not protocol._timer_finished:
        protocol.state.active_wake_words.add(protocol.state.stop_word.id)
        protocol._set_stop_word_active(True)
        protocol._timer_finished = True
        protocol._timer_ring_start = time.monotonic()
        protocol.duck()
        protocol._play_timer_finished()
        protocol._reachy_on_timer_finished()


def stop(protocol: VoiceSatelliteProtocol) -> None:
    # A verified run that Home Assistant has not answered yet is aborted there.
    protocol._cancel_verdict("stopped")
    if getattr(protocol, "_run_requested", False) and protocol._pipeline_active:
        protocol._abort_run()

    protocol._pipeline_active = False
    protocol._is_streaming_audio = False
    protocol._continue_conversation = False
    protocol._pending_voice_request = None
    protocol.state.active_wake_words.discard(protocol.state.stop_word.id)
    protocol._set_stop_word_active(False)

    if protocol._timer_finished:
        protocol._timer_finished = False
        protocol._timer_ring_start = None
        protocol.unduck()
        protocol.state.tts_player.stop()
        _LOGGER.debug("Stopping timer finished sound")
    else:
        protocol.state.tts_player.stop()
        _LOGGER.debug("TTS response stopped manually")
        protocol._tts_url = None
        protocol._tts_played = True
        protocol._tts_finished()


def play_tts(protocol: VoiceSatelliteProtocol) -> None:
    if (not protocol._tts_url) or protocol._tts_played:
        return
    protocol._tts_played = True
    _LOGGER.debug("Playing TTS response: %s", protocol._tts_url)
    protocol.state.active_wake_words.add(protocol.state.stop_word.id)
    protocol._set_stop_word_active(True)
    protocol.state.tts_player.play(protocol._tts_url, done_callback=protocol._tts_finished)


def duck(protocol: VoiceSatelliteProtocol) -> None:
    _LOGGER.debug("Ducking music")
    protocol.state.music_player.duck()
    protocol.state.music_player.pause_sendspin()


def unduck(protocol: VoiceSatelliteProtocol) -> None:
    _LOGGER.debug("Unducking music")
    protocol.state.music_player.unduck()
    protocol.state.music_player.resume_sendspin()


def play_timer_finished(protocol: VoiceSatelliteProtocol) -> None:
    if not protocol._timer_finished:
        protocol._timer_ring_start = None
        protocol.unduck()
        return

    if protocol._timer_ring_start is not None:
        elapsed = time.monotonic() - protocol._timer_ring_start
        if elapsed >= protocol.state.timer_max_ring_seconds:
            _LOGGER.info(
                "Timer auto-stopped after %.0f seconds (max=%.0f)",
                elapsed,
                protocol.state.timer_max_ring_seconds,
            )
            protocol._timer_finished = False
            protocol._timer_ring_start = None
            protocol.state.active_wake_words.discard(protocol.state.stop_word.id)
            protocol._set_stop_word_active(False)
            protocol.unduck()
            return

    protocol.state.tts_player.play(
        protocol.state.timer_finished_sound,
        done_callback=lambda: threading.Timer(1.0, protocol._play_timer_finished).start(),
    )
