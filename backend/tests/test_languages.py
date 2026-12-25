from types import SimpleNamespace
from typing import get_args
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

from app import harness, providers, routes, tutor, voice
from app.languages import Language, LOCALES, LESSON_TEXT
from app.lessons import SKILLS


class LanguageTest(IsolatedAsyncioTestCase):
    def test_profile_lesson_and_model_share_language_codes(self):
        self.assertEqual(set(get_args(Language)), set(LOCALES))
        self.assertEqual(len(LESSON_TEXT), 10)
        for code, locale in LOCALES.items():
            with self.subTest(code=code):
                user = routes.Profile(
                    name="Learner",
                    age=22,
                    background="Student",
                    goal="Learn",
                    language=code,
                )
                self.assertEqual(user.safe()["language"], code)
                self.assertEqual(
                    routes.Topic(topic="Science", language=code).language, code
                )
                self.assertEqual(
                    tutor.Decision(
                        reply=locale.greeting,
                        intent="instruction",
                        focus="0",
                        language=code,
                    ).language,
                    code,
                )
                self.assertTrue(
                    providers.matches_language(locale.greeting, locale.name)
                )
                if code in LESSON_TEXT:
                    self.assertFalse(
                        providers.matches_language("Only English.", locale.name)
                    )
                    self.assertIn(
                        locale.name, providers.language_instruction(locale.name)
                    )
        with self.assertRaises(ValidationError):
            routes.Topic(topic="Science", language="xx")

    async def test_switch_language_on_existing_lesson(self):
        profile = dict(
            band="18+",
            level="regular",
            background="Student",
            goal="Learn",
            language="en",
        )
        state = harness.fresh(
            dict(title="Physics", kind="physics", skills=SKILLS), profile
        )
        state["agent"] = True
        state["stats"]["force"]["level"] = 3
        for code in LESSON_TEXT:
            with self.subTest(code=code):
                event = harness.Event(
                    course=uuid4(),
                    request_id=uuid4(),
                    revision=0,
                    action="settings",
                    language=code,
                )
                locale = LOCALES[code]
                with (
                    patch.object(providers, "client", object()),
                    patch.object(
                        providers,
                        "chat_json",
                        return_value=dict(
                            reply=locale.greeting, intent="conversation", focus="force"
                        ),
                    ),
                ):
                    state = await harness.step(state, event, profile=profile)
                view = harness.view(state)
                self.assertEqual(view["question"], locale.greeting)
                self.assertEqual(view["language"], code)
                self.assertEqual(view["stats"]["force"]["level"], 3)
                for title in [view["title"], *view["titles"].values()]:
                    self.assertTrue(providers.matches_language(title, locale.name))

    async def test_voice_language_and_greeting(self):
        tts = SimpleNamespace(
            convert=AsyncMock(return_value=SimpleNamespace(audios=["wav"]))
        )
        ws = SimpleNamespace(send_json=AsyncMock())
        row = {"revision": 0, "state": {"ended": False, "language": "en"}}
        with (
            patch.object(voice, "state", return_value=row),
            patch.object(providers, "client", SimpleNamespace(text_to_speech=tts)),
        ):
            for code, locale in LOCALES.items():
                with self.subTest(code=code):
                    tts.convert.reset_mock()
                    await voice.read_aloud(ws, {"course": None}, 0, 1, False, code)
                    if code == "as":
                        tts.convert.assert_not_awaited()
                        self.assertEqual(
                            ws.send_json.await_args.args[0]["event"], "silent"
                        )
                        continue
                    args = tts.convert.await_args.kwargs
                    self.assertEqual(
                        args["language_code"],
                        {"or": "od-IN", "mix": "hi-IN"}.get(code, code + "-IN"),
                    )
                    self.assertEqual(args["text"], locale.greeting)
        self.assertEqual(row["state"]["language"], "en")

    def test_literal_decorations_include_combining_vowels(self):
        for word in ("நன்றி", "নমস্কার", "നന്ദി", "धन्यवाद"):
            self.assertEqual(tutor.MemoryChange(prefix=word).prefix, word)
        with self.assertRaises(ValidationError):
            tutor.MemoryChange(prefix="<tag>")

    async def test_transcript_metadata(self):
        async def events():
            for code in ["mr", "or", "od", "te", "bn", "gu", "kn", "ta", "pa", "ml"]:
                yield SimpleNamespace(
                    event="transcript.final", language=code + "-IN", text="test"
                )

        ws = SimpleNamespace(send_json=AsyncMock())
        await voice.listen(ws, events())
        self.assertEqual(
            [call.args[0]["language"] for call in ws.send_json.await_args_list],
            ["mr", "or", "or", "te", "bn", "gu", "kn", "ta", "pa", "ml"],
        )
