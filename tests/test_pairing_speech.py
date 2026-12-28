"""Unit tests for pairing code speech via Home Assistant TTS."""

import asyncio
import types
import unittest

from reachy_mini_home_assistant.audio.pairing_speech import (
    PairingSpeaker,
    build_pairing_message,
    resolve_pairing_language,
)


class ResolveLanguageTests(unittest.TestCase):
    def test_exact_match(self):
        self.assertEqual(resolve_pairing_language(("zh-CN",)), "zh-cn")
        self.assertEqual(resolve_pairing_language(("en",)), "en")
        self.assertEqual(resolve_pairing_language(("ja",)), "ja")

    def test_base_language_match(self):
        self.assertEqual(resolve_pairing_language(("pt-BR",)), "pt-br")
        self.assertEqual(resolve_pairing_language(("zh-Hans",)), "zh-cn")
        self.assertEqual(resolve_pairing_language(("nn-NO",)), "nb")

    def test_alias_match(self):
        self.assertEqual(resolve_pairing_language(("pt",)), "pt-br")
        self.assertEqual(resolve_pairing_language(("no",)), "nb")

    def test_fallback_to_english(self):
        self.assertEqual(resolve_pairing_language(("xx-YY",)), "en")
        self.assertEqual(resolve_pairing_language(()), "en")
        self.assertEqual(resolve_pairing_language(None), "en")

    def test_first_preference_wins(self):
        self.assertEqual(resolve_pairing_language(("xx", "de")), "de")


class MessageTests(unittest.TestCase):
    def test_message_is_phrase_plus_spaced_digits(self):
        message = build_pairing_message("123456", "zh-CN")
        self.assertEqual(message, "配对码是 1 2 3 4 5 6")

    def test_english_fallback_message(self):
        message = build_pairing_message("123456", "xx-YY")
        self.assertEqual(message, "Your pairing code is 1 2 3 4 5 6")


def _make_player():
    player = types.SimpleNamespace(play_logs=[], stop_count=0)

    def play(url, done_callback=None, stop_first=True):
        player.play_logs.append(url)

    def stop():
        player.stop_count += 1

    player.play = play
    player.stop = stop
    return player


