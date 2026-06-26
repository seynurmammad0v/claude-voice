"""Menu bar icon and dropdown for Note Taker.

Displays an NSStatusItem with a waveform icon that changes appearance
based on application state. Provides About and Quit menu items.
"""

import logging
import math

from AppKit import (
    NSApp,
    NSBezierPath,
    NSColor,
    NSFont,
    NSImage,
    NSLineBreakByWordWrapping,
    NSMenu,
    NSMenuItem,
    NSObject,
    NSPopover,
    NSPopoverBehaviorTransient,
    NSSquareStatusItemLength,
    NSStatusBar,
    NSTextField,
    NSView,
    NSViewController,
)
from Foundation import NSMakeRect, NSMakeSize, NSNotificationCenter, NSTimer
import objc

from note_taker.errors import NoteTakerError
from note_taker.state import AppState, STATE_CHANGED_NOTIFICATION
from note_taker.tokens import (
    ERROR_POPOVER_AUTO_DISMISS_SECONDS,
    ERROR_POPOVER_BG,
    ERROR_POPOVER_CORNER_RADIUS,
    ERROR_POPOVER_FONT_SIZE,
    ERROR_POPOVER_PADDING,
    ERROR_POPOVER_TEXT,
    ERROR_POPOVER_WIDTH,
    ICON_RECORDING,
    MENU_ICON_BAR_GAP,
    MENU_ICON_BAR_HEIGHTS,
    MENU_ICON_BAR_WIDTH,
    MENU_ICON_PULSE_DURATION,
    MENU_ICON_SIZE,
)

logger = logging.getLogger(__name__)

# NSMakeRect and NSMakeSize as tuples (PyObjC accepts tuples)
_ICON_SIZE = (MENU_ICON_SIZE, MENU_ICON_SIZE)


class _ErrorPopoverContentView(NSView):
    """Custom view that draws the popover background color."""

    def drawRect_(self, rect):
        r, g, b, a = ERROR_POPOVER_BG
        NSColor.colorWithRed_green_blue_alpha_(r, g, b, a).setFill()
        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            rect, ERROR_POPOVER_CORNER_RADIUS, ERROR_POPOVER_CORNER_RADIUS
        )
        path.fill()


class ErrorPopoverController(NSObject):
    """Manages the auto-dismissing error popover anchored to the menu bar icon."""

    def initWithStatusItem_stateManager_(self, status_item, state_manager):
        self = objc.super(ErrorPopoverController, self).init()
        if self is None:
            return None

        self._status_item = status_item
        self._state_manager = state_manager
        self._dismiss_timer = None

        # Create popover
        self._popover = NSPopover.alloc().init()
        self._popover.setBehavior_(NSPopoverBehaviorTransient)

        # Create content: container view with background + label
        self._label = self._create_label()
        container = _ErrorPopoverContentView.alloc().initWithFrame_(
            NSMakeRect(0, 0, ERROR_POPOVER_WIDTH, 40)
        )
        self._label.setFrameOrigin_((ERROR_POPOVER_PADDING, ERROR_POPOVER_PADDING))
        container.addSubview_(self._label)

        self._vc = NSViewController.alloc().init()
        self._vc.setView_(container)
        self._popover.setContentViewController_(self._vc)

        return self

    def _create_label(self):
        """Create a styled label for error text."""
        label = NSTextField.alloc().initWithFrame_(
            NSMakeRect(0, 0, ERROR_POPOVER_WIDTH - ERROR_POPOVER_PADDING * 2, 40)
        )
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(False)
        label.setLineBreakMode_(NSLineBreakByWordWrapping)
        label.setPreferredMaxLayoutWidth_(ERROR_POPOVER_WIDTH - ERROR_POPOVER_PADDING * 2)
        label.setFont_(NSFont.systemFontOfSize_(ERROR_POPOVER_FONT_SIZE))
        label.setTextColor_(NSColor.colorWithRed_green_blue_alpha_(*ERROR_POPOVER_TEXT))
        return label

    def showError_action_(self, message, action):
        """Show the error popover with formatted message below the status item."""
        self._label.setStringValue_(f"{message} — {action}")
        self._label.sizeToFit()

        label_size = self._label.frame().size
        content_width = ERROR_POPOVER_WIDTH
        content_height = label_size.height + ERROR_POPOVER_PADDING * 2
        self._popover.setContentSize_(NSMakeSize(content_width, content_height))

        button = self._status_item.button()
        if button:
            self._popover.showRelativeToRect_ofView_preferredEdge_(
                button.bounds(), button, 1  # NSMinYEdge = 1
            )
            self._start_dismiss_timer()

    def _start_dismiss_timer(self):
        """Start or restart the auto-dismiss timer."""
        if self._dismiss_timer is not None:
            self._dismiss_timer.invalidate()
        self._dismiss_timer = (
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                ERROR_POPOVER_AUTO_DISMISS_SECONDS,
                self,
                "dismissTimerFired:",
                None,
                False,
            )
        )

    def dismissTimerFired_(self, timer):
        """Auto-dismiss the popover and recover to IDLE."""
        self._dismiss_timer = None
        if self._popover.isShown():
            self._popover.close()
        if self._state_manager.current == AppState.ERROR:
            try:
                self._state_manager.transition_to(AppState.IDLE)
            except NoteTakerError:
                logger.warning("Auto-recovery from ERROR to IDLE failed")

    def dismissPopover(self):
        """Manually dismiss the popover and cancel any pending timer."""
        if self._dismiss_timer is not None:
            self._dismiss_timer.invalidate()
            self._dismiss_timer = None
        if self._popover.isShown():
            self._popover.close()

    def cleanup(self):
        """Release Cocoa references: cancel timer, close popover."""
        self.dismissPopover()
        self._popover = None
        self._status_item = None
        self._state_manager = None


