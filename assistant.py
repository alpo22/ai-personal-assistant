
import subprocess
import os
import ollama
import re
from datetime import datetime

from memory import Memory, DB_PATH

# Configuration
# MODEL = "qwen2.5:3b"
# MODEL = "gemma3:4b"  needs newer ollama
MODEL = "qwen3:4b-instruct"
THINK = False if MODEL.startswith("qwen3") else None
WHISPER = os.path.expanduser("~/whisper.cpp/build/bin/whisper-cli")
WHISPER_MODEL = os.path.expanduser("~/whisper.cpp/models/ggml-tiny.en.bin")

def speak(text):
    text = re.sub(r"[*_#`]", "", text)  # markdown symbols the voice would read aloud
    print(f"\nAssistant: {text}\n")
    subprocess.run(["say", "-v", "Daniel", text])

def listen():
    input("\nPress ENTER when you're ready to speak...")

    audio_file = "/tmp/assistant_recording.wav"

    print("Listening... Speak now. Press CTRL+C to stop recording.")

    try:
        subprocess.run([
            "rec",
            "-q",
            "-r", "16000",
            "-c", "1",
            "-b", "16",
            audio_file
        ])
    except KeyboardInterrupt:
        pass

    if not os.path.exists(audio_file):
        return ""

    print("Processing your speech...")

    result = subprocess.run([
        WHISPER,
        "-m", WHISPER_MODEL,
        "-f", audio_file,
        "--no-timestamps",
        "-nt"
    ], capture_output=True, text=True)

    # Whisper writes transcription to stderr in some versions.
    transcription = result.stdout.strip() or result.stderr.strip()

    # Remove diagnostic output if present.
    lines = [
        line.strip()
        for line in transcription.splitlines()
        if line.strip() and not line.startswith("[")
    ]

    return " ".join(lines)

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
Your replies are spoken aloud: use plain conversational sentences, no markdown, lists or emoji.
Be friendly and concise. Always follow the user's stated preferences, such as brevity or sarcasm.

Conversations are sorted into projects (ongoing topics such as a shopping list, the user's diet or health).
Each user message ends with a CONTEXT block containing your name, facts about the user, the projects and
the current project's list. Trust the CONTEXT block over anything said earlier.

After your reply, add command lines when, and only when, they are needed. One per line:
PROJECT: name       the user starts a new ongoing topic that fits no existing project (name: 1-3 words)
REMEMBER: key = value   a lasting fact the user told you about themselves or how to behave
FORGET: key         the user asked you to forget a fact
ADD: item           the user asked to add something to the current project's list
DONE: item          the user bought, finished or wants to remove an item already on the list

Format example (placeholders, not real data):
<your spoken reply>
ADD: <item>
REMEMBER: <key> = <value>

Never write commands for things the user did not say."""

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
            f"Reply style: {style}. Keep it to one to three spoken sentences unless asked for more."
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
                if arg.lower() not in added:
                    self.memory.add_item(self.project["id"], arg)
                    print(f"[Added to {self.project['name']}: {arg}]")
                    added.append(arg.lower())
            elif command == "DONE" and not any(mentioned(arg, a) for a in added):
                if self.memory.complete_item(self.project["id"], arg):
                    print(f"[Removed from {self.project['name']}: {arg}]")
        return "\n".join(spoken).strip() or "Done."

    def think(self, text):
        self.route_by_keyword(text)
        items_before = len(self.memory.open_items(self.project["id"]))
        added = self.apply_rules(text)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages += self.memory.recent_messages(self.project["id"], HISTORY_LIMIT)
        messages.append({"role": "user", "content": text + self.context()})

        response = ollama.chat(model=MODEL, messages=messages, keep_alive="30m",
                               think=THINK, options={"num_predict": 200})
        answer = self.apply_commands(response["message"]["content"], text, added)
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
    print("Speech: Whisper Tiny")
    print("Voice: macOS")
    print("\nEverything runs locally.")
    print("Press CTRL+C to exit.")

    assistant = Assistant()
    print(f"[Memory: {DB_PATH}]")
    print(f"[Project: {assistant.project['name']}]")

    if model_loaded():
        warm_up()
        speak(f"Hello! {assistant.name} here, ready when you are.")
    else:
        message = "Give me a moment, I'm warming up. I'll tell you when I'm ready."
        print(f"\nAssistant: {message}\n")
        voice = subprocess.Popen(["say", "-v", "Daniel", message])  # talk while loading
        warm_up()
        voice.wait()
        speak(f"{assistant.name} here, ready when you are. My first answer takes about a minute.")

    while True:
        try:
            text = listen()

            if not text:
                print("I didn't catch that. Let's try again.")
                continue

            print(f"\nYou: {text}")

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
