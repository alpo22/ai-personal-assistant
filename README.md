PERSONAL AI ASSISTANT
====================

A locally running voice assistant built with Python, Ollama, Qwen and Whisper.

No AI subscriptions or cloud AI services required.

REQUIREMENTS
------------
- macOS Monterey 12.7.6
- Ollama 0.12.3
- Qwen 2.5 3B
- Python 3.14
- whisper.cpp
- SoX
- Daniel (Enhanced) macOS voice

VOICE SETUP
-----------
The assistant speaks with Daniel, a British-English macOS voice. Install
the Enhanced version for better quality:

1. Open System Preferences > Accessibility > Spoken Content.
2. Next to System Voice, choose Customize...
3. Under English (United Kingdom), tick Daniel (Enhanced) and click OK
   to download it.
4. Set System Voice to Daniel (Enhanced).

Check that it works:
   say -v Daniel "Hello, this is a test."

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
2. Speak into your microphone.
3. Press CTRL+C to stop recording.
4. Wait for the AI to process your request.
5. The assistant will speak its response.

Say "exit", "quit" or "goodbye" to end the session.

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