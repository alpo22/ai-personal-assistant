"""Listening: records from the microphone with sounddevice.

The microphone is only open while Winston is listening. Audio arrives in
small blocks, and each block's loudness decides when you start and stop
talking:

- Before you speak, it learns how loud the room is (the noise floor).
- You've started when the sound stays well above that floor.
- You've finished after about a second of near-silence.
"""
import collections
import queue
import wave

import numpy as np
import sounddevice as sd

RATE = 16000           # what Whisper needs
BLOCK_SECONDS = 0.03   # loudness is judged per block of this length

# When you've started talking. Levels are in dB below full scale (0 = loudest).
START_MARGIN = 12      # dB above the noise floor that counts as speech
MIN_LEVEL = -55        # quieter than this is never speech, however quiet the room
START_SECONDS = 0.1    # speech must last this long to count, so clicks don't
MIN_SPEECH_SECONDS = 0.3  # less speech than this in total is a cough or a bump: ignored
PRE_ROLL_SECONDS = 0.4    # kept from before the start, so the first word isn't clipped

# When you've finished.
END_MARGIN = 6         # dB above the noise floor that still counts as speech
END_SILENCE = 1.0      # seconds of near-silence that end the recording
MAX_SECONDS = 30       # longest recording


def level_db(block):
    """Loudness of a block of samples, in dB below full scale."""
    return 10 * np.log10(np.mean(np.square(block)) + 1e-12)


def resample(audio, rate):
    """Convert to RATE, which Whisper needs. Microphones record at 44.1 or 48 kHz."""
    if rate == RATE:
        return audio
    width = int(rate // RATE)
    if width > 1:  # rough low-pass, so sounds too high for 16 kHz don't fold down into speech
        audio = np.convolve(audio, np.ones(width) / width, mode="same")
    count = int(len(audio) * RATE / rate)
    return np.interp(np.arange(count) * rate / RATE, np.arange(len(audio)), audio).astype(np.float32)


def save_wav(path, audio):
    """Write 16 kHz mono 16-bit audio, the format whisper-cli reads."""
    samples = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(samples.tobytes())


class Microphone:
    def __init__(self):
        self.floor = None  # the room's noise level, learned as it goes

    def _learn_floor(self, level):
        # Drop straight to quieter levels; rise slowly (about 1 dB a second),
        # so the floor follows a fan turning on but not someone talking.
        if self.floor is None or level < self.floor:
            self.floor = level
        else:
            self.floor += BLOCK_SECONDS

    def record(self, wait, prompt):
        """Record what you say, at 16 kHz mono, stopping when you finish.

        Prints `prompt` once the microphone is on. Returns None if you don't
        start talking within `wait` seconds.
        """
        rate = int(sd.query_devices(kind="input")["default_samplerate"])
        blocks = queue.Queue()
        stream = sd.InputStream(
            samplerate=rate, channels=1, dtype="float32", blocksize=int(rate * BLOCK_SECONDS),
            callback=lambda indata, frames, time_info, status: blocks.put(indata[:, 0].copy()),
        )
        with stream:
            print(prompt)
            audio = self._listen(blocks, wait)
        return None if audio is None else resample(audio, rate)

    def _listen(self, blocks, wait):
        count = lambda seconds: max(1, round(seconds / BLOCK_SECONDS))
        before = collections.deque(maxlen=count(PRE_ROLL_SECONDS))
        speech, waited, run, loud, quiet = [], 0, 0, 0, 0

        while True:
            block = blocks.get(timeout=2)  # raises queue.Empty if the microphone stops
            level = level_db(block)
            if not speech:
                waited += 1
                if waited > count(wait):
                    return None
                before.append(block)
                threshold = MIN_LEVEL if self.floor is None else max(self.floor + START_MARGIN, MIN_LEVEL)
                self._learn_floor(level)
                run = run + 1 if level > threshold else 0
                if run >= count(START_SECONDS):
                    speech, loud, quiet = list(before), run, 0
                continue

            speech.append(block)
            if level > max(self.floor + END_MARGIN, MIN_LEVEL):
                loud += 1
                quiet = 0
            else:
                quiet += 1
            if quiet >= count(END_SILENCE) or len(speech) >= count(MAX_SECONDS):
                if loud >= count(MIN_SPEECH_SECONDS):
                    return np.concatenate(speech)
                speech, run = [], 0  # just a noise: keep waiting
