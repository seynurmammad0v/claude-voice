"""Text insertion via clipboard and Cmd+V simulation for Note Taker.

Observes TRANSCRIBING→IDLE state transitions with transcribed text,
copies text to NSPasteboard, and simulates Cmd+V via CGEvent to paste
at the active cursor position.
"""

import logging

from AppKit import NSPasteboard
from Foundation import NSNotificationCenter
import Quartz
import objc

from note_taker.errors import NoteTakerError
from note_taker.state import AppState

logger = logging.getLogger(__name__)

V_KEYCODE = 0x09


class Paster(objc.lookUpClass("NSObject")):
    """Pastes transcribed text at the active cursor via clipboard + Cmd+V.

    Observes com.note-taker.stateChanged and triggers paste when
    TRANSCRIBING→IDLE transition includes transcribed text.
    """

    # ------------------------------------------------------------------
    # Task 1: Initialisation
    # ------------------------------------------------------------------

    def initWithStateManager_(self, state_manager):
        self = objc.super(Paster, self).init()
        if self is None:
            return None
        self._state_manager = state_manager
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
        logger.debug("Paster started")

    def cleanup(self):
        """Unregister observer and prevent post-cleanup work."""
        self._shutting_down = True
        NSNotificationCenter.defaultCenter().removeObserver_name_object_(
            self,
            "com.note-taker.stateChanged",
            None,
        )
        logger.debug("Paster cleaned up")

    # ------------------------------------------------------------------
    # Task 2: NSNotification observer
    # ------------------------------------------------------------------

    def handleStateChanged_(self, notification):
        """Handle stateChanged notification; paste on TRANSCRIBING→IDLE with text."""
        if notification.userInfo() is None:
            return

        new_state = notification.userInfo().get("new", "")
        old_state = notification.userInfo().get("old", "")

        if old_state != AppState.TRANSCRIBING.value or new_state != AppState.IDLE.value:
            return

        text = notification.userInfo().get("text", "")
        if not text or self._shutting_down:
            return

        self._paste_text(text)

    # ------------------------------------------------------------------
    # Task 3: Clipboard write
    # ------------------------------------------------------------------

    def _copy_to_clipboard(self, text):
        """Copy text to the system clipboard. Returns True on success."""
        pasteboard = NSPasteboard.generalPasteboard()
        pasteboard.clearContents()
        success = pasteboard.setString_forType_(text, "public.utf8-plain-text")
        return bool(success)

    # ------------------------------------------------------------------
    # Task 4: Cmd+V simulation via CGEvent
    # ------------------------------------------------------------------

    def _simulate_cmd_v(self):
        """Simulate Cmd+V keystroke via CGEvent. Returns True on success."""
        event_down = Quartz.CGEventCreateKeyboardEvent(None, V_KEYCODE, True)
        if event_down is None:
            return False
        event_up = Quartz.CGEventCreateKeyboardEvent(None, V_KEYCODE, False)
        if event_up is None:
            return False

        Quartz.CGEventSetFlags(event_down, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventSetFlags(event_up, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event_down)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event_up)

        return True

    # ------------------------------------------------------------------
    # Task 5: Paste orchestration
    # ------------------------------------------------------------------

    def _paste_text(self, text):
        """Copy text to clipboard and simulate Cmd+V to paste at cursor."""
        if not self._copy_to_clipboard(text):
            logger.error("Paster: clipboard write failed")
            self._error_and_recover(
                "Clipboard error — try again", "Try again"
            )
            return

        if not self._simulate_cmd_v():
            logger.warning("Paster: Cmd+V simulation failed — text is in clipboard")
            self._error_and_recover(
                "Couldn't paste — text copied to clipboard, use Cmd+V",
                "Use Cmd+V to paste",
            )
            return

        logger.debug("Paster: text pasted successfully")

    def _error_and_recover(self, message, action):
        """Transition to ERROR and then recover to IDLE."""
        try:
            self._state_manager.transition_to(
                AppState.ERROR,
                data={"message": message, "action": action},
            )
        except NoteTakerError as e:
            logger.warning("Paster: ERROR transition failed: %s", e)
            return
        try:
            self._state_manager.transition_to(AppState.IDLE)
        except NoteTakerError as e:
            logger.warning("Paster: IDLE recovery failed: %s", e)
