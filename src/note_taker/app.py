"""Application lifecycle and permission management for Note Taker.

This is the main controller module. Only app.py imports and wires together
other modules. Every other module communicates through StateManager + NSNotificationCenter.
"""

import logging
import multiprocessing.resource_tracker
import threading
import warnings

from AppKit import (
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSObject,
    NSWorkspace,
    NSWorkspaceDidWakeNotification,
    NSWorkspaceWillSleepNotification,
)
from ApplicationServices import AXIsProcessTrusted
from AVFoundation import AVCaptureDevice, AVMediaTypeAudio
from Foundation import NSTimer, NSUserDefaults
from PyObjCTools import AppHelper
import HIServices
import objc

from note_taker.errors import NoteTakerError
from note_taker.hotkey import HotkeyListener
from note_taker.menubar import MenuBarController
from note_taker.overlay import OverlayController
from note_taker.paster import Paster
from note_taker.recorder import AudioRecorder
from note_taker.state import AppState, StateManager
from note_taker.transcriber import Transcriber

logger = logging.getLogger(__name__)

# AVFoundation authorization status constants
_AV_STATUS_NOT_DETERMINED = 0
_AV_STATUS_RESTRICTED = 1
_AV_STATUS_DENIED = 2
_AV_STATUS_AUTHORIZED = 3


