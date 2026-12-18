"""Listening: records from the microphone with sounddevice.

The microphone stays open the whole session, so recording starts instantly.
Audio arrives in small blocks, and each block's loudness decides when you
start and stop talking:

- Before you speak, it learns how loud the room is (the noise floor).
- You've started when the sound stays well above that floor.
- You've finished after about a second of near-silence.

While Winston is speaking, it also listens for you to interrupt. The
microphone hears Winston's own voice through the speakers (the echo), so it
learns how loud that echo is and only counts sound clearly louder than it.
Headphones make interruptions most reliable.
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

# Interrupting Winston.
ECHO_MARGIN = 10       # dB louder than the expected echo that counts as you talking
INTERRUPT_SECONDS = 0.3  # how long you must talk over Winston to stop him
NO_OUTPUT = -50        # output quieter than this makes no echo worth counting
# How much louder the mic is than the output (dB). Starts high, so nothing
# counts as an interruption until the first reply has taught it the real value.
DEFAULT_ECHO_GAIN = 20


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
        self.rate = int(sd.query_devices(kind="input")["default_samplerate"])
        self.blocks = queue.Queue()
        self.stream = sd.InputStream(
            samplerate=self.rate, channels=1, dtype="float32",
            blocksize=int(self.rate * BLOCK_SECONDS), callback=self._receive,
        )
        self.floor = None             # the room's noise level, learned as it goes
        self.echo_gain = DEFAULT_ECHO_GAIN
        self.interrupted_with = []    # what you said while interrupting: the start of the next recording

    def _receive(self, indata, frames, time_info, status):
        self.blocks.put(indata[:, 0].copy())

    def start(self):
        self.stream.start()

    def _blocks_for(self, seconds):
        return max(1, round(seconds / BLOCK_SECONDS))

    def _next_block(self):
        """The next block, waiting in short steps so CTRL+C still works."""
        while True:
            try:
                return self.blocks.get(timeout=0.5)
            except queue.Empty:
                continue

    def _discard_old(self):
        """Drop audio heard while Winston was thinking or speaking."""
        while not self.blocks.empty():
            self.blocks.get_nowait()

    def _learn_floor(self, level):
        # Drop straight to quieter levels; rise slowly (about 1 dB a second),
        # so the floor follows a fan turning on but not someone talking.
        if self.floor is None or level < self.floor:
            self.floor = level
        else:
            self.floor += BLOCK_SECONDS

    def record(self):
        """Wait for speech and return it as 16 kHz mono once you stop talking."""
        if self.interrupted_with:
            speech, self.interrupted_with = self.interrupted_with, []
            loud = len(speech)  # already known to be speech
        else:
            self._discard_old()
            speech, loud = [], 0
        before = collections.deque(maxlen=self._blocks_for(PRE_ROLL_SECONDS))
        run = quiet = 0

        while True:
            block = self._next_block()
            level = level_db(block)
            if not speech:
                before.append(block)
                is_speech = level > max(self.floor + START_MARGIN if self.floor is not None else MIN_LEVEL, MIN_LEVEL)
                self._learn_floor(level)
                run = run + 1 if is_speech else 0
                if run >= self._blocks_for(START_SECONDS):
                    speech, loud, quiet = list(before), run, 0
                continue

            speech.append(block)
            if level > max(self.floor + END_MARGIN, MIN_LEVEL):
                loud += 1
                quiet = 0
            else:
                quiet += 1
            if quiet >= self._blocks_for(END_SILENCE) or len(speech) >= self._blocks_for(MAX_SECONDS):
                if loud >= self._blocks_for(MIN_SPEECH_SECONDS):
                    return resample(np.concatenate(speech), self.rate)
                speech, run = [], 0  # just a noise: keep waiting

    def watch_for_interruption(self, finished, interrupt, output_level):
        """Set `interrupt` if you talk over Winston, until `finished` is set.

        output_level() gives the loudness Winston is playing right now. The
        echo the microphone hears is about that plus echo_gain dB, which
        each uninterrupted reply measures again.
        """
        self._discard_old()
        before = collections.deque(maxlen=self._blocks_for(INTERRUPT_SECONDS + 0.1))
        gains = []
        run = 0
        while not finished.is_set():
            try:
                block = self.blocks.get(timeout=0.1)
            except queue.Empty:
                continue
            level = level_db(block)
            before.append(block)
            output = output_level()
            needed = max((self.floor if self.floor is not None else MIN_LEVEL) + START_MARGIN, MIN_LEVEL)
            if output is not None and output > NO_OUTPUT:
                gains.append(level - output)
                needed = max(needed, output + self.echo_gain + ECHO_MARGIN)
            run = run + 1 if level > needed else 0
            if run >= self._blocks_for(INTERRUPT_SECONDS):
                self.interrupted_with = list(before)
                interrupt.set()
                return
        if len(gains) >= self._blocks_for(1.0):  # enough of a reply to measure the echo
            self.echo_gain = float(np.percentile(gains, 90))
