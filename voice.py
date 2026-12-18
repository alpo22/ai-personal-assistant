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
RATE = 24000         # Kokoro's sample rate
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


def say(text, interrupt=None):
    """Speak text aloud. Stops early if the `interrupt` event is set.

    Returns True if it finished, False if it was interrupted.
    """
    interrupt = interrupt or threading.Event()
    if _kokoro is None:
        process = subprocess.Popen(["say", "-v", FALLBACK_VOICE, text])
        while process.poll() is None:
            if interrupt.wait(0.05):
                process.terminate()
                process.wait()
                return False
        return True

    # Generate the next sentence while the current one plays, so the wait
    # before the first word is only as long as the first sentence takes.
    clips = queue.Queue(maxsize=2)

    def generate():
        try:
            for sentence in split_sentences(text):
                if interrupt.is_set():
                    break
                samples, _ = _kokoro.create(sentence, voice=VOICE, speed=SPEED, lang=LANG)
                clips.put(samples.astype(np.float32))
                clips.put(np.zeros(int(RATE * SENTENCE_PAUSE), dtype=np.float32))
        except Exception as error:
            print(f"[Voice error: {error}]")
        finally:
            clips.put(None)

    threading.Thread(target=generate, daemon=True).start()
    finished = _play(clips, interrupt)
    if not finished:
        # Unblock the generator so it can stop, without waiting for it.
        threading.Thread(target=lambda: [None for _ in iter(clips.get, None)], daemon=True).start()
    return finished


def _play(clips, interrupt):
    """Play the clips until None. Returns False if interrupted.

    The sound card asks for audio when it needs it (a callback), so the
    sound never stutters because Python was busy. If the next sentence isn't
    ready yet, it plays silence until it is.
    """
    current, position, ended = np.zeros(0, dtype=np.float32), 0, False
    done = threading.Event()

    def fill(outdata, frames, time_info, status):
        nonlocal current, position, ended
        if interrupt.is_set():
            raise sd.CallbackAbort
        filled = 0
        while filled < frames and not ended:
            if position >= len(current):
                try:
                    clip = clips.get_nowait()
                except queue.Empty:
                    break  # next sentence still being generated
                if clip is None:
                    ended = True
                    break
                current, position = clip, 0
                continue
            count = min(frames - filled, len(current) - position)
            outdata[filled:filled + count, 0] = current[position:position + count]
            filled += count
            position += count
        outdata[filled:] = 0
        if ended:
            raise sd.CallbackStop  # plays this last block, then finishes

    with sd.OutputStream(samplerate=RATE, channels=1, dtype="float32",
                         callback=fill, finished_callback=done.set):
        while not done.wait(0.05):  # short waits, so CTRL+C still works
            pass
    return not interrupt.is_set()
