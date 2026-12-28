"""Unit tests for wake word second verification (WAKE_WORD_AUDIO)."""

import unittest

from aioesphomeapi.api_pb2 import VoiceAssistantRequest  # type: ignore[attr-defined]
from aioesphomeapi.model import VoiceAssistantEventType, VoiceAssistantFeature, VoiceAssistantSubscriptionFlag

from reachy_mini_home_assistant.protocol import voice_pipeline
from reachy_mini_home_assistant.protocol.wake_word_audio import (
    BUFFER_SECONDS,
    WakeWordDetection,
    audio_messages,
    buffer_wake_word_audio,
    is_wake_word_audio_requested,
    start_request,
    take_wake_word_audio,
)

_SAMPLE_RATE = 16000
_BLOCK_BYTES = 512 * 2  # 32 ms of 16-bit mono audio
_BLOCK = b"\x01\x02" * 512


class IsWakeWordAudioRequestedTests(unittest.TestCase):
    def test_requested_flag(self):
        flags = VoiceAssistantSubscriptionFlag.WAKE_WORD_AUDIO
        self.assertTrue(is_wake_word_audio_requested(int(flags)))

    def test_not_requested_without_flag(self):
        self.assertFalse(is_wake_word_audio_requested(0))
        self.assertFalse(is_wake_word_audio_requested(None))

    def test_feature_flag_value_is_reported(self):
        self.assertTrue(bool(int(VoiceAssistantFeature.WAKE_WORD_AUDIO)))


class BufferTests(unittest.TestCase):
    def test_buffer_keeps_about_one_and_a_half_seconds(self):
        buffer: tuple[bytes, ...] = ()
        blocks_needed = int(BUFFER_SECONDS * _SAMPLE_RATE * 2 / _BLOCK_BYTES) + 3
        for _ in range(blocks_needed):
            buffer = buffer_wake_word_audio(buffer, _BLOCK, buffering=True)
        audio = take_wake_word_audio(buffer, "okay_nabu")
        self.assertIsNotNone(audio)
        assert audio is not None
        self.assertGreaterEqual(len(audio), int(BUFFER_SECONDS * _SAMPLE_RATE) * 2 - _BLOCK_BYTES)
        self.assertLessEqual(len(audio), int(BUFFER_SECONDS * _SAMPLE_RATE) * 2 + _BLOCK_BYTES)

    def test_paused_buffer_starts_empty_when_resumed(self):
        buffer = buffer_wake_word_audio((), _BLOCK, buffering=True)
        self.assertTrue(buffer)
        self.assertEqual(buffer_wake_word_audio(buffer, _BLOCK, buffering=False), ())
        self.assertEqual(buffer_wake_word_audio((), _BLOCK, buffering=False), ())


class RequestTests(unittest.TestCase):
    def test_start_request_carries_audio_size_and_score(self):
        detection = WakeWordDetection(wake_word_id="okay_nabu", score=0.91, threshold=0.85)
        audio = _BLOCK * 10
        request = start_request("Okay Nabu", detection, audio, conversation_id="conv-1")
        self.assertIsInstance(request, VoiceAssistantRequest)
        self.assertTrue(request.start)
        self.assertEqual(request.wake_word_phrase, "Okay Nabu")
        self.assertEqual(request.wake_word_id, "okay_nabu")
        self.assertEqual(request.wake_word_audio_bytes, len(audio))
        self.assertAlmostEqual(request.wake_word_probability, 0.91)
        self.assertAlmostEqual(request.wake_word_probability_cutoff, 0.85)
        self.assertEqual(request.conversation_id, "conv-1")
        self.assertEqual(request.audio_settings.volume_multiplier, 1.0)
        self.assertEqual(request.audio_settings.noise_suppression_level, 0)
        self.assertEqual(request.audio_settings.auto_gain, 0)

    def test_audio_messages_cover_all_bytes(self):
        audio = _BLOCK * 10
        messages = audio_messages(audio)
        self.assertGreater(len(messages), 0)
        self.assertEqual(b"".join(m.data for m in messages), audio)


def _make_protocol(**extra):
    import types

    protocol = types.SimpleNamespace(
        _pipeline_active=True,
        _is_streaming_audio=True,
        _tts_played=False,
        _tts_url=None,
        _continue_conversation=False,
        _run_requested=True,
        _run_aborted=False,
        _verdict_cancel_reason=None,
        _duck_calls=0,
        _idle_calls=0,
        _listening_calls=0,
        state=types.SimpleNamespace(
            active_wake_words=set(),
            tts_player=types.SimpleNamespace(play=lambda *a, **k: None),
        ),
    )
    protocol._cancel_verdict = lambda reason: setattr(
        protocol, "_verdict_cancel_reason", reason
    ) or True
    protocol.duck = lambda: setattr(protocol, "_duck_calls", protocol._duck_calls + 1)
    protocol._reachy_on_idle = lambda: setattr(protocol, "_idle_calls", protocol._idle_calls + 1)
    protocol._reachy_on_listening = lambda: setattr(
        protocol, "_listening_calls", protocol._listening_calls + 1
    )
    for key, value in extra.items():
        setattr(protocol, key, value)
    return protocol


class VoiceEventTests(unittest.TestCase):
    def test_wake_word_end_cancels_verdict_and_ducks(self):
        protocol = _make_protocol()
        voice_pipeline.handle_voice_event(protocol, VoiceAssistantEventType.VOICE_ASSISTANT_WAKE_WORD_END, {})
        self.assertEqual(protocol._verdict_cancel_reason, "accepted")
        self.assertEqual(protocol._duck_calls, 1)
        self.assertTrue(protocol._pipeline_active)

    def test_wake_word_rejected_goes_idle_quietly(self):
        protocol = _make_protocol()
        voice_pipeline.handle_voice_event(protocol, VoiceAssistantEventType.VOICE_ASSISTANT_WAKE_WORD_REJECTED, {})
        self.assertEqual(protocol._verdict_cancel_reason, "rejected")
        self.assertFalse(protocol._is_streaming_audio)
        self.assertFalse(protocol._pipeline_active)
        self.assertFalse(protocol._run_requested)
        self.assertTrue(protocol._run_aborted)
        self.assertEqual(protocol._idle_calls, 1)

    def test_rejection_without_pending_verdict_is_ignored(self):
        protocol = _make_protocol()
        protocol._cancel_verdict = lambda reason: False
        voice_pipeline.handle_voice_event(protocol, VoiceAssistantEventType.VOICE_ASSISTANT_WAKE_WORD_REJECTED, {})
        self.assertFalse(protocol._run_aborted)
        self.assertEqual(protocol._idle_calls, 0)

    def test_events_after_abort_are_ignored_until_run_end(self):
        protocol = _make_protocol(_run_aborted=True)
        voice_pipeline.handle_voice_event(protocol, VoiceAssistantEventType.VOICE_ASSISTANT_STT_VAD_START, {})
        self.assertTrue(protocol._run_aborted)
        voice_pipeline.handle_voice_event(protocol, VoiceAssistantEventType.VOICE_ASSISTANT_RUN_END, {})
        self.assertFalse(protocol._run_aborted)
        self.assertFalse(protocol._run_requested)


if __name__ == "__main__":
    unittest.main()
