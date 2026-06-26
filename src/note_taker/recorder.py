"""Audio recording and silence detection for Note Taker.

Captures audio via AVAudioEngine (AVFoundation/PyObjC), detects silence,
and saves a WAV file before transitioning state to TRANSCRIBING or IDLE.
"""

import logging
import os
import struct
import tempfile
import time
import wave

from AVFoundation import AVAudioEngine
from Foundation import NSNotificationCenter
from PyObjCTools import AppHelper
import objc

from note_taker.errors import NoteTakerError
from note_taker.state import AppState

STOP_RECORDING_NOTIFICATION = "com.note-taker.stopRecording"
MAX_RECORDING_SECONDS = 300  # 5-minute cap to prevent unbounded memory growth

logger = logging.getLogger(__name__)


class AudioRecorder(objc.lookUpClass("NSObject")):
    """Records audio via AVAudioEngine, detects silence, and saves WAV files.

    Observes com.note-taker.stateChanged and starts/stops AVAudioEngine
    in response to RECORDING state transitions.
    Posts com.note-taker.audioLevel notifications during active recording.
    """

    # ------------------------------------------------------------------
    # Task 1: Initialisation
    # ------------------------------------------------------------------

    def initWithStateManager_(self, state_manager):
        self = objc.super(AudioRecorder, self).init()
        if self is None:
            return None

        # Task 1.2
        self._state_manager = state_manager
        self._engine = None
        self._is_recording = False
        self._shutting_down = False  # P11: prevent post-cleanup start

        # Task 1.3
        self._silence_start = 0.0
        self._silence_threshold = 0.02
        self._silence_duration = 2.0

        # Task 1.4
        self._audio_frames = []
        self._audio_format = None
        self._temp_path = ""
        self._speech_detected = False  # P3: tracks real speech above threshold
        self._silence_stop_dispatched = False
        self._stop_requested = False  # set if stop arrives before engine ready
        self._recording_start = 0.0  # monotonic time when recording started

        return self

    # Task 1.5
    def start(self):
        """Register as NSNotification observer for stateChanged and stopRecording events."""
        nc = NSNotificationCenter.defaultCenter()
        nc.addObserver_selector_name_object_(
            self,
            objc.selector(self.handleStateChanged_, signature=b"v@:@"),
            "com.note-taker.stateChanged",
            None,
        )
        nc.addObserver_selector_name_object_(
            self,
            objc.selector(self.handleStopRecording_, signature=b"v@:@"),
            STOP_RECORDING_NOTIFICATION,
            None,
        )
        logger.debug("AudioRecorder started")

    # Task 1.6
    def cleanup(self):
        """Unregister observer, stop engine if running."""
        self._shutting_down = True  # P11: block any queued _start_recording calls
        nc = NSNotificationCenter.defaultCenter()
        nc.removeObserver_name_object_(
            self,
            "com.note-taker.stateChanged",
            None,
        )
        nc.removeObserver_name_object_(
            self,
            STOP_RECORDING_NOTIFICATION,
            None,
        )
        if self._is_recording:
            self._force_stop()
        logger.debug("AudioRecorder cleaned up")

    # ------------------------------------------------------------------
    # Task 2: NSNotification observer
    # ------------------------------------------------------------------

    def handleStateChanged_(self, notification):
        """Handle stateChanged notification; dispatch recording on/off."""
        # P10: guard against None userInfo
        user_info = notification.userInfo()
        if not user_info:
            return
        new_state = user_info.get("new", "")

        # Task 2.2: String comparison (established pattern from menubar.py)
        if new_state == AppState.RECORDING.value:
            # Task 2.3: Start on main thread (engine setup must be on main thread)
            AppHelper.callAfter(self._start_recording)
        else:
            # Task 2.4: Safety guard — stop if we're somehow still recording
            if self._is_recording:
                AppHelper.callAfter(self._force_stop)

    def handleStopRecording_(self, notification):
        """Handle stopRecording notification from hotkey single-tap."""
        if self._is_recording:
            AppHelper.callAfter(self._stop_on_manual_request)
        else:
            # Engine may still be starting — flag for check after setup completes
            self._stop_requested = True

    def _stop_on_manual_request(self):
        """Stop recording on manual request (hotkey single-tap). Main thread."""
        if not self._is_recording:
            return
        # Always save WAV and transition to TRANSCRIBING, even if no speech.
        # If no speech was detected, Whisper will return empty text and
        # the transcriber will handle it gracefully.
        self._stop_recording(transition_to_idle=False)

    # ------------------------------------------------------------------
    # Task 3: AVAudioEngine recording setup
    # ------------------------------------------------------------------

    def _start_recording(self):
        """Set up and start AVAudioEngine. Runs on main thread."""
        # P11: abort if cleanup has run
        if self._shutting_down:
            return

        # Task 3.1
        self._engine = AVAudioEngine.alloc().init()
        self._audio_frames = []
        self._speech_detected = False  # P3: reset per-session flag
        self._silence_stop_dispatched = False

        # Task 3.2
        input_node = self._engine.inputNode()
        # P9: guard against no input device
        if input_node is None:
            logger.error("Recorder: AVAudioEngine has no input node")
            self._engine = None
            try:
                self._state_manager.transition_to(
                    AppState.ERROR,
                    data={
                        "message": "No audio input device",
                        "action": "Connect a microphone and try again",
                    },
                )
            except NoteTakerError as e:
                logger.warning("Recorder: ERROR transition failed: %s", e)
            return

        self._audio_format = input_node.outputFormatForBus_(0)

        # Task 3.3 — P1: mkstemp avoids TOCTOU race (mktemp is deprecated)
        fd, self._temp_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)

        # Task 3.4 — P8: guard against duplicate-tap exception
        try:
            input_node.installTapOnBus_bufferSize_format_block_(
                0,
                4410,
                None,
                self._tap_block,
            )
        except Exception as e:
            logger.error("Recorder: failed to install audio tap: %s", e)
            self._engine = None
            try:
                self._state_manager.transition_to(
                    AppState.ERROR,
                    data={
                        "message": "Microphone unavailable",
                        "action": "Check microphone in System Settings > Privacy > Microphone",
                    },
                )
            except NoteTakerError as e2:
                logger.warning("Recorder: ERROR transition failed: %s", e2)
            return

        # Task 3.5
        success = self._engine.startAndReturnError_(None)
        if not success:
            logger.error("Recorder: AVAudioEngine failed to start")
            # P2: remove tap before dropping engine reference
            try:
                input_node.removeTapOnBus_(0)
            except Exception:
                pass
            self._engine = None
            try:
                self._state_manager.transition_to(
                    AppState.ERROR,
                    data={
                        "message": "Microphone unavailable",
                        "action": "Check microphone in System Settings > Privacy > Microphone",
                    },
                )
            except NoteTakerError as e:
                logger.warning("Recorder: ERROR transition failed: %s", e)
            return

        # P5: set _is_recording True only after engine successfully starts
        self._is_recording = True
        # Task 3.6
        now = time.monotonic()
        self._silence_start = now
        self._recording_start = now
        logger.info("Recorder: recording started")

        # Check if a stop was requested while engine was starting
        if self._stop_requested:
            self._stop_requested = False
            self._stop_on_manual_request()

    # ------------------------------------------------------------------
    # Task 4: Tap block — audio level + accumulation (runs on audio thread)
    # ------------------------------------------------------------------

    def _tap_block(self, buffer, when):
        """Called by AVAudioEngine on the audio thread for each buffer."""
        if not self._is_recording:
            return

        # Task 4.2: Extract PCM float samples via floatChannelData()
        # PyObjC bridges AVAudioPCMBuffer.floatChannelData() as a tuple of
        # varlist objects (one per channel). Each varlist supports [index] access.
        # This replaces the broken audioBufferList().mBuffers approach — PyObjC's
        # AudioBufferList wrapper does not expose mBuffers as a Python attribute.
        fcd = buffer.floatChannelData()
        if not fcd:
            return
        ch0 = fcd[0]
        if not ch0:
            return
        frame_count = int(buffer.frameLength())
        if frame_count == 0:
            return

        samples = [ch0[i] for i in range(frame_count)]

        # Task 4.3: Compute RMS level, scale and clamp to 0.0–1.0
        rms = (sum(s * s for s in samples) / frame_count) ** 0.5
        level = min(1.0, rms * 8.0)

        # Task 4.4: Convert to 16-bit PCM and accumulate
        pcm_bytes = struct.pack(
            f"<{frame_count}h",
            *[max(-32768, min(32767, int(s * 32767))) for s in samples],
        )
        self._audio_frames.append(pcm_bytes)

        # Task 4.6: Silence detection (pure float ops — safe on audio thread)
        # P3: track whether any speech exceeded the threshold this session
        now = time.monotonic()
        if level > self._silence_threshold:
            self._speech_detected = True
            self._silence_start = now
        elif now - self._silence_start > self._silence_duration:
            if not self._silence_stop_dispatched:
                self._silence_stop_dispatched = True
                AppHelper.callAfter(self._stop_on_silence)

        # Max recording duration cap — prevents unbounded memory growth
        if now - self._recording_start > MAX_RECORDING_SECONDS:
            if not self._silence_stop_dispatched:
                self._silence_stop_dispatched = True
                logger.warning("Recorder: max recording duration (%ds) reached", MAX_RECORDING_SECONDS)
                AppHelper.callAfter(self._stop_on_silence)

        # Task 4.5: Post audio level notification on main thread
        AppHelper.callAfter(self._post_audio_level, level)

    # ------------------------------------------------------------------
    # Task 5: Post audioLevel notification
    # ------------------------------------------------------------------

    def _post_audio_level(self, level):
        """Post com.note-taker.audioLevel notification. Runs on main thread."""
        # Task 5.3: Guard against stale posts after recording stops
        if not self._is_recording:
            return
        NSNotificationCenter.defaultCenter().postNotificationName_object_userInfo_(
            "com.note-taker.audioLevel", None, {"level": level}
        )

    # ------------------------------------------------------------------
    # Task 6: Stop + file save
    # ------------------------------------------------------------------

    def _stop_on_silence(self):
        """Triggered on main thread when silence duration is exceeded."""
        # Guard: may be called multiple times before main thread processes it
        if not self._is_recording:
            return

        # Task 6.1 — P3: use _speech_detected flag (empty-frames check is unreachable
        # because silence frames are accumulated too, making the list never empty)
        if not self._speech_detected:
            self._stop_recording(transition_to_idle=True)
        else:
            self._stop_recording(transition_to_idle=False)

    def _stop_recording(self, *, transition_to_idle):
        """Stop the engine and save WAV (unless transitioning to idle). Main thread."""
        # Task 6.2: Guard
        if not self._is_recording:
            return

        self._is_recording = False

        # Remove tap and stop engine
        self._engine.inputNode().removeTapOnBus_(0)
        self._engine.stop()
        self._engine = None

        if transition_to_idle:
            # Task 6.5: No speech — return to IDLE silently, no WAV, no error
            logger.info("Recorder: no speech detected — returning to IDLE")
            try:
                self._state_manager.transition_to(AppState.IDLE)
            except NoteTakerError as e:
                logger.warning("Recorder: IDLE transition failed: %s", e)
            return

        # P4: guard against empty temp path
        if not self._temp_path:
            logger.error("Recorder: no temp path — cannot save WAV")
            try:
                self._state_manager.transition_to(
                    AppState.ERROR,
                    data={"message": "Recording failed", "action": "Try again"},
                )
            except NoteTakerError as e:
                logger.warning("Recorder: ERROR transition failed: %s", e)
            return

        # Task 6.3: Save WAV file — P4: handle disk/IO errors
        sample_rate = int(self._audio_format.sampleRate()) if self._audio_format else 44100
        try:
            with wave.open(self._temp_path, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)  # 16-bit
                wav.setframerate(sample_rate)
                wav.writeframes(b"".join(self._audio_frames))
        except OSError as e:
            logger.error("Recorder: failed to save WAV: %s", e)
            try:
                self._state_manager.transition_to(
                    AppState.ERROR,
                    data={"message": "Failed to save recording", "action": "Check disk space"},
                )
            except NoteTakerError as e2:
                logger.warning("Recorder: ERROR transition failed: %s", e2)
            return

        logger.info("Recorder: saved WAV to %s", self._temp_path)

        # Task 6.4: Transition to TRANSCRIBING with audio path
        try:
            self._state_manager.transition_to(
                AppState.TRANSCRIBING, data={"audioPath": self._temp_path}
            )
        except NoteTakerError as e:
            logger.warning("Recorder: TRANSCRIBING transition failed: %s", e)

    def _force_stop(self):
        """Safety guard: stop engine/tap immediately. Main thread."""
        # Task 6.6
        if not self._is_recording:
            return
        self._is_recording = False
        try:
            self._engine.inputNode().removeTapOnBus_(0)
            self._engine.stop()
        except Exception as e:
            logger.warning("Recorder: error during force stop: %s", e)
        finally:
            self._engine = None
        logger.info("Recorder: force stopped")
