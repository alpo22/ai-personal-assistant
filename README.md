PERSONAL AI ASSISTANT
====================

A locally running voice assistant built with Python, Ollama, Qwen and Whisper.

No AI subscriptions or cloud AI services required.

REQUIREMENTS
------------
- A Mac. Apple Silicon (M1 or newer) runs the model on the GPU and answers
  in a second or two. Intel Macs work too, but take 10-30 seconds an answer.
- Homebrew (https://brew.sh)
- Python 3.9 or newer (macOS includes one)
- A microphone and speakers

setup.sh installs the rest with Homebrew: Ollama and whisper.cpp.

INSTALLATION
------------
1. Clone the project anywhere you like:
       git clone https://github.com/<you>/ai-personal-assistant.git ~/code/winston
       cd ~/code/winston

2. Run the setup script:
       ./setup.sh

   It installs the tools, downloads the Whisper model and (on Apple Silicon)
   the Kokoro voice into models/, creates the Python environment (venv/) from
   requirements.txt, starts Ollama and downloads the AI model. It's safe to
   run again; finished steps are skipped.

3. Intel Macs only: install the Daniel (Enhanced) voice (see VOICE SETUP below).

4. Moving from another Mac? Copy your memory across, or Winston starts fresh:
       scp oldmac:/path/to/ai-personal-assistant/winston.db .

Which AI model?
The model is set by MODEL at the top of assistant.py: qwen3.5:9b on Apple
Silicon, qwen3:4b-instruct on Intel. To try another, change MODEL and run
./setup.sh again to download it. With 16 GB of memory, about 12B is the
largest that fits (for example gemma3:12b).

VOICE SETUP
-----------
On Apple Silicon (macOS 13 or newer), Winston speaks with Kokoro, a local
text-to-speech model, using the British voice bm_george. setup.sh downloads
it; nothing else to do. To change the voice or speed, edit VOICE and SPEED
at the top of voice.py.

Kokoro can't run on Intel Macs, so there Winston uses Daniel, a British-English
macOS voice. Install the Enhanced version for better quality:

1. Open System Settings > Accessibility > Spoken Content.
   (On macOS 12 and older: System Preferences > Accessibility > Spoken Content.)
2. Next to System Voice, choose Manage Voices... (or Customize...).
3. Under English (United Kingdom), tick Daniel (Enhanced) and download it.

Check that it works. From terminal type: `say -v Daniel "Hello, this is a test."`

STARTING THE ASSISTANT
----------------------
    cd ~/code/winston
    source venv/bin/activate
    python assistant.py

Ollama must be running. If you installed it with setup.sh, it starts
automatically at login. The first time, macOS asks to let your terminal use
the microphone. Allow it.

USING THE ASSISTANT
-------------------
1. Press ENTER, and talk when it says "Listening...".
2. Stop talking: after about a second of quiet, Winston answers.
3. For 5 seconds after he answers, he listens for a follow-up, so you can
   reply without pressing ENTER. After that, press ENTER again.
4. To cut Winston off, press ENTER while he's talking. He stops and listens.

The microphone is only on while it says "Listening...". Coughs and bumps
are ignored.

To change how long Winston waits for you to start talking, see
WAIT_AFTER_ENTER and WAIT_FOR_FOLLOW_UP in assistant.py. To change when
speech starts and ends, see the settings at the top of microphone.py
(END_SILENCE: the pause that ends your turn; START_MARGIN: how loud speech is).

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
Test Ollama with the configured model:
   python test_ollama.py

Test speech:
   python -c 'import voice; print(voice.load()); voice.say("Hello, this is a test.")'

PROJECT STRUCTURE
-----------------
ai-personal-assistant/
    assistant.py       voice loop and thinking
    voice.py           text to speech (Kokoro, or `say` on Intel)
    microphone.py      recording, and when you start and stop talking
    memory.py          SQLite storage
    setup.sh           installs everything
    requirements.txt   Python packages
    test_ollama.py
    README.md
    winston.db         your memory (created on first run, not in git)
    models/            Whisper and Kokoro models (downloaded by setup.sh, not in git)
    venv/              Python environment (created by setup.sh, not in git)

whisper-cli is installed by Homebrew. A whisper.cpp built by hand in
~/whisper.cpp/ also works.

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

I speak → Whisper writes it down → Winston builds the prompt → Ollama runs Qwen → Winston saves memory → Kokoro speaks the reply.

Two parts are both called "ollama":

- The Ollama app, which you installed. It does the actual work.
- The ollama Python package in your venv. It's just a small connector that lets Python talk to the app.

Without the Ollama app running, Winston fails with a connection error whenever it tries to think. Earlier, when I mentioned Splash, I meant it would replace this middle layer. On your Intel Mac, Ollama is the right choice.