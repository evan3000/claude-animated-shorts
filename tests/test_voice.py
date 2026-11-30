"""Offline regression tests: the edge-tts network stream is mocked, not timings."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from voice.generate_voices import WordsGenerator, main


ROOT = Path(__file__).resolve().parents[1]
EVENTS = [
    {"type": "audio", "data": b"mp3-chunk-1"},
    {"type": "WordBoundary", "text": "Olá", "offset": 1_000_000, "duration": 2_000_000},
    {"type": "SentenceBoundary", "text": "Olá Brasil"},
    {"type": "WordBoundary", "text": "Brasil", "offset": 6_000_000, "duration": 5_000_000},
    {"type": "audio", "data": b"mp3-chunk-2"},
]
EXPECTED = [
    {"word": "Olá", "s": 0.1, "e": 0.3},
    {"word": "Brasil", "s": 0.6, "e": 1.1},
]


def fake_edge(events=EVENTS, error=None):
    class Communicator:
        async def stream(self):
            for event in events:
                yield event
            if error is not None:
                raise error

    return types.SimpleNamespace(Communicate=Mock(return_value=Communicator()))


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.output = Path(self.temporary.name) / "output"

    def test_audio_and_exact_word_boundaries(self):
        edge = fake_edge()
        with patch.dict(sys.modules, {"edge_tts": edge}):
            generator = WordsGenerator("Olá Brasil")
            audio = generator.generate_words(self.output)
        edge.Communicate.assert_called_once_with(
            text="Olá Brasil", voice="pt-BR-FranciscaNeural", boundary="WordBoundary"
        )
        self.assertEqual(Path(audio).name, "voice.mp3")
        self.assertEqual(Path(audio).read_bytes(), b"mp3-chunk-1mp3-chunk-2")
        words = json.loads((self.output / "words.json").read_text(encoding="utf-8"))
        self.assertEqual(words, EXPECTED)  # Unequal durations and pause must survive.
        self.assertEqual(generator.words_data, EXPECTED)
        self.assertEqual([w["word"] for w in words], "Olá Brasil".split())
        self.assertLess(words[0]["e"], words[1]["s"])

    def test_repeated_generation_does_not_accumulate_words(self):
        with patch.dict(sys.modules, {"edge_tts": fake_edge()}):
            generator = WordsGenerator("Olá Brasil")
            generator.generate_words(self.output)
            generator.generate_words(self.output)
        self.assertEqual(generator.words_data, EXPECTED)

    def test_stream_error_propagates_and_preserves_previous_output(self):
        self.output.mkdir()
        for name in ("voice.mp3", "words.json"):
            (self.output / name).write_bytes(b"previous output")
        error = RuntimeError("edge service unavailable")
        with patch.dict(sys.modules, {"edge_tts": fake_edge(error=error)}):
            generator = WordsGenerator("Olá Brasil")
            with self.assertRaises(RuntimeError) as caught:
                generator.generate_words(self.output)
        self.assertIs(caught.exception, error)
        self.assertEqual(generator.words_data, [])
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), ["voice.mp3", "words.json"])
        for name in ("voice.mp3", "words.json"):
            self.assertEqual((self.output / name).read_bytes(), b"previous output")

    def test_missing_dependency_raises_without_output(self):
        with patch.dict(sys.modules, {"edge_tts": None}):
            with self.assertRaises(ModuleNotFoundError):
                WordsGenerator("Olá Brasil").generate_words(self.output)
        self.assertFalse(self.output.exists())

    def test_missing_audio_or_boundaries_raise(self):
        for events, message in [
            ([], "no audio"),
            ([EVENTS[0]], "no WordBoundary"),
            ([EVENTS[1]], "no audio"),
        ]:
            with self.subTest(message=message):
                with patch.dict(sys.modules, {"edge_tts": fake_edge(events)}):
                    with self.assertRaisesRegex(ValueError, message):
                        WordsGenerator("Olá Brasil").generate_words(self.output)
                self.assertEqual(list(self.output.iterdir()), [])

    def test_bad_boundaries_are_rejected_not_repaired(self):
        for changes in [
            {"offset": -1}, {"duration": 0}, {"duration": -1},
            {"offset": float("nan")}, {"text": ""},
        ]:
            with self.subTest(changes=changes):
                events = [EVENTS[0], dict(EVENTS[1], **changes)]
                with patch.dict(sys.modules, {"edge_tts": fake_edge(events)}):
                    with self.assertRaisesRegex(ValueError, "Invalid"):
                        WordsGenerator("Olá").generate_words(self.output)
                self.assertEqual(list(self.output.iterdir()), [])
        with patch.dict(sys.modules, {"edge_tts": fake_edge([EVENTS[0], EVENTS[3], EVENTS[1]])}):
            with self.assertRaisesRegex(ValueError, "Invalid"):
                WordsGenerator("Brasil Olá").generate_words(self.output)

    def test_empty_text_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            WordsGenerator(" \n").generate_words(self.output)
        self.assertFalse(self.output.exists())

    def test_config_and_explicit_voice(self):
        config = Path(self.temporary.name) / "config.json"
        config.write_text(json.dumps({
            "text": "Olá Brasil", "language": "pt-BR", "voice": "pt-BR-AntonioNeural"
        }), encoding="utf-8")
        edge = fake_edge()
        with patch.dict(sys.modules, {"edge_tts": edge}), contextlib.redirect_stdout(io.StringIO()):
            main(["--config", str(config), "--outdir", str(self.output)])
        self.assertEqual(edge.Communicate.call_args.kwargs["voice"], "pt-BR-AntonioNeural")
        self.assertEqual(WordsGenerator("Hello", "en-US").voice, "en-US-AndrewMultilingualNeural")
        self.assertEqual(WordsGenerator("Hello", "en-US", "en-US-AriaNeural").voice, "en-US-AriaNeural")

    def test_template_uses_same_implementation(self):
        from templates.audio.words_generator import WordsGenerator as TemplateGenerator
        self.assertIs(TemplateGenerator, WordsGenerator)

    def test_cli_entry_points(self):
        # A subprocess exercises real argument parsing/imports, with only the network
        # dependency replaced. These bytes are not claimed to be synthesized audio.
        stub = Path(self.temporary.name) / "edge_tts.py"
        stub.write_text(
            "class Communicate:\n"
            "    def __init__(self, *, text, voice, boundary):\n"
            "        assert text == 'Olá Brasil'\n"
            "        assert boundary == 'WordBoundary'\n"
            "    async def stream(self):\n"
            f"        for event in {EVENTS!r}:\n"
            "            yield event\n",
            encoding="utf-8",
        )
        env = dict(os.environ, PYTHONPATH=str(stub.parent))
        for script in ["voice/generate-voices.py", "voice/generate_voices.py", "templates/audio/words_generator.py"]:
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, str(ROOT / script), "-o", str(self.output), "Olá", "Brasil"],
                    cwd=self.temporary.name, env=env, capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads((self.output / "words.json").read_text()), EXPECTED)
        stub.write_text("raise RuntimeError('edge failed')\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ROOT / "voice/generate-voices.py"), "-o", str(self.output), "Olá"],
            cwd=self.temporary.name, env=env, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("edge failed", result.stderr)
        self.assertNotIn("Generated", result.stdout)


if __name__ == "__main__":
    unittest.main()
