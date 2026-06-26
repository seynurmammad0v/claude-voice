"""Global hotkey listener for Note Taker.

Listens for modifier key events using NSEvent global/local monitors.
No Accessibility permission required for modifier-only monitoring.
"""

import logging
import time

from AppKit import (
    NSEvent,
    NSEventMaskFlagsChanged,
)
from Foundation import NSNotificationCenter, NSTimer, NSUserDefaults
from PyObjCTools import AppHelper
import objc

from note_taker.errors import NoteTakerError
from note_taker.state import AppState

STOP_RECORDING_NOTIFICATION = "com.note-taker.stopRecording"

logger = logging.getLogger(__name__)

DOUBLE_TAP_INTERVAL = 0.4  # seconds

MODIFIER_MAP = {
    "option": 0x00080000,    # NSEventModifierFlagOption
    "command": 0x00100000,   # NSEventModifierFlagCommand
    "control": 0x00040000,   # NSEventModifierFlagControl
    "shift": 0x00020000,     # NSEventModifierFlagShift
}

ALL_MODIFIER_MASK = 0x001F0000  # Shift|Control|Option|Command|CapsLock


class HotkeyListener(objc.lookUpClass("NSObject")):
    """Listens for modifier key double-tap to control recording state.

    Uses NSEvent global and local monitors for NSEventMaskFlagsChanged.
    No Accessibility permission required for modifier-only monitoring.
    """

    def initWithStateManager_(self, state_manager):
        self = objc.super(HotkeyListener, self).init()
        if self is None:
            return None

        self._state_manager = state_manager
        self._global_monitor = None
        self._local_monitor = None

        # Double-tap detection state
        self._modifier_is_down = False
        self._last_release_time = 0.0
        self._tap_count = 0

        # Single-tap timer for delayed evaluation
        self._single_tap_timer = None

        # Read configured modifier from NSUserDefaults
        defaults = NSUserDefaults.standardUserDefaults()
        trigger_key = defaults.stringForKey_("triggerKey") or "option"
        if trigger_key not in MODIFIER_MAP:
            logger.warning("Unrecognized triggerKey %r — falling back to 'option'", trigger_key)
        self._modifier_mask = MODIFIER_MAP.get(trigger_key, MODIFIER_MAP["option"])

        return self

    def start(self):
        """Register global and local monitors for NSEventMaskFlagsChanged."""
        if self._global_monitor is not None or self._local_monitor is not None:
            logger.warning("HotkeyListener.start() called while already running — ignored")
            return

        # Reset tap-detection state so a stop()/start() cycle starts clean
        self._modifier_is_down = False
        self._last_release_time = 0.0
        self._tap_count = 0
        if self._single_tap_timer is not None:
            self._single_tap_timer.invalidate()
            self._single_tap_timer = None

        # Global monitor fires on a private GCD thread — dispatch to main thread
        def _global_handler(event):
            AppHelper.callAfter(self._handle_flags_changed, event)

        self._global_monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSEventMaskFlagsChanged, _global_handler
        )
        if self._global_monitor is None:
            logger.error("Failed to register global event monitor — hotkey will not work")

        # Local monitor fires on main thread; must return event to avoid swallowing it
        def _local_handler(event):
            self._handle_flags_changed(event)
            return event

        self._local_monitor = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            NSEventMaskFlagsChanged, _local_handler
        )
        if self._local_monitor is None:
            logger.error("Failed to register local event monitor — hotkey inactive when app is focused")

        logger.debug("HotkeyListener started")

    def stop(self):
        """Remove both global and local monitors and cancel any pending timer."""
        if self._single_tap_timer is not None:
            self._single_tap_timer.invalidate()
            self._single_tap_timer = None

        if self._global_monitor is not None:
            NSEvent.removeMonitor_(self._global_monitor)
            self._global_monitor = None

        if self._local_monitor is not None:
            NSEvent.removeMonitor_(self._local_monitor)
            self._local_monitor = None

        logger.debug("HotkeyListener stopped")

    def cleanup(self):
        """Clean up resources."""
        self.stop()

    def _handle_flags_changed(self, event):
        """NSEvent handler for flagsChanged events.

        Determines if the configured modifier went down or up,
        and counts clean releases as taps.
        """
        try:
            flags = event.modifierFlags()
        except Exception as e:
            logger.warning("Error reading modifier flags: %s", e)
            return
        modifier_pressed = bool(flags & self._modifier_mask)

        if modifier_pressed and not self._modifier_is_down:
            # Key went DOWN
            self._modifier_is_down = True
        elif not modifier_pressed and self._modifier_is_down:
            # Key went UP — potential tap
            self._modifier_is_down = False

            # Clean release: no other modifiers held
            if (flags & ALL_MODIFIER_MASK) == 0:
                self._on_modifier_release()

    def _on_modifier_release(self):
        """Process a clean modifier release — update tap count and dispatch."""
        now = time.monotonic()
        elapsed = now - self._last_release_time

        if elapsed < DOUBLE_TAP_INTERVAL:
            self._tap_count += 1
        else:
            self._tap_count = 1

        self._last_release_time = now

        if self._tap_count >= 2:
            # Double-tap detected — cancel any pending single-tap timer
            self._tap_count = 0
            if self._single_tap_timer is not None:
                self._single_tap_timer.invalidate()
                self._single_tap_timer = None
            self._on_double_tap()
        else:
            # First tap — schedule delayed single-tap evaluation
            if self._single_tap_timer is not None:
                self._single_tap_timer.invalidate()
            self._single_tap_timer = (
                NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                    DOUBLE_TAP_INTERVAL, self, "singleTapTimerFired:", None, False
                )
            )

    def singleTapTimerFired_(self, timer):
        """NSTimer callback — fire single-tap action if no second tap arrived."""
        self._single_tap_timer = None
        self._on_single_tap()

    def _on_double_tap(self):
        """Handle double-tap — only valid from IDLE state."""
        current = self._state_manager.current
        if current != AppState.IDLE:
            logger.debug("Double-tap ignored in state: %s", current.value)
            return

        try:
            self._state_manager.transition_to(AppState.RECORDING)
            logger.info("Double-tap: IDLE → RECORDING")
        except NoteTakerError as e:
            logger.warning("Double-tap transition failed: %s", e)

    def _on_single_tap(self):
        """Handle single-tap — only valid from RECORDING state.

        Posts a stopRecording notification instead of transitioning directly,
        so the recorder can save the WAV file and include audioPath in the
        TRANSCRIBING transition.
        """
        current = self._state_manager.current
        if current != AppState.RECORDING:
            logger.debug("Single-tap ignored in state: %s", current.value)
            return

        logger.info("Single-tap: requesting recording stop")
        NSNotificationCenter.defaultCenter().postNotificationName_object_userInfo_(
            STOP_RECORDING_NOTIFICATION, None, None
        )
