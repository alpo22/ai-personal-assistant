"""Text to speech: Kokoro (bm_george) on Apple Silicon, macOS `say` elsewhere.

Kokoro runs locally through onnxruntime, which needs Apple Silicon, macOS 13
or newer and Python 3.10-3.14. setup.sh downloads its model files into models/.
Where Kokoro can't run (an Intel Mac, or the model files are missing), Winston
uses `say` instead.
"""
import collections
import os
import queue
import re
import subprocess
import threading
import time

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


# Loudness of what's playing, so the microphone can tell Winston's echo from
# you interrupting. `say` can't report it, so assume a typical level.
_recent_output = collections.deque()  # (time played, dB)
_saying = False
SAY_LEVEL = -20
LEVEL_WINDOW = 0.4  # seconds: covers the delay between writing audio and hearing it
CHUNK_SECONDS = 0.1  # audio is played in pieces this long, so it can stop quickly


def output_level():
    """The loudest Winston has played in the last moment (dB), or None when silent."""
    if _saying:
        return SAY_LEVEL
    now = time.monotonic()
    while _recent_output and _recent_output[0][0] < now - LEVEL_WINDOW:
        _recent_output.popleft()
    return max((db for _, db in _recent_output), default=None)


def say(text, interrupt=None):
    """Speak text aloud. Returns early if the `interrupt` event is set.

    Returns True if it finished, False if it was interrupted.
    """
    global _saying
    interrupt = interrupt or threading.Event()
    if _kokoro is None:
        process = subprocess.Popen(["say", "-v", FALLBACK_VOICE, text])
        _saying = True
        try:
            while process.poll() is None:
                if interrupt.wait(0.05):
                    process.terminate()
                    process.wait()
                    return False
            return True
        finally:
            _saying = False

    # Generate the next sentence while the current one plays, so the wait
    # before the first word is only as long as the first sentence takes.
    clips = queue.Queue(maxsize=2)

    def generate():
        try:
            for sentence in split_sentences(text):
                if interrupt.is_set():
                    break
                samples, _ = _kokoro.create(sentence, voice=VOICE, speed=SPEED, lang=LANG)
                clips.put(samples)
        except Exception as error:
            print(f"[Voice error: {error}]")
        finally:
            clips.put(None)

    threading.Thread(target=generate, daemon=True).start()
    rate = 24000  # Kokoro's sample rate
    chunk = int(rate * CHUNK_SECONDS)
    pause = np.zeros(int(rate * SENTENCE_PAUSE), dtype=np.float32)
    with sd.OutputStream(samplerate=rate, channels=1, dtype="float32") as stream:
        while (samples := clips.get()) is not None:
            audio = np.concatenate([samples.astype(np.float32), pause])
            for start in range(0, len(audio), chunk):
                if interrupt.is_set():
                    stream.abort()  # stop now, without playing what's buffered
                    # Unblock the generator so it can stop, without waiting for it.
                    threading.Thread(target=lambda: [None for _ in iter(clips.get, None)], daemon=True).start()
                    return False
                piece = audio[start:start + chunk]
                stream.write(piece)
                db = 10 * np.log10(np.mean(np.square(piece)) + 1e-12)
                _recent_output.append((time.monotonic(), db))
    return True
