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

TESTING
-------
Test Ollama:
   ollama run qwen2.5:3b

Test speech:
   say "Hello, this is a test."

PROJECT STRUCTURE
-----------------
/var/www/ai-personal-assistant/
    assistant.py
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