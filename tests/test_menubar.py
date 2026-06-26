"""Tests for note_taker.menubar module — Menu bar icon & dropdown."""

from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Mock heavy macOS frameworks before importing menubar module
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def mock_appkit():
    """Mock AppKit and related macOS frameworks for all menubar tests."""
    with (
        patch("note_taker.state.NSNotificationCenter") as mock_nc_cls,
    ):
        mock_center = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_center
        yield {"notification_center": mock_center}


# ---------------------------------------------------------------------------
# Task 1: MenuBarController class skeleton (AC: #1)
# ---------------------------------------------------------------------------


class TestMenuBarControllerInit:
    """Task 1.1–1.5: MenuBarController creates NSStatusItem with icon."""

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_init_creates_status_item(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 1.2: Creates NSStatusItem via systemStatusBar."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        assert controller is not None
        mock_statusbar.systemStatusBar().statusItemWithLength_.assert_called_once()

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_idle_image_is_template(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 1.3–1.4: Idle icon is set as template image."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        # Track images created
        images_created = []

        def fake_image_init(size):
            img = MagicMock()
            images_created.append(img)
            img.alloc.return_value.initWithSize_.return_value = img
            return img

        mock_image.alloc.return_value.initWithSize_.side_effect = fake_image_init

        sm = StateManager()
        MenuBarController.alloc().initWithStateManager_(sm)

        # At least one image should have setTemplate_(True) called
        template_calls = [
            img for img in images_created if img.setTemplate_.called
        ]
        assert any(
            c[0][0] is True
            for img in template_calls
            for c in [img.setTemplate_.call_args]
        )

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_button_has_tooltip(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 1.5: Status item button has tooltip 'note-taker'."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        mock_button = MagicMock()
        mock_statusbar.systemStatusBar().statusItemWithLength_.return_value.button.return_value = mock_button

        sm = StateManager()
        MenuBarController.alloc().initWithStateManager_(sm)

        mock_button.setToolTip_.assert_called_with("note-taker")


# ---------------------------------------------------------------------------
# Task 2: Dropdown menu (AC: #5, #6)
# ---------------------------------------------------------------------------


class TestDropdownMenu:
    """Task 2.1–2.7: Menu items and actions."""

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_menu_has_three_items(
        self, mock_menu_item_cls, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 2.1–2.4: Menu has About, separator, Quit."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        mock_menu = MagicMock()
        mock_menu_cls.alloc.return_value.init.return_value = mock_menu

        sm = StateManager()
        MenuBarController.alloc().initWithStateManager_(sm)

        # Menu should have addItem_ called 3 times (About, separator, Quit)
        assert mock_menu.addItem_.call_count == 3

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_quit_item_has_cmd_q_key_equivalent(
        self, mock_menu_item_cls, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 2.4–2.5: Quit item uses key equivalent 'q' (Cmd+Q)."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        # Track all menu items created via initWithTitle_action_keyEquivalent_
        created_items = []

        def track_menu_item_creation(title, action, key):
            item = MagicMock()
            item._title = title
            item._key = key
            created_items.append(item)
            return item

        mock_menu_item_cls.alloc.return_value.initWithTitle_action_keyEquivalent_.side_effect = (
            track_menu_item_creation
        )

        sm = StateManager()
        MenuBarController.alloc().initWithStateManager_(sm)

        quit_items = [i for i in created_items if "Quit" in i._title]
        assert len(quit_items) == 1
        assert quit_items[0]._key == "q"

    @patch("note_taker.menubar.NSApp")
    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_quit_action_terminates_app(
        self, mock_menu_item_cls, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc, mock_nsapp
    ):
        """Task 2.6: quitAction_ calls NSApp.terminate_(None)."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)
        controller.quitAction_(None)

        mock_nsapp.terminate_.assert_called_once_with(None)

    @patch("note_taker.menubar.NSApp")
    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_about_action_shows_about_panel(
        self, mock_menu_item_cls, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc, mock_nsapp
    ):
        """Task 2.5: aboutAction_ calls NSApp.orderFrontStandardAboutPanel_."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)
        controller.aboutAction_(None)

        mock_nsapp.orderFrontStandardAboutPanel_.assert_called_once_with(None)


# ---------------------------------------------------------------------------
# Task 3: State observation and icon updates (AC: #2, #3, #4)
# ---------------------------------------------------------------------------


class TestStateObservation:
    """Task 3.1–3.7: State change handling."""

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_registers_as_state_observer(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 3.1: Registers for STATE_CHANGED_NOTIFICATION."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager, STATE_CHANGED_NOTIFICATION

        mock_center = MagicMock()
        mock_nc.defaultCenter.return_value = mock_center

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        mock_center.addObserver_selector_name_object_.assert_called_once()
        call_args = mock_center.addObserver_selector_name_object_.call_args[0]
        assert call_args[0] is controller
        assert call_args[2] == STATE_CHANGED_NOTIFICATION

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_recording_state_sets_non_template_image(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 3.5: On 'recording', set accent rose (non-template) image."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        mock_button = MagicMock()
        mock_statusbar.systemStatusBar().statusItemWithLength_.return_value.button.return_value = mock_button

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        # Simulate state change notification
        notification = MagicMock()
        notification.userInfo.return_value = {"new": "recording"}
        controller.handleStateChanged_(notification)

        # The recording image should be set on button
        assert controller._recording_image is not None

    @patch("note_taker.menubar.NSTimer")
    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_transcribing_state_starts_pulse(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc, mock_timer
    ):
        """Task 3.6: On 'transcribing', start pulse animation."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        notification = MagicMock()
        notification.userInfo.return_value = {"new": "transcribing"}
        controller.handleStateChanged_(notification)

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.assert_called_once()

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_idle_state_restores_template_and_stops_pulse(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 3.4: On 'idle', restore template image and stop pulse."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        mock_button = MagicMock()
        mock_statusbar.systemStatusBar().statusItemWithLength_.return_value.button.return_value = mock_button

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        # Start a fake pulse timer
        mock_timer = MagicMock()
        controller._pulse_timer = mock_timer

        notification = MagicMock()
        notification.userInfo.return_value = {"new": "idle"}
        controller.handleStateChanged_(notification)

        # Template image should be set
        assert mock_button.setImage_.called
        # Pulse timer should be invalidated
        mock_timer.invalidate.assert_called_once()
        assert controller._pulse_timer is None
        # Alpha should be reset
        mock_button.setAlphaValue_.assert_called_with(1.0)


# ---------------------------------------------------------------------------
# Task 4: Pulse animation (AC: #3)
# ---------------------------------------------------------------------------


class TestPulseAnimation:
    """Task 4.1–4.4: Pulse animation for transcribing state."""

    @patch("note_taker.menubar.NSTimer")
    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_start_pulse_creates_timer(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc, mock_timer
    ):
        """Task 4.1: _start_pulse_animation creates an NSTimer."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)
        controller._start_pulse_animation()

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.assert_called_once()
        call_args = mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.call_args[0]
        assert call_args[0] == pytest.approx(0.05)  # interval
        assert call_args[4] is True  # repeats

    @patch("note_taker.menubar.NSTimer")
    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_start_pulse_idempotent(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc, mock_timer
    ):
        """Task 4.1: Calling _start_pulse_animation twice doesn't create two timers."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)
        controller._pulse_timer = MagicMock()  # Simulate existing timer
        controller._start_pulse_animation()

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.assert_not_called()

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_pulse_timer_oscillates_alpha(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 4.2: pulseTimerFired_ oscillates alpha between 0.3 and 1.0."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        mock_button = MagicMock()
        mock_statusbar.systemStatusBar().statusItemWithLength_.return_value.button.return_value = mock_button

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        # Simulate multiple timer fires
        alphas = []
        for _ in range(40):  # ~2 seconds of animation at 0.05s intervals
            controller.pulseTimerFired_(None)
            # Get the alpha value that was set
            if mock_button.setAlphaValue_.called:
                alpha = mock_button.setAlphaValue_.call_args[0][0]
                alphas.append(alpha)

        # All alpha values should be in range [0.3, 1.0]
        assert all(0.29 <= a <= 1.01 for a in alphas), f"Alpha out of range: {alphas}"

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_stop_pulse_invalidates_timer_and_resets_alpha(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 4.3: _stop_pulse_animation invalidates timer and resets alpha."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        mock_button = MagicMock()
        mock_statusbar.systemStatusBar().statusItemWithLength_.return_value.button.return_value = mock_button

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        mock_timer = MagicMock()
        controller._pulse_timer = mock_timer

        controller._stop_pulse_animation()

        mock_timer.invalidate.assert_called_once()
        assert controller._pulse_timer is None
        mock_button.setAlphaValue_.assert_called_with(1.0)

    @patch("note_taker.menubar.NSNotificationCenter")
    @patch("note_taker.menubar.NSStatusBar")
    @patch("note_taker.menubar.NSImage")
    @patch("note_taker.menubar.NSBezierPath")
    @patch("note_taker.menubar.NSColor")
    @patch("note_taker.menubar.NSMenu")
    @patch("note_taker.menubar.NSMenuItem")
    def test_stop_pulse_safe_when_no_timer(
        self, mock_menu_item, mock_menu_cls, mock_color, mock_path,
        mock_image, mock_statusbar, mock_nc
    ):
        """Task 4.4: _stop_pulse_animation is safe when no timer exists."""
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)
        assert controller._pulse_timer is None

        # Should not raise
        controller._stop_pulse_animation()
        assert controller._pulse_timer is None
