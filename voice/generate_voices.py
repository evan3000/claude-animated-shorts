"""Generate narration and word timings from the same edge-tts stream.

No estimated timings or offline fallback: dependency and synthesis errors propagate.
"""

import argparse
import asyncio
import json
import math
import sys
import tempfile
from pathlib import Path


class WordsGenerator:
    def __init__(self, text, language="pt-BR", voice=None):
        self.text = text
        self.language = language
        if voice is None:
            voice = {
                "pt-BR": "pt-BR-FranciscaNeural",
                "en-US": "en-US-AndrewMultilingualNeural",
            }[language]
        self.voice = voice
        self.words_data = []

    def generate_words(self, output_dir="./voice"):
        """Save voice.mp3 and words.json, with times in seconds."""
        return asyncio.run(self.generate_words_async(output_dir))

    async def generate_words_async(self, output_dir="./voice"):
        self.words_data = []
        if not self.text.strip():
            raise ValueError("Narration text must not be empty")

        # Import here so --help works even before installing dependencies.
        import edge_tts

        communicator = edge_tts.Communicate(
            text=self.text, voice=self.voice, boundary="WordBoundary"
        )
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        # Publish only after a complete stream. Failures leave existing output intact.
        with tempfile.TemporaryDirectory(dir=output_dir) as temporary:
            audio_file = Path(temporary) / "voice.mp3"
            with audio_file.open("wb") as output:
                words = await self.process_tts_stream(communicator, output)
            if audio_file.stat().st_size == 0:
                raise ValueError("edge-tts returned no audio")
            if not words:
                raise ValueError("edge-tts returned no WordBoundary events")
            words_file = Path(temporary) / "words.json"
            words_file.write_text(
                json.dumps(words, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            audio_file.replace(output_dir / "voice.mp3")
            words_file.replace(output_dir / "words.json")
        self.words_data = words
        return str(output_dir / "voice.mp3")

    async def process_tts_stream(self, communicator, output):
        """Write MP3 chunks and preserve the service's word order and timing."""
        words = []
        async for chunk in communicator.stream():
            if chunk["type"] == "audio":
                output.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                # edge-tts offsets/durations are in 100-nanosecond ticks.
                start = chunk["offset"] / 10_000_000
                end = (chunk["offset"] + chunk["duration"]) / 10_000_000
                word = chunk["text"]
                if (
                    not isinstance(word, str) or not word.strip()
                    or not math.isfinite(start) or not math.isfinite(end)
                    or start < 0 or end <= start
                    or (words and start < words[-1]["s"])
                ):
                    raise ValueError("Invalid edge-tts WordBoundary event")
                words.append({"word": word, "s": start, "e": end})
        return words


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate edge-tts narration and WordBoundary words.json."
    )
    parser.add_argument("-c", "--config", help="JSON with text, language and voice")
    parser.add_argument("-o", "--outdir", default="./voice")
    parser.add_argument("--language", help="Default: pt-BR")
    parser.add_argument("--voice", help="For example: pt-BR-AntonioNeural")
    parser.add_argument("text", nargs="*", help="Narration (otherwise config or stdin)")
    args = parser.parse_args(argv)
    config = {}
    if args.config:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    text = " ".join(args.text) or config.get("text") or sys.stdin.read()
    generator = WordsGenerator(
        text,
        language=args.language or config.get("language", "pt-BR"),
        voice=args.voice or config.get("voice"),
    )
    audio = generator.generate_words(args.outdir)
    print(f"Generated {audio} and {Path(args.outdir) / 'words.json'}")


if __name__ == "__main__":
    main()
