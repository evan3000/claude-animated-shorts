# setup.py
# Install the Python edge-tts narration CLI.

from setuptools import setup, find_packages

setup(
    name="tts_voice_generator",
    version="1.1.0",
    description="PT-BR TTS voice generation for animated shorts",
    packages=find_packages(),
    install_requires=[
        "edge-tts>=7.2.3,<8",  # Supports explicit WordBoundary selection.
    ],
    entry_points={
        "console_scripts": [
            "generate-voices = voice.generate_voices:main",
        ],
    },
)