class MenuBarController(NSObject):
    """Manages the menu bar status item, icon states, and dropdown menu."""

    def initWithStateManager_(self, state_manager):
        self = objc.super(MenuBarController, self).init()
        if self is None:
            return None

        self._state_manager = state_manager
        self._pulse_timer = None
        self._pulse_phase = 0.0

        # Task 1.2: Create status item
        self._status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(
            NSSquareStatusItemLength
        )

        # Task 1.3–1.4: Create icons
        self._idle_image = self._create_icon(template=True)
        self._recording_image = self._create_icon(template=False)
        button = self._status_item.button()
        button.setImage_(self._idle_image)

        # Task 1.5: Tooltip for accessibility
        button.setToolTip_("note-taker")

        # Task 2: Create dropdown menu
        self._setup_menu()

        # Error popover (for error notifications)
        self._error_popover = ErrorPopoverController.alloc().initWithStatusItem_stateManager_(
            self._status_item, state_manager
        )

        # Task 3.1: Observe state changes
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self, "handleStateChanged:", STATE_CHANGED_NOTIFICATION, None
        )

        logger.debug("MenuBarController initialized")
        return self

    # ------------------------------------------------------------------
    # Icon drawing
    # ------------------------------------------------------------------

    def _create_icon(self, template=True):
        """Create 18x18 menu bar icon with 3 waveform bars."""
        size = _ICON_SIZE
        image = NSImage.alloc().initWithSize_(size)
        image.lockFocus()
        try:
            if template:
                NSColor.blackColor().setFill()
            else:
                r, g, b, a = ICON_RECORDING
                NSColor.colorWithRed_green_blue_alpha_(r, g, b, a).setFill()

            # Draw 3 rounded vertical bars centered in the 18x18 area
            bar_width = MENU_ICON_BAR_WIDTH
            bar_gap = MENU_ICON_BAR_GAP
            bar_heights = MENU_ICON_BAR_HEIGHTS
            total_width = len(bar_heights) * bar_width + (len(bar_heights) - 1) * bar_gap
            start_x = (MENU_ICON_SIZE - total_width) / 2.0

            for i, h in enumerate(bar_heights):
                x = start_x + i * (bar_width + bar_gap)
                y = (MENU_ICON_SIZE - h) / 2.0
                rect = (x, y), (bar_width, h)
                path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    rect, bar_width / 2.0, bar_width / 2.0
                )
                path.fill()
        finally:
            image.unlockFocus()
        image.setTemplate_(template)
        return image

    # ------------------------------------------------------------------
    # Menu construction
    # ------------------------------------------------------------------

    def _setup_menu(self):
        """Create the dropdown menu with About and Quit items."""
        menu = NSMenu.alloc().init()

        about_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "About note-taker", "aboutAction:", ""
        )
        about_item.setTarget_(self)
        menu.addItem_(about_item)

        menu.addItem_(NSMenuItem.separatorItem())

        quit_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "Quit note-taker", "quitAction:", "q"
        )
        quit_item.setTarget_(self)
        menu.addItem_(quit_item)

        self._status_item.setMenu_(menu)

    # ------------------------------------------------------------------
    # Menu actions (PyObjC selectors)
    # ------------------------------------------------------------------

    def aboutAction_(self, sender):
        """Show the standard About panel."""
        NSApp.activateIgnoringOtherApps_(True)
        NSApp.orderFrontStandardAboutPanel_(None)

    def quitAction_(self, sender):
        """Terminate the application."""
        NSApp.terminate_(None)

    # ------------------------------------------------------------------
    # State observation
    # ------------------------------------------------------------------

    def handleStateChanged_(self, notification):
        """Respond to state changes by updating icon appearance."""
        user_info = notification.userInfo()
        if user_info is None:
            return
        new_state_str = user_info.get("new")
        if new_state_str is None:
            return

        try:
            new_state = AppState(new_state_str)
        except ValueError:
            logger.warning("Unrecognized state: %s", new_state_str)
            return

        # Dismiss error popover on any non-error state transition
        if new_state != AppState.ERROR:
            self._error_popover.dismissPopover()

        button = self._status_item.button()

        if new_state in (AppState.IDLE, AppState.LOADING):
            button.setImage_(self._idle_image)
            self._stop_pulse_animation()
        elif new_state == AppState.RECORDING:
            button.setImage_(self._recording_image)
            self._stop_pulse_animation()
        elif new_state == AppState.TRANSCRIBING:
            button.setImage_(self._recording_image)
            self._start_pulse_animation()
        elif new_state == AppState.ERROR:
            button.setImage_(self._idle_image)
            self._stop_pulse_animation()
            # Show error popover with message and action
            message = user_info.get("message", "An error occurred")
            action = user_info.get("action", "Try again")
            logger.error("Error: %s — %s", message, action)
            self._error_popover.showError_action_(message, action)

    # ------------------------------------------------------------------
    # Pulse animation
    # ------------------------------------------------------------------

    def _start_pulse_animation(self):
        """Start pulsing the menu bar icon alpha for transcribing state."""
        if self._pulse_timer is not None:
            return
        self._pulse_phase = 0.0
        self._pulse_timer = (
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                0.05, self, "pulseTimerFired:", None, True
            )
        )

    def pulseTimerFired_(self, timer):
        """Timer callback — oscillate alpha between 0.3 and 1.0."""
        self._pulse_phase += 0.05 / MENU_ICON_PULSE_DURATION
        if self._pulse_phase > 1.0:
            self._pulse_phase -= 1.0
        alpha = 0.65 + 0.35 * math.sin(self._pulse_phase * 2 * math.pi)
        self._status_item.button().setAlphaValue_(alpha)

    def _stop_pulse_animation(self):
        """Stop pulsing and reset alpha to 1.0."""
        if self._pulse_timer is not None:
            self._pulse_timer.invalidate()
            self._pulse_timer = None
        self._status_item.button().setAlphaValue_(1.0)

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def cleanup(self):
        """Remove notification observer, stop animations, and dismiss error popover."""
        NSNotificationCenter.defaultCenter().removeObserver_name_object_(
            self, STATE_CHANGED_NOTIFICATION, None
        )
        self._stop_pulse_animation()
        self._error_popover.cleanup()
        NSStatusBar.systemStatusBar().removeStatusItem_(self._status_item)
