"""Local Whisper transcription for Note Taker.

Observes TRANSCRIBING state transitions, runs Whisper model.transcribe()
on a background thread, and dispatches results back to the main thread.
"""

import logging
import os
import threading

from Foundation import NSNotificationCenter
from PyObjCTools import AppHelper
import objc

from note_taker.errors import NoteTakerError
from note_taker.state import AppState

logger = logging.getLogger(__name__)


def _cleanup_temp_file(path: str) -> None:
    """Delete a temp WAV file, ignoring errors if already gone."""
    if not path:
        return
    try:
        os.unlink(path)
    except OSError as e:
        logger.debug("Transcriber: could not delete temp file %r: %s", path, e)


class Transcriber(objc.lookUpClass("NSObject")):
    """Transcribes audio files using a pre-loaded Whisper model.

    Observes com.note-taker.stateChanged and runs transcription on a
    background thread when TRANSCRIBING state is triggered.
    """

    # ------------------------------------------------------------------
    # Task 1: Initialisation
    # ------------------------------------------------------------------

    def initWithStateManager_model_(self, state_manager, model):
        self = objc.super(Transcriber, self).init()
        if self is None:
            return None
        self._state_manager = state_manager
        self._model = model
        self._is_transcribing = False
        self._shutting_down = False
        return self

    def start(self):
        """Register as NSNotification observer for stateChanged events."""
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self,
            objc.selector(self.handleStateChanged_, signature=b"v@:@"),
            "com.note-taker.stateChanged",
            None,
        )
        logger.debug("Transcriber started")

    def cleanup(self):
        """Unregister observer and prevent post-cleanup work."""
        self._shutting_down = True
        NSNotificationCenter.defaultCenter().removeObserver_name_object_(
            self,
            "com.note-taker.stateChanged",
            None,
        )
        logger.debug("Transcriber cleaned up")

    # ------------------------------------------------------------------
    # Task 2: NSNotification observer
    # ------------------------------------------------------------------

    def handleStateChanged_(self, notification):
        """Handle stateChanged notification; start transcription on TRANSCRIBING."""
        if notification.userInfo() is None:
            return
        new_state = notification.userInfo().get("new", "")
        if new_state == AppState.TRANSCRIBING.value:
            if self._shutting_down:
                return
            if self._is_transcribing:
                logger.warning("Transcriber: ignoring TRANSCRIBING — already transcribing")
                return
            audio_path = notification.userInfo().get("audioPath", "")
            if not audio_path:
                logger.error(
                    "Transcriber: TRANSCRIBING notification missing audioPath — transitioning to ERROR"
                )
                try:
                    self._state_manager.transition_to(
                        AppState.ERROR,
                        data={"message": "Recording error", "action": "Try again"},
                    )
                except NoteTakerError as e:
                    logger.warning("Transcriber: ERROR transition failed: %s", e)
                return
            self._is_transcribing = True
            threading.Thread(
                target=self._run_transcription,
                args=(audio_path,),
                daemon=True,
            ).start()

    # ------------------------------------------------------------------
    # Task 3: Background transcription
    # ------------------------------------------------------------------

    def _run_transcription(self, audio_path: str):
        """Run Whisper transcription. MUST only be called on a background thread."""
        if self._shutting_down:
            _cleanup_temp_file(audio_path)
            self._is_transcribing = False
            return
        try:
            result = self._model.transcribe(audio_path, fp16=False)
            text = result.get("text", "").strip()
            if not text:
                raise ValueError("Whisper returned empty transcription — no speech detected")
            AppHelper.callAfter(self._on_transcription_done, text, audio_path)
        except Exception as e:
            logger.exception("Transcriber: transcription error on background thread")
            AppHelper.callAfter(self._on_transcription_failed, str(e), audio_path)
        except BaseException as e:  # MemoryError, KeyboardInterrupt, etc.
            logger.error("Transcriber: fatal error on background thread: %s", e)
            AppHelper.callAfter(self._on_transcription_failed, str(e), audio_path)

    # ------------------------------------------------------------------
    # Task 4: Handle transcription success
    # ------------------------------------------------------------------

    def _on_transcription_done(self, text: str, audio_path: str):
        """Called on main thread when transcription succeeds."""
        self._is_transcribing = False
        _cleanup_temp_file(audio_path)
        if self._shutting_down:
            return
        try:
            self._state_manager.transition_to(AppState.IDLE, data={"text": text})
        except NoteTakerError as e:
            logger.warning("Transcriber: IDLE transition failed: %s", e)

    # ------------------------------------------------------------------
    # Task 5: Handle transcription failure
    # ------------------------------------------------------------------

    def _on_transcription_failed(self, error_msg: str, audio_path: str):
        """Called on main thread when transcription fails."""
        self._is_transcribing = False
        _cleanup_temp_file(audio_path)
        if self._shutting_down:
            return
        logger.error("Transcriber: transcription failed: %s", error_msg)
        try:
            self._state_manager.transition_to(
                AppState.ERROR,
                data={"message": "Transcription failed", "action": "Try again"},
            )
        except NoteTakerError as e:
            logger.warning("Transcriber: ERROR transition failed: %s", e)
            return
        try:
            self._state_manager.transition_to(AppState.IDLE)
        except NoteTakerError as e:
            logger.warning("Transcriber: IDLE recovery failed: %s", e)
