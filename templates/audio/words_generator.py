#!/usr/bin/env python3
"""Compatibility entry point for the shared edge-tts word generator."""

if __package__ in (None, ""):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from voice.generate_voices import WordsGenerator, main


if __name__ == "__main__":
    main()
