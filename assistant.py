
import subprocess
import os
import ollama
import tempfile

# Configuration
MODEL = "qwen2.5:3b"
WHISPER = os.path.expanduser("~/whisper.cpp/build/bin/whisper-cli")
WHISPER_MODEL = os.path.expanduser("~/whisper.cpp/models/ggml-tiny.en.bin")

def speak(text):
    print(f"\nAssistant: {text}\n")
    subprocess.run(["say", text])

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

def think(text, history):
    history.append({"role": "user", "content": text})

    response = ollama.chat(
        model=MODEL,
        messages=history
    )

    answer = response["message"]["content"]
    history.append({"role": "assistant", "content": answer})

    return answer

def main():
    print("\n================================")
    print("  PERSONAL AI ASSISTANT")
    print("================================")
    print("AI: Qwen 2.5 3B")
    print("Speech: Whisper Tiny")
    print("Voice: macOS")
    print("\nEverything runs locally.")
    print("Press CTRL+C to exit.")

    history = [
        {
            "role": "system",
            "content": (
                "You are my personal computer assistant. "
                "Be friendly, conversational and concise. "
                "Speak naturally and avoid unnecessary detail."
            )
        }
    ]

    speak("Hello! Your personal assistant is ready.")

    while True:
        try:
            text = listen()

            if not text:
                print("I didn't catch that. Let's try again.")
                continue

            print(f"\nYou: {text}")

            if text.lower().strip() in ["exit", "quit", "goodbye"]:
                speak("Goodbye!")
                break

            answer = think(text, history)
            speak(answer)

        except KeyboardInterrupt:
            print("\nShutting down.")
            break

        except Exception as error:
            print(f"Error: {error}")

if __name__ == "__main__":
    main()

