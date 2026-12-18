
import subprocess
import os
import ollama
import json
import re
import platform
import queue
import shutil
import sys
import threading
from datetime import datetime

import voice
from microphone import Microphone, save_wav
from memory import Memory, DB_PATH

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

# Configuration
# The model to use. setup.sh pulls whatever is set here. Apple Silicon Macs run
# it on the GPU, so they get a bigger model. On 16 GB, about 12B is the ceiling.
# Other models to try: "gemma3:12b", "llama3.1:8b". Older options: "qwen2.5:3b",
# "gemma3:4b" (needs a newer Ollama than 0.12.3).
if platform.machine() == "arm64":
    MODEL = "qwen3.5:9b"
    # Let the model reason before answering: slower, but far more sensible
    # advice. Thinking tokens count toward MAX_TOKENS, so leave plenty of room.
    THINK = True
    MAX_TOKENS = 2048
else:
    MODEL = "qwen3:4b-instruct"  # Intel Macs run on the CPU, so keep it small
    THINK = None  # this model can't think (and thinking on the CPU would be far too slow)
    MAX_TOKENS = 200

# Speech recognition. setup.sh installs whisper-cli with Homebrew and downloads
# the model into models/. Falls back to a whisper.cpp built in ~/whisper.cpp.
WHISPER_MODEL_NAME = "ggml-base.en.bin"


def find_whisper():
    """Return (whisper-cli path, model path), preferring the setup.sh install."""
    legacy = os.path.expanduser("~/whisper.cpp")
    cli = shutil.which("whisper-cli") or os.path.join(legacy, "build/bin/whisper-cli")
    model = os.path.join(PROJECT_DIR, "models", WHISPER_MODEL_NAME)
    if not os.path.exists(model):
        model = os.path.join(legacy, "models", WHISPER_MODEL_NAME)
    return cli, model


WHISPER, WHISPER_MODEL = find_whisper()
# Give up on speech recognition after this many seconds. Normally it takes
# 3-5 seconds, but when the Mac is busy even clear speech can take 15+.
WHISPER_TIMEOUT = 30

# The model sometimes adds emoji despite the prompt, and the voice reads them
# aloud by name ("crescent moon"). Covers pictographs, symbols, dingbats, flags,
# skin tones, and the joiners and variation selectors that combine them.
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
    "\U0001F1E6-\U0001F1FF\U0000FE00-\U0000FE0F\U0000200D\U000020E3]+"
)

def strip_emoji(text):
    return re.sub(r" {2,}", " ", EMOJI.sub("", text)).strip()

# Seconds to wait for you to start talking after you press ENTER, and after
# Winston replies (so you can follow up without pressing ENTER).
WAIT_AFTER_ENTER = 8
WAIT_FOR_FOLLOW_UP = 5


class EnterKey:
    """Notices ENTER presses in the background, so ENTER can also interrupt Winston."""

    def __init__(self):
        self.presses = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while sys.stdin.readline():  # "" means the terminal closed
            self.presses.put(True)

    def clear(self):
        """Forget presses made while Winston was busy."""
        while not self.presses.empty():
            self.presses.get_nowait()

    def pressed(self, timeout):
        try:
            return self.presses.get(timeout=timeout)
        except queue.Empty:
            return False

    def wait(self):
        while not self.pressed(0.5):  # short waits, so CTRL+C still works
            pass


# Set up in main(), so importing this file (setup.sh does) doesn't read the keyboard.
enter = None
mic = Microphone()


def speak(text):
    """Say text aloud. Pressing ENTER stops it. Returns False if interrupted."""
    text = re.sub(r"[*_#`]", "", text)  # markdown symbols the voice would read aloud
    text = strip_emoji(text)
    print(f"\nAssistant: {text}\n")

    enter.clear()
    finished, interrupt = threading.Event(), threading.Event()

    def watch():
        while not finished.is_set():
            if enter.pressed(0.1):
                interrupt.set()
                return

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        completed = voice.say(text, interrupt)
    finally:
        finished.set()
        watcher.join()
    if not completed:
        print("[Interrupted]")
    return completed


