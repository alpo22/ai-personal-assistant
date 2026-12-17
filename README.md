PERSONAL AI ASSISTANT
====================

A locally running voice assistant built with Python, Ollama, Qwen and Whisper.

No AI subscriptions or cloud AI services required.

REQUIREMENTS
------------
- macOS Monterey 12.7.6
- Ollama 0.12.3
- Qwen qwen3:4b-instruct
- Python 3.14
- whisper.cpp
- SoX
- Daniel (Enhanced) macOS voice


SETUP
-----
- installed ollama v0.12.3 DMG from github
- `ollama pull qwen2.5:3b`
- `cd ~ && git clone https://github.com/ggml-org/whisper.cpp.git`
- `cd ~/whisper.cpp`
- `cmake -B build`
- `cmake --build build -j 4`
- `sh ./models/download-ggml-model.sh base.en`
- `brew install sox`
- new terminal
- `sudo mkdir -p /var/www/ai-personal-assistant`
- `sudo chown -R $(whoami):staff /var/www/ai-personal-assistant`
- `cd /var/www/ai-personal-assistant`
- `python3 -m venv venv`
- `source venv/bin/activate`
- `pip install ollama`
- `cd ~/whisper.cpp`
- `sh ./models/download-ggml-model.sh tiny.en`

VOICE SETUP
-----------
The assistant speaks with Daniel, a British-English macOS voice. Install
the Enhanced version for better quality:

1. Open System Preferences > Accessibility > Spoken Content.
2. Next to System Voice, choose Customize...
3. Under English (United Kingdom), tick Daniel (Enhanced) and click OK
   to download it.
4. Set System Voice to Daniel (Enhanced).

Check that it works. From terminal type: `say -v Daniel "Hello, this is a test."`

STARTING THE ASSISTANT
----------------------
1. Open Terminal.
2. Navigate to the project:          cd /var/www/ai-personal-assistant
3. Activate the Python environment:  source venv/bin/activate
4. Make sure Ollama is running.
5. Start the assistant:              python assistant.py

USING THE ASSISTANT
-------------------
1. Press ENTER when prompted.
2. Wait for "Speak now", then speak into your microphone.
3. Press ENTER again to stop recording.
4. Wait for the AI to process your request.
5. The assistant will speak its response.

Say "exit", "quit", "goodbye" or just CTRL+C to end the session.

If Winston probably misheard you, it asks you to say it again instead of
guessing. It checks two things: Whisper's confidence in its transcript (shown
as [Heard with 87% confidence]), and whether the words make sense. Misheard
messages are not saved to memory. To make it more or less fussy, change
MIN_CONFIDENCE in assistant.py (default 0.65).

MEMORY AND PROJECTS
-------------------
The assistant is called Winston. Everything is stored in winston.db (SQLite)
in the project folder, so it survives restarts. Delete that file to start fresh.

Winston remembers:
- Facts about you: "I live in Calgary", "call me Sam", "be brief",
  "be sarcastic" / "don't be sarcastic", "your name is Jarvis".
- Every conversation, sorted into projects. It starts with General,
  To-do list, Shopping list and Reminders.
- A list per project: "add milk and eggs to my shopping list", "and bread",
  "I bought the eggs", "remove milk from my shopping list".

Projects:
- Mention a project by name ("my shopping list", "my diet") to switch to it.
- Start a new one with "start tracking my diet", "let's talk about my
  health" or "start a project about the garden". The model can also start one
  itself when you begin a new topic.
- Otherwise Winston stays in the current project, and the next session
  starts in the project you used last.
- The terminal shows [Project: ...], [Remembered ...] and [Added to ...]
  so you can see what was stored.

Common phrases are handled by simple rules in assistant.py, which are fast and
reliable. Everything else goes to the model, which adds hidden command lines
to its reply. A command only counts if it matches what you actually said.

Inspect the memory:
   sqlite3 winston.db "select * from facts; select name from projects;"

TESTING
-------
Test Ollama:
   ollama run qwen2.5:3b

Test speech:
   say -v Daniel "Hello, this is a test."

PROJECT STRUCTURE
-----------------
/var/www/ai-personal-assistant/
    assistant.py      voice loop and thinking
    memory.py         SQLite storage
    winston.db        your memory (created on first run, not in git)
    test_ollama.py
    README.md
    venv/

Whisper is installed separately in:
   ~/whisper.cpp/

PRIVACY
-------
AI processing, speech recognition and voice generation run locally on the Mac.

Internet access is only used for retrieving external information.

COST
----
Free. No AI subscriptions or paid API services.


HOW IT WORKS
------------
- Qwen is the AI model (the LLM), a 2GB file of numbers. The brain.
- Ollama loads Qwen into memory. Receives text, runs the model, sends back text.
- `assistant.py` is the "harness" (the code wrapped around the AI model). Converts voice to text, handles memory, passes proper text into Ollama.

I speak → Whisper writes it down → Winston builds the prompt → Ollama runs Qwen → Winston saves memory → `say` speaks the reply.

Two parts are both called "ollama":

- The Ollama app, which you installed. It does the actual work.
- The ollama Python package in your venv. It's just a small connector that lets Python talk to the app.

Without the Ollama app running, Winston fails with a connection error whenever it tries to think. Earlier, when I mentioned Splash, I meant it would replace this middle layer. On your Intel Mac, Ollama is the right choice.