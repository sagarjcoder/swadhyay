"""The streaming call contract, without a microphone or network."""

import asyncio
import base64
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app import curriculum, providers, voice


class CallTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.ws = SimpleNamespace(send_json=AsyncMock())
        self.ticket = {"course": None}
        self.row = {"revision": 0, "state": {"ended": False, "language": "en"}}
        self.tts = SimpleNamespace(
            convert=AsyncMock(return_value=SimpleNamespace(audios=["wav"]))
        )
        for mock in (
            patch.object(voice, "state", return_value=self.row),
            patch.object(providers, "client", SimpleNamespace(text_to_speech=self.tts)),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def sent(self):
        return [call.args[0] for call in self.ws.send_json.await_args_list]

    async def speak(self, live=True):
        await voice.read_aloud(self.ws, self.ticket, 0, 3, live)

    async def test_live_flash_pcm_and_fixed_greeting(self):
        async def stream(**params):
            self.assertEqual(params["model"], "bulbul:v4-flash")
            self.assertEqual(params["output_audio_codec"], "linear16")
            self.assertEqual(params["speech_sample_rate"], 24000)
            self.assertIn("learn today", params["text"])
            yield b"1"
            yield b"2345"
            yield b"6"

        self.tts.convert_stream = stream
        await self.speak()
        sent = self.sent()
        self.assertEqual([m["event"] for m in sent], ["pcm", "pcm", "complete"])
        self.assertEqual(
            b"".join(base64.b64decode(m["audio"]) for m in sent[:-1]), b"123456"
        )
        self.assertTrue(all(m["id"] == 3 for m in sent))
        self.tts.convert.assert_not_awaited()

    async def test_no_replay_after_partial_stream(self):
        async def stream(**params):
            yield b"12"
            raise TimeoutError()

        self.tts.convert_stream = stream
        await self.speak()
        self.assertEqual([m["event"] for m in self.sent()], ["pcm", "silent"])
        self.tts.convert.assert_not_awaited()

    async def test_fallback_before_audio_and_inline_voice(self):
        async def stream(**params):
            raise TimeoutError()
            yield

        self.tts.convert_stream = stream
        await self.speak()
        await self.speak(False)
        self.assertEqual([m["event"] for m in self.sent()], ["audio", "audio"])
        self.assertEqual(self.tts.convert.await_count, 2)

    async def test_interrupt_cancels_queued_speech(self):
        started = asyncio.Event()

        async def stream(**params):
            yield b"12"
            started.set()
            await asyncio.Event().wait()

        self.tts.convert_stream = stream
        task = asyncio.create_task(self.speak())
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(len(self.sent()), 1)
        self.tts.convert.assert_not_awaited()

    async def test_stale_revision_suppresses_audio(self):
        self.row["revision"] = 1
        await self.speak()
        self.assertEqual(self.sent(), [{"event": "silent", "id": 3}])
        self.tts.convert.assert_not_awaited()

    async def test_spoken_topic_spacing(self):
        for topic in ("Newton SThird Law.", "Newton's third law", "Newton’s 3rd law"):
            plan = await curriculum.plan(topic, {}, "en")
            self.assertEqual(plan["kind"], "physics")
            self.assertEqual(plan["title"], "Newton’s third law")

    async def test_hindi_greeting_before_lesson(self):
        await voice.read_aloud(self.ws, self.ticket, 0, 3, True, "hi")
        kwargs = self.tts.convert.await_args.kwargs
        self.assertEqual(kwargs["language_code"], "hi-IN")
        self.assertIn("सीखना", kwargs["text"])
        self.assertEqual(self.row["state"]["language"], "en")

    async def test_language_metadata_and_spoken_dialogue(self):
        async def events():
            yield SimpleNamespace(
                event="transcript.final", language="hi-IN", text="Mujhe batao"
            )

        await voice.listen(self.ws, events())
        self.assertEqual(self.sent()[0]["language"], "hi")
        self.assertEqual(
            providers.dialogue_parts("आपने दीवार का ज़िक्र किया। क्या हुआ? |", True),
            ["आपने दीवार का ज़िक्र किया।", "क्या हुआ?"],
        )
        self.assertFalse(providers.matches_language("क्या हुआ?", "English"))
        self.assertFalse(providers.matches_language("What happened?", "Hindi"))
