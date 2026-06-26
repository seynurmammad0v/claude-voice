#!/usr/bin/env python3
"""
Voice Helper for Claude Code.

Double-tap K → speak → text gets pasted into Claude Code.
Uses Whisper for accurate transcription + pynput for pasting.
"""

import os
import subprocess
import sys
import tempfile
import threading
import time


def check_deps():
    missing = []
    try:
        subprocess.run(["sox", "--version"], capture_output=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        missing.append("sox → brew install sox")
    try:
        import whisper  # noqa: F401
    except ImportError:
        missing.append("openai-whisper → pip install openai-whisper")
    try:
        from pynput import keyboard  # noqa: F401
    except ImportError:
        missing.append("pynput → pip install pynput")
    if missing:
        print("\n  Missing:\n")
        for m in missing:
            print(f"    {m}")
        sys.exit(1)


class VoiceDaemon:
    # Hint words so Whisper recognizes tech terms correctly
    PROMPT_HINT = (
        "Claude Code, Obsidian, GitHub, API, terminal, TypeScript, JavaScript, "
        "Python, React, Node.js, Docker, Kubernetes, PostgreSQL, MongoDB, "
        "VS Code, SSH, JSON, YAML, REST, GraphQL, npm, pip, git, CLI, "
        "Slack, Jira, Notion, Figma, Vercel, AWS, GCP, Azure"
    )

    def __init__(self, trigger_key="k", model_name="small"):
        from pynput.keyboard import Controller, Key
        self.kb = Controller()
        self.Key = Key
        self.trigger_char = trigger_key.lower()
        self.last_tap = 0.0
        self.busy = False
        self.model_name = model_name
        self.model = None
        self.recording = False
        self.rec_process = None

    def load_model(self):
        import whisper
        print(f"  Loading Whisper '{self.model_name}' model...")
        self.model = whisper.load_model(self.model_name)
        print("  Ready!\n")

    def delete(self, n):
        for _ in range(n):
            self.kb.press(self.Key.backspace)
            self.kb.release(self.Key.backspace)

    def paste(self, text):
        subprocess.run(["pbcopy"], input=text.encode(), check=True)
        time.sleep(0.05)
        self.kb.press(self.Key.cmd)
        self.kb.press("v")
        self.kb.release("v")
        self.kb.release(self.Key.cmd)

    def on_key(self, key):
        try:
            char = key.char
        except AttributeError:
            return
        if not (char and char.lower() == self.trigger_char):
            return
        # If recording, single tap stops it
        if self.busy and self.recording:
            self.recording = False
            proc = self.rec_process
            if proc is not None:
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass
            self.last_tap = 0.0
            self.delete(1)
            return
        if self.busy:
            return
        now = time.time()
        if now - self.last_tap < 0.35:
            self.last_tap = 0.0
            threading.Thread(target=self.record_and_paste, daemon=True).start()
        else:
            self.last_tap = now

    def record_and_paste(self):
        self.busy = True
        try:
            # Delete "kk"
            self.delete(2)

            k = self.trigger_char.upper()
            print(f"\r  🎤  Speak now... (tap {k} to stop)              ", flush=True)

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                audio_path = f.name

            try:
                # Record — stops on 2s silence OR manual key tap
                self.rec_process = subprocess.Popen(
                    ["rec", "-r", "16000", "-c", "1", "-b", "16", audio_path,
                     "silence", "1", "0.05", "0.1%", "1", "2.0", "0.5%"],
                    stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                )
                self.recording = True
                self.rec_process.wait()
            except Exception as e:
                print(f"  Error: {e}")
                return
            finally:
                self.recording = False
                self.rec_process = None

            if not os.path.exists(audio_path) or os.path.getsize(audio_path) < 1000:
                print("\r  (no speech)                                   ")
                if os.path.exists(audio_path):
                    os.unlink(audio_path)
                return

            print("\r  ⏳  Transcribing...                            ", flush=True)
            try:
                result = self.model.transcribe(
                    audio_path, fp16=False, language="en",
                    initial_prompt=self.PROMPT_HINT,
                )
                text = result["text"].strip()
            finally:
                os.unlink(audio_path)

            if text:
                self.paste(text)
                print(f"\r  ✅  {text}")
            else:
                print("\r  (no speech)                                   ")
        finally:
            self.busy = False

    def run(self):
        from pynput import keyboard
        check_deps()
        self.load_model()

        k = self.trigger_char.upper()
        print(f"  Double-tap [{k}] → speak → tap [{k}] to stop → text gets pasted.")
        print(f"  Ctrl+C to quit.\n")

        try:
            with keyboard.Listener(on_press=self.on_key) as listener:
                listener.join()
        except KeyboardInterrupt:
            print("\n  Stopped.\n")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Voice helper for Claude Code")
    parser.add_argument("--key", default="k", help="Letter to double-tap (default: k)")
    parser.add_argument("--model", default="small", choices=["tiny", "base", "small", "medium"],
                        help="tiny=fast, base=ok, small=good, medium=best (default: small)")
    parser.add_argument("--test", action="store_true", help="Test paste works")
    args = parser.parse_args()

    if args.test:
        check_deps()
        from pynput.keyboard import Controller, Key
        kb = Controller()
        print("  Click into Claude Code! Pasting in 3 seconds...")
        time.sleep(3)
        subprocess.run(["pbcopy"], input=b"hello from voice helper", check=True)
        kb.press(Key.cmd)
        kb.press("v")
        kb.release("v")
        kb.release(Key.cmd)
        print("  Done! Did text appear?")
        return

    daemon = VoiceDaemon(trigger_key=args.key, model_name=args.model)
    daemon.run()


if __name__ == "__main__":
    main()