class NoteTakerAppDelegate(NSObject):
    """Main application delegate — orchestrates launch sequence and lifecycle."""

    def init(self):
        self = objc.super(NoteTakerAppDelegate, self).init()
        if self is None:
            return None
        self.state_manager = None
        self._menubar = None
        self._accessibility_timer = None
        self._ws_nc = None
        self._hotkey_listener = None
        self._recorder = None
        self._transcriber = None
        self._paster = None
        self._overlay = None
        return self

    # ------------------------------------------------------------------
    # NSApplication delegate methods
    # ------------------------------------------------------------------

    def applicationDidFinishLaunching_(self, notification):
        """Main launch sequence orchestrator (Task 1.2)."""
        logger.info("note-taker starting...")

        # Task 1.3: Ensure accessory (no Dock icon) behavior
        NSApplication.sharedApplication().setActivationPolicy_(
            NSApplicationActivationPolicyAccessory
        )

        # Task 1.5: Register zero-config defaults
        self._register_defaults()

        # Task 1.4: Create state manager (starts in LOADING)
        self.state_manager = StateManager()

        # Task 1.8: Register sleep/wake observers
        self._register_sleep_wake_observers()

        # Story 1.3: Create menu bar icon (visible during permission wait)
        self._menubar = MenuBarController.alloc().initWithStateManager_(self.state_manager)

        # Task 1.6: Check accessibility — blocks flow if not granted
        self._check_accessibility()

    def applicationWillTerminate_(self, notification):
        """Clean shutdown (Task 1.9)."""
        logger.info("note-taker shutting down...")

        # Task 5.5: Clean up sleep/wake observers
        if self._ws_nc is not None:
            self._ws_nc.removeObserver_(self)
            self._ws_nc = None

        if self._menubar is not None:
            self._menubar.cleanup()

        if self._accessibility_timer is not None:
            self._accessibility_timer.invalidate()
            self._accessibility_timer = None

        if self._hotkey_listener is not None:
            self._hotkey_listener.cleanup()
            self._hotkey_listener = None

        if self._recorder is not None:
            self._recorder.cleanup()
            self._recorder = None

        if self._transcriber is not None:
            self._transcriber.cleanup()
            self._transcriber = None

        if self._paster is not None:
            self._paster.cleanup()
            self._paster = None

        if self._overlay is not None:
            self._overlay.shutdown()
            self._overlay = None

        # Suppress PyTorch/Whisper leaked semaphore warning at shutdown.
        # Whisper's internal multiprocessing creates semaphores we can't control.
        warnings.filterwarnings("ignore", "resource_tracker:", UserWarning)

    # ------------------------------------------------------------------
    # Task 2: NSUserDefaults zero-config
    # ------------------------------------------------------------------

    def _register_defaults(self):
        """Register fallback defaults — never overwrites user-changed values."""
        defaults = NSUserDefaults.standardUserDefaults()
        defaults.registerDefaults_({
            "triggerKey": "option",
            "modelName": "small",
        })

    # ------------------------------------------------------------------
    # Task 3: Accessibility permission gate
    # ------------------------------------------------------------------

    def _check_accessibility(self):
        """Check Accessibility permission; block flow if not granted."""
        if AXIsProcessTrusted():
            self._on_accessibility_granted()
            return

        # Show System Settings prompt
        options = {HIServices.kAXTrustedCheckOptionPrompt: True}
        HIServices.AXIsProcessTrustedWithOptions(options)

        logger.info("Waiting for Accessibility permission...")

        # Poll every 1s on main thread timer
        self._accessibility_timer = (
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.0, self, "checkAccessibilityTimer:", None, True
            )
        )

    def checkAccessibilityTimer_(self, timer):
        """Timer callback to recheck Accessibility permission (Task 3.5)."""
        if AXIsProcessTrusted():
            timer.invalidate()
            self._accessibility_timer = None
            logger.info("Accessibility permission granted")
            self._on_accessibility_granted()

    def _on_accessibility_granted(self):
        """Proceed after Accessibility is confirmed (Task 3.2/3.5)."""
        self._start_model_loading()

    # ------------------------------------------------------------------
    # Task 4: Background Whisper model loading
    # ------------------------------------------------------------------

    def _start_model_loading(self):
        """Start loading Whisper model on a background thread."""
        model_name = NSUserDefaults.standardUserDefaults().stringForKey_("modelName")
        thread = threading.Thread(
            target=self._load_model, args=(model_name,), daemon=True
        )
        thread.start()

    def _load_model(self, model_name):
        """Load Whisper model on background thread (Task 4.3)."""
        try:
            import whisper

            model = whisper.load_model(model_name)
            AppHelper.callAfter(self._on_model_loaded, model)
        except Exception as e:
            AppHelper.callAfter(self._on_model_load_failed, str(e))

    def _on_model_loaded(self, model):
        """Called on main thread when model loading succeeds (Task 4.5)."""
        self.state_manager.transition_to(AppState.IDLE)
        logger.info("Whisper model loaded — ready for dictation")

        # Story 2.1: Start hotkey listener only after IDLE — not during LOADING
        self._hotkey_listener = HotkeyListener.alloc().initWithStateManager_(
            self.state_manager
        )
        if self._hotkey_listener is None:
            logger.error("HotkeyListener initialization failed — hotkey will not work")
        else:
            self._hotkey_listener.start()

        # Story 2.2: Start audio recorder after hotkey listener
        self._recorder = AudioRecorder.alloc().initWithStateManager_(self.state_manager)
        if self._recorder is None:
            logger.error("AudioRecorder initialization failed — recording will not work")
        else:
            self._recorder.start()

        # Story 2.3: Start transcriber with already-loaded model
        self._transcriber = Transcriber.alloc().initWithStateManager_model_(
            self.state_manager, model
        )
        if self._transcriber is None:
            logger.error("Transcriber initialization failed — transcription will not work")
        else:
            self._transcriber.start()

        # Story 2.4: Start paster for text insertion
        self._paster = Paster.alloc().initWithStateManager_(self.state_manager)
        if self._paster is None:
            logger.error("Paster initialization failed — paste will not work")
            return
        self._paster.start()

        # Story 3.2: Overlay controller — fire glow + glass pill
        self._overlay = OverlayController.alloc().initWithStateManager_(self.state_manager)
        if self._overlay is None:
            logger.error("OverlayController initialization failed — overlay will not work")

    def _on_model_load_failed(self, error_msg):
        """Called on main thread when model loading fails (Task 4.6)."""
        logger.error("Failed to load model: %s", error_msg)
        self.state_manager.transition_to(
            AppState.ERROR,
            data={"message": f"Failed to load model: {error_msg}", "action": "Restart note-taker"},
        )

    # ------------------------------------------------------------------
    # Task 5: Sleep/wake handling
    # ------------------------------------------------------------------

    def _register_sleep_wake_observers(self):
        """Register for system sleep/wake notifications (Task 5.1–5.2)."""
        self._ws_nc = NSWorkspace.sharedWorkspace().notificationCenter()
        self._ws_nc.addObserver_selector_name_object_(
            self, "handleSystemWake:", NSWorkspaceDidWakeNotification, None
        )
        self._ws_nc.addObserver_selector_name_object_(
            self, "handleSystemSleep:", NSWorkspaceWillSleepNotification, None
        )

    def handleSystemWake_(self, notification):
        """Handle system wake — recover to IDLE if interrupted (Task 5.3)."""
        current = self.state_manager.current
        if current in (AppState.IDLE, AppState.LOADING):
            return

        logger.info("System wake — recovering from %s to IDLE", current.value)

        if current != AppState.ERROR:
            # RECORDING/TRANSCRIBING → ERROR first, then fall through to → IDLE
            try:
                self.state_manager.transition_to(AppState.ERROR)
            except NoteTakerError:
                pass

        try:
            self.state_manager.transition_to(AppState.IDLE)
        except NoteTakerError:
            logger.error("Wake recovery failed — stuck in %s", self.state_manager.current.value)

    def handleSystemSleep_(self, notification):
        """Handle system sleep — discard active recording/transcription (Task 5.4)."""
        current = self.state_manager.current
        if current in (AppState.RECORDING, AppState.TRANSCRIBING):
            logger.info("System sleep — discarding active %s", current.value)
            try:
                self.state_manager.transition_to(AppState.ERROR)
            except NoteTakerError:
                pass
            try:
                self.state_manager.transition_to(AppState.IDLE)
            except NoteTakerError:
                logger.error("Sleep recovery failed — stuck in %s", self.state_manager.current.value)


# ------------------------------------------------------------------
# Task 6: Microphone permission check utility
# ------------------------------------------------------------------


def check_microphone_permission(callback):
    """Check microphone permission status and invoke callback(granted: bool).

    This function is NOT called on launch — it's called when the first
    recording is requested (Story 2.2 will invoke it).

    The callback is always dispatched via AppHelper.callAfter to ensure
    consistent main-thread execution regardless of the permission state.
    """
    status = AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio)

    if status == _AV_STATUS_AUTHORIZED:
        AppHelper.callAfter(callback, True)
    elif status == _AV_STATUS_NOT_DETERMINED:
        AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            AVMediaTypeAudio,
            lambda granted: AppHelper.callAfter(callback, granted),
        )
    elif status == _AV_STATUS_RESTRICTED:
        logger.warning("Microphone access restricted (MDM or parental controls)")
        AppHelper.callAfter(callback, False)
    elif status == _AV_STATUS_DENIED:
        AppHelper.callAfter(callback, False)
    else:
        AppHelper.callAfter(callback, False)
