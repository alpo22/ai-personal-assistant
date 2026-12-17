#!/bin/bash
# Installs everything Winston needs on a Mac. Safe to run again: steps that
# are already done are skipped. Run from anywhere: ./setup.sh
set -euo pipefail

cd "$(dirname "$0")"

WHISPER_MODEL="ggml-base.en.bin"
WHISPER_URL="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/$WHISPER_MODEL"

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nERROR: %s\n' "$1" >&2; exit 1; }

# 1. Homebrew --------------------------------------------------------------
step "Checking Homebrew"
command -v brew >/dev/null || fail "Homebrew is not installed. Install it from https://brew.sh, then run this again."

# 2. Command-line tools -----------------------------------------------------
step "Installing SoX (records from the microphone)"
command -v rec >/dev/null && echo "Already installed." || brew install sox

step "Installing whisper.cpp (speech recognition)"
if command -v whisper-cli >/dev/null || [ -x "$HOME/whisper.cpp/build/bin/whisper-cli" ]; then
    echo "Already installed."
else
    brew install whisper-cpp
fi

step "Downloading the Whisper model"
mkdir -p models
if [ -s "models/$WHISPER_MODEL" ]; then
    echo "Already downloaded."
else
    curl -L --fail --progress-bar -o "models/$WHISPER_MODEL.part" "$WHISPER_URL"
    mv "models/$WHISPER_MODEL.part" "models/$WHISPER_MODEL"
fi

# 3. Ollama -----------------------------------------------------------------
step "Installing Ollama (runs the AI model)"
if command -v ollama >/dev/null; then
    echo "Already installed."
else
    brew install ollama
fi

step "Starting Ollama"
if ollama list >/dev/null 2>&1; then
    echo "Already running."
else
    if brew list ollama >/dev/null 2>&1; then
        brew services start ollama  # also starts it at every login
    else
        open -a Ollama  # installed as the desktop app instead
    fi
    for _ in $(seq 30); do
        ollama list >/dev/null 2>&1 && break
        sleep 1
    done
    ollama list >/dev/null 2>&1 || fail "Ollama did not start. Start it yourself, then run this again."
fi

# 4. Python -----------------------------------------------------------------
step "Setting up Python"
# Kokoro's onnxruntime only has builds for Python 3.10 to 3.14 (not macOS's
# own 3.9, nor 3.15 yet). Plain python3 could be either, so look for these
# versions by name, and install the newest with Homebrew if none is found.
# When onnxruntime supports a newer Python, add it here.
PYTHON_VERSIONS="3.14 3.13 3.12 3.11 3.10"
supported() {
    local version
    version=$("$1" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) || return 1
    case " $PYTHON_VERSIONS " in *" $version "*) return 0 ;; *) return 1 ;; esac
}
find_python() {
    local version path
    for version in $PYTHON_VERSIONS; do
        for path in "$(brew --prefix)/bin/python$version" "$(command -v "python$version" || true)"; do
            # Skip this project's own venv, which is on PATH if it's activated.
            case "$path" in "$PWD/venv/"*|"") continue ;; esac
            if [ -x "$path" ] && supported "$path"; then echo "$path"; return; fi
        done
    done
}
PYTHON=$(find_python)
if [ -z "$PYTHON" ]; then
    NEWEST=${PYTHON_VERSIONS%% *}
    echo "Python $NEWEST is needed. Installing it with Homebrew."
    brew install "python@$NEWEST"
    PYTHON=$(find_python)
    [ -n "$PYTHON" ] || fail "Could not find Python $NEWEST after installing it."
fi
echo "Using $("$PYTHON" --version) ($PYTHON)"
if [ -d venv ] && ! supported venv/bin/python; then
    echo "The existing venv uses $(venv/bin/python --version 2>&1 || echo 'a missing Python'). Rebuilding it."
    rm -rf venv
fi
[ -d venv ] || "$PYTHON" -m venv venv
venv/bin/pip install --quiet --upgrade pip
venv/bin/pip install --quiet -r requirements.txt
echo "Done."

# 5. The AI model -----------------------------------------------------------
MODEL=$(venv/bin/python -c 'from assistant import MODEL; print(MODEL)')
step "Downloading the AI model ($MODEL)"
ollama pull "$MODEL"

# 6. Voice ------------------------------------------------------------------
if [ "$(uname -m)" = "arm64" ]; then
    step "Downloading the Kokoro voice"
    KOKORO_URL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
    for file in kokoro-v1.0.onnx voices-v1.0.bin; do
        if [ -s "models/$file" ]; then
            echo "$file already downloaded."
        else
            curl -L --fail --progress-bar -o "models/$file.part" "$KOKORO_URL/$file"
            mv "models/$file.part" "models/$file"
        fi
    done
else
    # Kokoro needs Apple Silicon, so Intel Macs use the macOS Daniel voice.
    step "Checking the voice"
    if say -v '?' | grep -q '^Daniel'; then
        echo "Daniel is installed."
    else
        echo "Daniel is missing. Winston will fail to speak until you install it."
    fi
    cat <<'EOF'
For the best voice, install Daniel (Enhanced). This can't be scripted:
  System Settings > Accessibility > Spoken Content > System Voice >
  Manage Voices... > English (United Kingdom) > Daniel (Enhanced)

EOF
fi

step "All set. Start Winston with:"
echo "  source venv/bin/activate && python assistant.py"
echo
echo "The first time, macOS asks to let your terminal use the microphone. Allow it."
