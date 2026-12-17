"""Text to speech: Kokoro (bm_george) on Apple Silicon, macOS `say` elsewhere.

Kokoro runs locally through onnxruntime, which needs Apple Silicon, macOS 13
or newer and Python 3.10-3.14. setup.sh downloads its model files into models/.
Where Kokoro can't run (an Intel Mac, or the model files are missing), Winston
uses `say` instead.
"""
import os
import queue
import re
import subprocess
import threading

import numpy as np
import sounddevice as sd

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
KOKORO_MODEL = os.path.join(PROJECT_DIR, "models", "kokoro-v1.0.onnx")
KOKORO_VOICES = os.path.join(PROJECT_DIR, "models", "voices-v1.0.bin")
VOICE = "bm_george"  # British male. Others: bm_lewis, bm_daniel, bm_fable
LANG = "en-gb"
SPEED = 1.0          # 0.5 to 2.0
SENTENCE_PAUSE = 0.15  # seconds of silence between sentences
FALLBACK_VOICE = "Daniel"  # macOS voice, used when Kokoro can't run

_kokoro = None


def load():
    """Load Kokoro if it can run here. Returns a description of the voice in use."""
    global _kokoro
    try:
        from kokoro_onnx import Kokoro
    except ImportError:
        return f"macOS {FALLBACK_VOICE} (Kokoro needs Apple Silicon)"
    if not (os.path.exists(KOKORO_MODEL) and os.path.exists(KOKORO_VOICES)):
        return f"macOS {FALLBACK_VOICE} (Kokoro model missing: run ./setup.sh)"
    _kokoro = Kokoro(KOKORO_MODEL, KOKORO_VOICES)
    return f"Kokoro {VOICE}"


def split_sentences(text):
    return [s for s in re.split(r"(?<=[.!?:;])\s+|\n+", text) if s.strip()]


def say(text):
    """Speak text aloud and return when done."""
    if _kokoro is None:
        subprocess.run(["say", "-v", FALLBACK_VOICE, text])
        return

    # Generate the next sentence while the current one plays, so the wait
    # before the first word is only as long as the first sentence takes.
    clips = queue.Queue(maxsize=2)

    def generate():
        try:
            for sentence in split_sentences(text):
                samples, _ = _kokoro.create(sentence, voice=VOICE, speed=SPEED, lang=LANG)
                clips.put(samples)
        except Exception as error:
            print(f"[Voice error: {error}]")
        finally:
            clips.put(None)

    threading.Thread(target=generate, daemon=True).start()
    rate = 24000  # Kokoro's sample rate
    pause = np.zeros(int(rate * SENTENCE_PAUSE), dtype=np.float32)
    with sd.OutputStream(samplerate=rate, channels=1, dtype="float32") as stream:
        while (samples := clips.get()) is not None:
            stream.write(np.concatenate([samples.astype(np.float32), pause]))