class PairingSpeakerTests(unittest.TestCase):
    def test_clear_code_stops_playback(self):
        player = _make_player()
        speaker = PairingSpeaker(player)
        asyncio.run(speaker(None, languages=("en",)))
        self.assertEqual(player.stop_count, 1)
        self.assertEqual(player.play_logs, [])

    def test_fetch_skipped_without_ha_config(self):
        from reachy_mini_home_assistant.core.config import Config

        original = (Config.home_assistant.url, Config.home_assistant.token)
        try:
            Config.home_assistant.url = ""
            Config.home_assistant.token = ""
            player = _make_player()
            speaker = PairingSpeaker(player)
            asyncio.run(speaker("123456", languages=("de",)))
            self.assertEqual(player.play_logs, [])
        finally:
            Config.home_assistant.url, Config.home_assistant.token = original

    def test_fetch_builds_authenticated_request_and_plays_url(self):
        from reachy_mini_home_assistant.core.config import Config

        original = (Config.home_assistant.url, Config.home_assistant.token, Config.home_assistant.tts_platform)
        requests_calls = []

        try:
            Config.home_assistant.url = "http://ha.test:8123"
            Config.home_assistant.token = "secret-token"
            Config.home_assistant.tts_platform = "google_translate"

            import reachy_mini_home_assistant.audio.pairing_speech as ps

            def fake_post(url, json=None, headers=None, timeout=None):
                requests_calls.append({"url": url, "json": json, "headers": headers})
                return types.SimpleNamespace(
                    raise_for_status=lambda: None, json=lambda: {"url": "http://ha.test:8123/api/tts_proxy/x.mp3"}
                )

            real_post = ps.requests.post
            ps.requests.post = fake_post
            try:
                player = _make_player()
                speaker = PairingSpeaker(player)
                asyncio.run(speaker("654321", languages=("zh-CN",)))
            finally:
                ps.requests.post = real_post

            self.assertEqual(len(requests_calls), 1)
            call = requests_calls[0]
            self.assertEqual(call["url"], "http://ha.test:8123/api/tts_get_url")
            self.assertEqual(call["headers"]["Authorization"], "Bearer secret-token")
            self.assertEqual(call["json"]["platform"], "google_translate")
            self.assertEqual(call["json"]["message"], "配对码是 6 5 4 3 2 1")
            self.assertEqual(call["json"]["options"]["language"], "zh-cn")
            self.assertEqual(player.play_logs, ["http://ha.test:8123/api/tts_proxy/x.mp3"])
        finally:
            Config.home_assistant.url, Config.home_assistant.token, Config.home_assistant.tts_platform = original

    def test_platform_autodetected_from_ha_entities(self):
        from reachy_mini_home_assistant.core.config import Config

        original = (Config.home_assistant.url, Config.home_assistant.token, Config.home_assistant.tts_platform)
        try:
            Config.home_assistant.url = "http://ha.test:8123"
            Config.home_assistant.token = "secret-token"
            Config.home_assistant.tts_platform = ""

            import reachy_mini_home_assistant.audio.pairing_speech as ps

            def fake_get(url, headers=None, timeout=None):
                return types.SimpleNamespace(
                    raise_for_status=lambda: None,
                    json=lambda: [
                        {"entity_id": "tts.piper", "state": "unavailable"},
                        {"entity_id": "tts.google_translate", "state": "idle"},
                    ],
                )

            posts = []

            def fake_post(url, json=None, headers=None, timeout=None):
                posts.append(json)
                return types.SimpleNamespace(
                    raise_for_status=lambda: None, json=lambda: {"url": "http://ha.test:8123/api/tts_proxy/x.mp3"}
                )

            real_post, real_get = ps.requests.post, ps.requests.get
            ps.requests.post, ps.requests.get = fake_post, fake_get
            try:
                player = _make_player()
                speaker = PairingSpeaker(player)
                asyncio.run(speaker("123456", languages=("en",)))
            finally:
                ps.requests.post, ps.requests.get = real_post, real_get

            # Skips the unavailable entity and uses the usable one.
            self.assertEqual(posts[0]["platform"], "google_translate")
            self.assertEqual(player.play_logs, ["http://ha.test:8123/api/tts_proxy/x.mp3"])
        finally:
            Config.home_assistant.url, Config.home_assistant.token, Config.home_assistant.tts_platform = original

    def test_language_retry_falls_back_to_default_language(self):
        from reachy_mini_home_assistant.core.config import Config

        original = (Config.home_assistant.url, Config.home_assistant.token, Config.home_assistant.tts_platform)
        try:
            Config.home_assistant.url = "http://ha.test:8123"
            Config.home_assistant.token = "secret-token"
            Config.home_assistant.tts_platform = "piper"

            import reachy_mini_home_assistant.audio.pairing_speech as ps

            posts = []

            def fake_post(url, json=None, headers=None, timeout=None):
                posts.append({**json, "options": dict(json["options"])})
                if json["options"].get("language"):
                    raise OSError("language not supported")
                return types.SimpleNamespace(
                    raise_for_status=lambda: None, json=lambda: {"url": "http://ha.test:8123/api/tts_proxy/y.mp3"}
                )

            real_post = ps.requests.post
            ps.requests.post = fake_post
            try:
                player = _make_player()
                speaker = PairingSpeaker(player)
                asyncio.run(speaker("123456", languages=("zh-CN",)))
            finally:
                ps.requests.post = real_post

            self.assertEqual(len(posts), 2)
            self.assertEqual(posts[0]["options"]["language"], "zh-cn")
            self.assertEqual(posts[1]["options"], {})
            self.assertEqual(player.play_logs, ["http://ha.test:8123/api/tts_proxy/y.mp3"])
        finally:
            Config.home_assistant.url, Config.home_assistant.token, Config.home_assistant.tts_platform = original

    def test_http_failure_plays_nothing(self):
        from reachy_mini_home_assistant.core.config import Config

        original = (Config.home_assistant.url, Config.home_assistant.token)
        try:
            Config.home_assistant.url = "http://ha.test:8123"
            Config.home_assistant.token = "secret-token"

            import reachy_mini_home_assistant.audio.pairing_speech as ps

            def fake_post(*args, **kwargs):
                raise OSError("connection refused")

            real_post = ps.requests.post
            ps.requests.post = fake_post
            try:
                player = _make_player()
                speaker = PairingSpeaker(player)
                asyncio.run(speaker("123456", languages=("en",)))
            finally:
                ps.requests.post = real_post

            self.assertEqual(player.play_logs, [])
        finally:
            Config.home_assistant.url, Config.home_assistant.token = original


class WiringTests(unittest.TestCase):
    def test_build_sendspin_client_wires_speaker_and_display(self):
        import sys

        sys.path.insert(0, ".")

        async def build():
            from reachy_mini_home_assistant.audio.audio_player import AudioPlayer

            player = AudioPlayer(reachy_mini=None)
            player._sendspin_enabled = False
            return player._build_sendspin_client(object())

        client = asyncio.run(build())

        display = client.pairing_code_display
        speaker = client.pairing_code_speaker
        self.assertIsNotNone(display)
        self.assertIsNotNone(speaker)
        # PairingCodeSpeaker protocol: callable returning an awaitable.
        self.assertTrue(callable(speaker))
        self.assertTrue(hasattr(type(speaker), "__call__"))


if __name__ == "__main__":
    unittest.main()
