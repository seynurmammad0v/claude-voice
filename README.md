# Claude Voice Helper

Free voice-to-text helper for [Claude Code](https://claude.ai/claude-code) in the terminal.

Double-tap a key → speak → your words get pasted into Claude Code. That's it.

- **100% free** — no API keys, no subscriptions
- **Runs locally** — Whisper transcription happens on your machine
- **Accurate** — Whisper "small" model with tech vocabulary hints (recognizes "Claude Code", "Kubernetes", "PostgreSQL", etc.)
- **macOS only** (uses `pbcopy` + `pynput` for keyboard simulation)

## Demo

```
Terminal 1:                          Terminal 2:
$ python voice.py                    $ claude
  Loading Whisper 'small' model...
  Ready!                             > _

  Double-tap [K] to speak.           (type kk fast)
  🎤  Speak now...
  ⏳  Transcribing...
  ✅  refactor the auth middleware    > refactor the auth middleware_
```

## Install

```bash
git clone https://github.com/seynurmammad0v/claude-voice.git
cd claude-voice
bash setup.sh
```

Or manually:

```bash
# 1. System deps
brew install sox

# 2. Python deps (use a venv)
python3 -m venv .venv
source .venv/bin/activate
pip install openai-whisper pynput

# 3. macOS Accessibility permission
# System Settings → Privacy & Security → Accessibility → add your terminal app
```

## Usage

```bash
# Start the voice daemon (keep running in a separate tab)
python voice.py

# In another tab, open Claude Code
claude
```

Then in Claude Code: **double-tap K** → speak → text appears.

### Options

```bash
python voice.py --key j         # use J instead of K
python voice.py --model tiny    # faster, less accurate
python voice.py --model base    # balanced
python voice.py --model small   # default, good accuracy
python voice.py --model medium  # best accuracy, slower
python voice.py --test          # test that paste works
```

### Whisper Models

| Model  | Size   | Speed     | Accuracy |
|--------|--------|-----------|----------|
| tiny   | 75 MB  | ~1s       | OK       |
| base   | 150 MB | ~2s       | Good     |
| small  | 500 MB | ~3-5s     | Great    |
| medium | 1.5 GB | ~8-10s    | Best     |

## How It Works

1. `pynput` listens for a double-tap of your trigger key (default: K)
2. `sox` records audio from your mic, auto-stops after 2 seconds of silence
3. `openai-whisper` transcribes the audio locally with tech vocabulary hints
4. `pynput` simulates Cmd+V to paste the transcribed text into the active window

## Requirements

- macOS (Apple Silicon or Intel)
- Python 3.10+
- Microphone access
- Accessibility permission for your terminal app

## Troubleshooting

**Paste doesn't work**
→ Grant Accessibility permission: System Settings → Privacy & Security → Accessibility → enable your terminal app.

**"kk" appears but nothing happens**
→ Make sure `voice.py` is running in another terminal tab.

**Bad transcription accuracy**
→ Use `--model medium` for best accuracy. Add custom terms to `PROMPT_HINT` in `voice.py`.

**First word gets cut off**
→ Speak slightly after you hear the recording start. The recorder has a very low threshold to capture early speech.

## License

MIT