# Below this average word confidence (0 to 1), Winston asks you to repeat.
# Clear speech scores about 0.85-0.95; gibberish and mishearing about 0.6 or lower.
MIN_CONFIDENCE = 0.65


def transcribe(audio_file):
    """Turn a recording into text. Returns (text, confidence from 0 to 1)."""
    output = audio_file.rsplit(".", 1)[0]
    if os.path.exists(output + ".json"):
        os.remove(output + ".json")  # never read the previous result
    try:
        subprocess.run(
            # -nf: don't retry unclear audio over and over (that took 20+ seconds and
            # rarely helped); the confidence check asks you to repeat instead.
            [WHISPER, "-m", WHISPER_MODEL, "-f", audio_file, "-np", "-nf", "-ojf", "-of", output],
            capture_output=True,
            timeout=WHISPER_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        print(f"[Speech recognition took over {WHISPER_TIMEOUT} seconds, gave up]")
        return "", 0.0
    try:
        with open(output + ".json") as f:
            segments = json.load(f)["transcription"]
    except (OSError, ValueError, KeyError):
        return "", 0.0

    # Drop non-speech markers such as [BLANK_AUDIO], (music) or *coughs*.
    text = " ".join(segment["text"].strip() for segment in segments)
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*", "", text).strip()

    # Score whole words, not Whisper's word pieces: a made-up word like
    # "Braggans" (Br 65%, agg 100%, ans 64%) scores 65% x 100% x 64% = 42%.
    # Punctuation and Whisper's internal markers like [_BEG_] are skipped.
    words = []
    for segment in segments:
        for token in segment["tokens"]:
            piece = token["text"]
            if piece.startswith("[_") or not re.search(r"[A-Za-z0-9]", piece):
                continue
            if piece.startswith(" ") or not words:
                words.append(token["p"])  # start of a new word
            else:
                words[-1] *= token["p"]   # another piece of the same word
    confidence = sum(words) / len(words) if words else 0.0
    return text, confidence


def repeats_itself(text):
    """Whisper sometimes invents text from noise, often the same sentence twice."""
    sentences = [s.strip().lower() for s in re.split(r"[.!?]+", text) if len(s.strip()) > 3]
    return len(sentences) > 1 and len(set(sentences)) < len(sentences)


def listen(wait, prompt):
    """Record until you finish speaking. Returns (text, clear), where clear is
    False if it was probably misheard, or (None, False) if you didn't start
    talking within `wait` seconds."""
    audio = mic.record(wait, prompt)
    if audio is None:
        return None, False

    audio_file = "/tmp/assistant_recording.wav"
    save_wav(audio_file, audio)

    print("Processing your speech...")
    text, confidence = transcribe(audio_file)
    print(f"[Heard with {confidence:.0%} confidence]")
    return text, confidence >= MIN_CONFIDENCE and not repeats_itself(text)


# ---------------------------------------------------------------------------
# Thinking: one model call per turn. Winston replies and appends command
# lines (PROJECT/REMEMBER/FORGET/ADD/DONE) that update memory. They are
# stripped before speaking.
#
# This Mac runs the model on CPU and reads prompts at ~10 tokens/second, so
# the system prompt never changes (Ollama reuses its cached work) and anything
# that changes goes at the end of the last message.
# ---------------------------------------------------------------------------

HISTORY_LIMIT = 6  # earlier messages per project sent to the model

SYSTEM_PROMPT = """You are a personal voice assistant running locally on the user's Mac.

How to answer:
Think about what the user actually wants and what a knowledgeable, practical friend would say.
Use common sense and real-world knowledge: consider the costs, steps, trade-offs and pitfalls that
actually matter for this situation, and skip generic advice that doesn't fit it. For example, someone
buying a sailboat needs to think about mooring or marina fees, insurance, sailing lessons and maintenance,
not about room in their house. If a request is ambiguous in a way that changes the answer, ask one short
question instead of guessing. If you don't know something, or it needs live data you don't have
(prices, weather, news), say so plainly rather than making it up.

How to speak:
Your replies are spoken aloud: plain conversational sentences, no markdown, lists or emoji.
Be warm and to the point. Give the most useful points first and keep it short enough to listen to,
unless the user asks for more detail. Always follow the user's stated preferences, such as brevity or sarcasm.
Answer, then stop. Never end with an offer or invitation such as "Let me know if you need anything",
"Anything else?" or "How can I help?".

Speech recognition:
The user's messages come from speech recognition, which sometimes mishears words.
If a message makes no sense, do not guess what it means: briefly ask the user to repeat it,
and add the command line UNCLEAR.

Memory and projects:
Conversations are sorted into projects (ongoing topics such as a shopping list, the user's diet or health).
Each user message ends with a CONTEXT block containing your name, facts about the user, the projects and
the current project's list. Trust the CONTEXT block over anything said earlier. The current project is
only background: if the user's message is about something else, answer that and ignore the project.

After your reply, add command lines when, and only when, they are needed. One per line:
PROJECT: name       the user starts a new ongoing topic that fits no existing project (name: 1-3 words)
REMEMBER: key = value   a lasting fact the user told you about themselves or how to behave
FORGET: key         the user asked you to forget a fact
ADD: item           the user explicitly asked to add something to the current project's list
                    (wanting, planning or thinking about buying something is not a request to add it)
DONE: item          the user bought, finished or wants to remove an item already on the list

Format example (placeholders, not real data):
<your spoken reply>
ADD: <item>
REMEMBER: <key> = <value>

Never write commands for things the user did not say."""


UNCLEAR = re.compile(r"\bUNCLEAR\b[.:!,]?\s*")
COMMAND = re.compile(r"^\W*(PROJECT|REMEMBER|FORGET|ADD|DONE)\s*:\s*(.+?)[\s.,;:!?]*$", re.IGNORECASE)


# Common requests handled by plain rules: instant and reliable, unlike a 3B model.
FACT_RULES = [
    (r"\bi live in ([a-z][a-z .'-]*)", "home_location", None),
    (r"\b(?:my name is|call me)\s+(?!not\b)([a-z][a-z'-]*)", "user_name", None),
    (r"\byour name is\s+([a-z][a-z'-]*)", "assistant_name", None),
    (r"\bbe (?:a bit |more |very |really )?(?:brief|concise|short)", "preferred_response_length", "brief"),
    (r"\b(?:don'?t|do not|stop|never) be (?:so )?sarcastic|\bno (?:more )?sarcasm", "preferred_tone", "not sarcastic"),
    (r"^(?!.*\b(?:don'?t|do not|stop|never|no)\b).*\bsarcas(?:tic|m)\b", "preferred_tone", "sarcastic"),
]
NEW_PROJECT_RULE = (
    r"\b(?:start(?:ing)? (?:a )?(?:new )?project (?:about|for|on|called)|start(?:ing)? tracking"
    r"|keep(?:ing)? track of|let'?s talk about) (?:my |the |a )?([a-z]+)"
)
NOT_MY_NAME_RULE = r"\bmy name (?:is not|isn'?t)\b|\bdon'?t call me\b"
REMINDER_RULE = (
    r"\b(?:(?:add|set|create|make) (?:a |another |me a )?reminder|remind me)"
    r"(?: (?:for|on|to|that|about))? (.+)$"
)
ADD_RULE = r"\badd (.+?) to (?:my |the )?[a-z -]+ list\b"
ADD_INTENT = r"\b(?:add|put|list|need|out of)\b"  # the model's ADD only counts if the user said one of these
MORE_RULE = r"^(?:and|also|plus|oh and)\s+(.+)$"  # "and bread", right after adding to a list
DONE_RULE = (
    r"\b(?:i(?: have|'ve)? (?:bought|got|picked up|finished|done|did|completed)"
    r"|(?:remove|delete|cross off|take off|tick off)) (?:the |some |my )?(.+?)(?: (?:from|off) (?:my |the )?[a-z -]+ list)?$"
)


def split_items(text):
    parts = re.split(r",\s*|\s+and\s+", text)
    return [re.sub(r"^(?:some|a|an|the)\s+", "", p.strip()) for p in parts if p.strip()]


def mentioned(phrase, text, every=False):
    """True if a meaningful word (or, with every=True, each one) of `phrase` appears in `text`."""
    words = [w for w in re.findall(r"[a-z]+", phrase.lower()) if len(w) >= 3]
    said = normalize(text)
    found = [w in said for w in words]
    return bool(found) and (all(found) if every else any(found))


# Conversation-extending filler the small model tends to add at the end anyway.
FILLER = re.compile(
    r"^(?:just |so |and |but )?(?:let me know|feel free|anything else|is there anything|"
    r"what else|how (?:else )?can i (?:help|assist)|need anything|if you need|"
    r"just (?:say|ask)|happy to help|hope (?:this|that) helps|i'?m here (?:if|whenever|to help))",
    re.IGNORECASE,
)


def drop_trailing_filler(reply):
    """Remove closing offers like "Let me know if you'd like to add anything!" from the end."""
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    while len(sentences) > 1 and FILLER.match(sentences[-1].strip(" -—")):
        sentences.pop()
    return " ".join(sentences)


def normalize(text):
    text = text.lower()
    return re.sub(r"\bto[\s-]do\b", "todo", text)


class Assistant:
    def __init__(self):
        self.memory = Memory()
        # Pick up where we left off: the most recently used project.
        self.project = self.memory.list_projects()[0]
        self.last_turn_added = False

    @property
    def name(self):
        return self.memory.get_facts().get("assistant_name", "Winston")

    def switch_to(self, project):
        if project["id"] != self.project["id"]:
            print(f"[Project: {project['name']}]")
            self.project = project

    @staticmethod
    def project_keys(name):
        """Significant words of a project name, shortened: "Shopping list" -> ["shoppi"]."""
        return [w[:6] for w in re.findall(r"[a-z]+", normalize(name)) if len(w) >= 4 and w != "list"]

    def find_or_create_project(self, name, description=""):
        project = self.memory.get_project(name)
        if project is None:
            keys = set(self.project_keys(name))
            project = next((p for p in self.memory.list_projects()
                            if keys and keys & set(self.project_keys(p["name"]))), None)
        if project is None:
            project = self.memory.create_project(name, description)
            print(f"[New project: {project['name']}]")
        return project

    def route_by_keyword(self, text):
        """Switch project instantly if the user names an existing one ("my diet", "shopping list")."""
        words = re.findall(r"[a-z]+", normalize(text))
        for project in self.memory.list_projects():
            if project["name"] == "General":
                continue
            keys = self.project_keys(project["name"])
            if any(word.startswith(key) for key in keys for word in words):
                self.switch_to(project)
                return

    def apply_rules(self, text):
        """Handle common requests without the model. Returns items added, so the model can't undo them."""
        lowered = normalize(text).strip(" .!?")
        for pattern, key, fixed in FACT_RULES:
            match = re.search(pattern, lowered)
            if match:
                value = fixed or match.group(1).strip(" .").title()
                self.memory.set_fact(key, value)
                print(f"[Remembered {key}: {value}]")
        if re.search(NOT_MY_NAME_RULE, lowered):
            self.memory.forget_fact("user_name")
            print("[Forgot user_name]")

        match = re.search(NEW_PROJECT_RULE, lowered)
        if match and match.group(1) not in ("it", "this", "that", "something"):
            name = match.group(1).capitalize()
            self.switch_to(self.find_or_create_project(name, f"The user's {match.group(1)}."))

        added = []
        match = re.search(REMINDER_RULE, text.strip(" .!?"), re.IGNORECASE)  # keeps "Friday" capitalised
        if match:
            self.switch_to(self.find_or_create_project("Reminders"))
            reminder = match.group(1).strip()
            reminder = reminder[0].upper() + reminder[1:]
            self.memory.add_item(self.project["id"], reminder)
            print(f"[Added to Reminders: {reminder}]")
            return [reminder]

        match = re.search(ADD_RULE, lowered)
        if not match and self.last_turn_added:
            match = re.search(MORE_RULE, lowered)
        if match:
            for item in split_items(match.group(1)):
                self.memory.add_item(self.project["id"], item)
                print(f"[Added to {self.project['name']}: {item}]")
                added.append(item)

        match = re.search(DONE_RULE, lowered)
        if match:
            for item in split_items(match.group(1)):
                if self.memory.complete_item(self.project["id"], item):
                    print(f"[Removed from {self.project['name']}: {item}]")
        return added

    def context(self):
        facts = self.memory.get_facts()
        about_user = "; ".join(f"{k} = {v}" for k, v in facts.items()
                               if k not in ("assistant_name", "user_name"))
        style = ", ".join(v for k, v in facts.items() if k.startswith("preferred_")) or "friendly, concise"
        projects = ", ".join(p["name"] for p in self.memory.list_projects())
        items = ", ".join(row["text"] for row in self.memory.open_items(self.project["id"]))
        return (
            "\n\nCONTEXT\n"
            f"Your name: {self.name}\n"
            f"The user's name: {facts.get('user_name', 'unknown (do not call them ' + self.name + ')')}\n"
            f"Now: {datetime.now().strftime('%A %d %B %Y, %H:%M')}\n"
            f"About the user: {about_user or 'nothing yet'}\n"
            f"Projects: {projects}\n"
            f"Current project: {self.project['name']}\n"
            f"Current project's list: {items or 'empty'}\n"
            f"Reply style: {style}. Short enough to listen to: usually two to four spoken sentences, "
            "more only if asked. Answer, then stop: no offers or follow-up questions."
        )

    def apply_commands(self, reply, text, added):
        """Run the command lines in the reply and return the text to speak.

        Each command must refer to something the user actually said; small
        models otherwise invent facts and tick off items at random.
        """
        rule_added = bool(added)
        added = [a.lower() for a in added]
        spoken = []
        for line in reply.splitlines():
            match = COMMAND.match(line.strip())
            if not match:
                spoken.append(line)
                continue
            command, arg = match.group(1).upper(), match.group(2).strip()
            if command != "FORGET" and not mentioned(arg.split("=")[-1], text, every=command == "ADD"):
                continue
            if command == "PROJECT":
                self.switch_to(self.find_or_create_project(arg))
            elif command == "REMEMBER" and "=" in arg and not rule_added:
                key, value = (part.strip() for part in arg.split("=", 1))
                if key.lower() == "user_name" and value.lower() == self.name.lower():
                    continue  # small models confuse the user's name with their own
                self.memory.set_fact(key, value)
                print(f"[Remembered {key}: {value}]")
            elif command == "FORGET":
                self.memory.forget_fact(arg)
                print(f"[Forgot {arg}]")
            elif command == "ADD":
                if not re.search(ADD_INTENT, normalize(text)):
                    continue  # "I want a sailboat" is not "add a sailboat to my list"
                if arg.lower() not in added:
                    self.memory.add_item(self.project["id"], arg)
                    print(f"[Added to {self.project['name']}: {arg}]")
                    added.append(arg.lower())
            elif command == "DONE" and not any(mentioned(arg, a) for a in added):
                if self.memory.complete_item(self.project["id"], arg):
                    print(f"[Removed from {self.project['name']}: {arg}]")
        return drop_trailing_filler("\n".join(spoken)) or "Done."

    def think(self, text):
        project_before = self.project
        self.route_by_keyword(text)
        items_before = len(self.memory.open_items(self.project["id"]))
        added = self.apply_rules(text)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages += self.memory.recent_messages(self.project["id"], HISTORY_LIMIT)
        messages.append({"role": "user", "content": text + self.context()})

        response = ollama.chat(model=MODEL, messages=messages, keep_alive="30m",
                               think=THINK, options={"num_predict": MAX_TOKENS})
        reply = strip_emoji(response["message"]["content"])  # kept out of history too
        if UNCLEAR.search(reply):
            # Misheard: don't act on it or keep it, so it can't pollute memory.
            print("[Model: message unclear]")
            self.switch_to(project_before)
            return UNCLEAR.sub("", reply).strip() or "Sorry, could you say that again?"

        answer = self.apply_commands(reply, text, added)
        self.last_turn_added = len(self.memory.open_items(self.project["id"])) > items_before

        # Saved after commands run, so a new topic's first message lands in its new project.
        self.memory.add_message(self.project["id"], "user", text)
        self.memory.add_message(self.project["id"], "assistant", answer)
        return answer


def model_loaded():
    try:
        return any(m.model == MODEL for m in ollama.ps().models)
    except Exception:
        return False


def warm_up():
    """Load the model into memory, so the first question doesn't wait for it.

    Only loads: asking the model to generate here corrupts the next reply
    (seen with Ollama 0.12.3 and Qwen 3).
    """
    ollama.chat(model=MODEL, messages=[], keep_alive="30m")


def main():
    print("\n================================")
    print("  PERSONAL AI ASSISTANT")
    print("================================")
    print(f"AI: {MODEL}")
    print(f"Speech: Whisper {os.path.basename(WHISPER_MODEL)}")
    print(f"Voice: {voice.load()}")
    print("\nEverything runs locally.")
    print("Press ENTER to talk; Winston stops listening when you finish.")
    print("Press ENTER while he's talking to interrupt him.")
    print("Press CTRL+C to exit.")

    global enter
    enter = EnterKey()

    assistant = Assistant()
    print(f"[Memory: {DB_PATH}]")
    print(f"[Project: {assistant.project['name']}]")

    if model_loaded():
        warm_up()
        speak(f"Hello! {assistant.name} here, ready when you are.")
    else:
        message = "Give me a moment, I'm warming up. I'll tell you when I'm ready."
        greeting = threading.Thread(target=speak, args=(message,))  # talk while loading
        greeting.start()
        warm_up()
        greeting.join()
        speak(f"{assistant.name} here, ready when you are. My first answer takes about a minute.")

    follow_up = False  # True right after Winston speaks: listen without ENTER
    while True:
        try:
            if follow_up:
                text, clear = listen(WAIT_FOR_FOLLOW_UP, "\nListening for a follow-up...")
            else:
                print("\nPress ENTER to talk.")
                enter.clear()
                enter.wait()
                text, clear = listen(WAIT_AFTER_ENTER, "Listening...")

            if text is None or (not text and follow_up):
                if follow_up:
                    print("[Stopped listening]")
                follow_up = False
                continue

            follow_up = True  # whatever Winston says next, you can answer straight away
            if not text:
                speak("Sorry, I didn't catch that. Could you say it again?")
                continue

            print(f"\nYou: {text}")

            if not clear:
                speak("Sorry, I didn't catch that clearly. Could you say it again?")
                continue

            if text.lower().strip(" .!?") in ["exit", "quit", "goodbye"]:
                speak("Goodbye!")
                break

            answer = assistant.think(text)
            speak(answer)

        except KeyboardInterrupt:
            print("\nShutting down.")
            break

        except Exception as error:
            print(f"Error: {error}")



if __name__ == "__main__":
    main()
