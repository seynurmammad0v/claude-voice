#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$SCRIPT_DIR/.venv"

echo ""
echo "  Claude Voice Helper — Setup"
echo "  ============================"
echo ""

# sox
if command -v sox &>/dev/null; then
    echo "  [ok] sox"
else
    echo "  Installing sox..."
    brew install sox
fi

# venv
if [ ! -f "$VENV/bin/python3" ]; then
    echo "  Creating venv..."
    python3 -m venv "$VENV"
fi

# python deps
echo "  Installing Python packages..."
"$VENV/bin/pip" install --quiet openai-whisper pynput
echo "  [ok] Python packages"

# download whisper model
echo "  Downloading Whisper 'small' model (~500 MB, one-time)..."
"$VENV/bin/python3" -c "import whisper; whisper.load_model('small')" 2>/dev/null
echo "  [ok] Whisper model"

echo ""
echo "  Done! Run with:"
echo ""
echo "    $VENV/bin/python3 $SCRIPT_DIR/voice.py"
echo ""
echo "  Or add an alias to your shell:"
echo ""
echo "    alias voice='$VENV/bin/python3 $SCRIPT_DIR/voice.py'"
echo ""
echo "  Don't forget: System Settings → Privacy & Security → Accessibility"
echo "  → enable your terminal app (required for paste to work)."
echo ""
