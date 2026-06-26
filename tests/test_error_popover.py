"""Tests for note_taker error popover — ErrorPopoverController and error tokens."""

import contextlib
from unittest.mock import MagicMock, patch

import pytest

from note_taker.state import AppState


# ---------------------------------------------------------------------------
# Task 1: Error popover tokens (AC: #1)
# ---------------------------------------------------------------------------


class TestErrorPopoverTokens:
    """Task 1.1–1.8: Error popover design tokens exist with correct values."""

    def test_error_popover_width(self):
        from note_taker.tokens import ERROR_POPOVER_WIDTH
        assert ERROR_POPOVER_WIDTH == 320.0

    def test_error_popover_padding(self):
        from note_taker.tokens import ERROR_POPOVER_PADDING
        assert ERROR_POPOVER_PADDING == 12.0

    def test_error_popover_corner_radius(self):
        from note_taker.tokens import ERROR_POPOVER_CORNER_RADIUS
        assert ERROR_POPOVER_CORNER_RADIUS == 8.0

    def test_error_popover_auto_dismiss_seconds(self):
        from note_taker.tokens import ERROR_POPOVER_AUTO_DISMISS_SECONDS
        assert ERROR_POPOVER_AUTO_DISMISS_SECONDS == 5.0

    def test_error_popover_bg(self):
        from note_taker.tokens import ERROR_POPOVER_BG
        assert ERROR_POPOVER_BG == (0.2, 0.1, 0.1, 0.95)

    def test_error_popover_text(self):
        from note_taker.tokens import ERROR_POPOVER_TEXT
        assert ERROR_POPOVER_TEXT == (1.0, 1.0, 1.0, 0.95)

    def test_error_popover_font_size(self):
        from note_taker.tokens import ERROR_POPOVER_FONT_SIZE
        assert ERROR_POPOVER_FONT_SIZE == 13.0

    def test_error_popover_fade_duration(self):
        from note_taker.tokens import ERROR_POPOVER_FADE_DURATION
        assert ERROR_POPOVER_FADE_DURATION == 0.2


# ---------------------------------------------------------------------------
# Shared fixture for Tasks 2–5: Mock macOS frameworks
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def mock_appkit():
    """Mock AppKit and Foundation frameworks for all error popover tests."""
    with patch("note_taker.state.NSNotificationCenter") as mock_nc_cls:
        mock_center = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_center
        yield {"notification_center": mock_center}


@contextlib.contextmanager
def _error_popover_context():
    """Context manager: yields (ErrorPopoverController, mocks) with patches active."""
    with (
        patch("note_taker.menubar.NSPopover") as mock_popover_cls,
        patch("note_taker.menubar.NSViewController") as mock_vc_cls,
        patch("note_taker.menubar.NSTextField") as mock_textfield_cls,
        patch("note_taker.menubar.NSBezierPath"),
        patch("note_taker.menubar.NSColor"),
        patch("note_taker.menubar.NSFont"),
        patch("note_taker.menubar.NSTimer") as mock_timer_cls,
        patch(
            "note_taker.menubar._ErrorPopoverContentView"
        ) as mock_content_view_cls,
    ):
        from note_taker.menubar import ErrorPopoverController
        from note_taker.state import AppState, StateManager

        mock_popover = MagicMock()
        mock_popover_cls.alloc.return_value.init.return_value = mock_popover

        mock_vc = MagicMock()
        mock_vc_cls.alloc.return_value.init.return_value = mock_vc

        mock_label = MagicMock()
        mock_label.frame.return_value.size = MagicMock(height=20.0)
        mock_textfield_cls.alloc.return_value.initWithFrame_.return_value = mock_label

        mock_content_view_cls.alloc.return_value.initWithFrame_.return_value = MagicMock()

        mock_status_item = MagicMock()
        mock_button = MagicMock()
        mock_status_item.button.return_value = mock_button

        sm = StateManager()
        sm.transition_to(AppState.IDLE)  # Get to IDLE first

        popover_ctrl = ErrorPopoverController.alloc().initWithStatusItem_stateManager_(
            mock_status_item, sm
        )

        yield popover_ctrl, {
            "state_manager": sm,
            "button": mock_button,
            "status_item": mock_status_item,
            "popover": mock_popover,
            "popover_cls": mock_popover_cls,
            "timer_cls": mock_timer_cls,
            "label": mock_label,
        }


@contextlib.contextmanager
def _menubar_controller_context():
    """Context manager: yields (MenuBarController, mocks) with patches active.

    ErrorPopoverController is fully mocked so we can assert on calls.
    """
    mock_error_popover = MagicMock()

    with (
        patch("note_taker.menubar.NSNotificationCenter"),
        patch("note_taker.menubar.NSStatusBar") as mock_statusbar,
        patch("note_taker.menubar.NSImage"),
        patch("note_taker.menubar.NSBezierPath"),
        patch("note_taker.menubar.NSColor"),
        patch("note_taker.menubar.NSMenu"),
        patch("note_taker.menubar.NSMenuItem"),
        patch("note_taker.menubar.NSTimer") as mock_timer_cls,
        patch(
            "note_taker.menubar.ErrorPopoverController"
        ) as mock_epc_cls,
    ):
        from note_taker.menubar import MenuBarController
        from note_taker.state import StateManager

        mock_button = MagicMock()
        mock_statusbar.systemStatusBar().statusItemWithLength_.return_value.button.return_value = mock_button

        mock_epc_cls.alloc.return_value.initWithStatusItem_stateManager_.return_value = (
            mock_error_popover
        )

        sm = StateManager()
        controller = MenuBarController.alloc().initWithStateManager_(sm)

        yield controller, {
            "state_manager": sm,
            "button": mock_button,
            "error_popover": mock_error_popover,
            "timer_cls": mock_timer_cls,
        }


# ---------------------------------------------------------------------------
# Task 2: ErrorPopoverController class (AC: #1, #2)
# ---------------------------------------------------------------------------


class TestErrorPopoverController:
    """Task 2.1–2.10: ErrorPopoverController creation and behavior."""

    def test_init_creates_popover(self):
        """Task 2.1–2.3: Init creates an NSPopover instance."""
        with _error_popover_context() as (popover_ctrl, mocks):
            assert popover_ctrl is not None
            assert popover_ctrl._popover is not None

    def test_show_error_sets_text_format(self):
        """Task 2.6: showError_action_ sets text to '{message} — {action}' format."""
        with _error_popover_context() as (popover_ctrl, mocks):
            popover_ctrl.showError_action_("Mic unavailable", "Check Settings")
            popover_ctrl._label.setStringValue_.assert_called_with(
                "Mic unavailable — Check Settings"
            )

    def test_show_error_starts_dismiss_timer(self):
        """Task 2.7: showError_action_ starts an auto-dismiss timer with correct interval."""
        with _error_popover_context() as (popover_ctrl, mocks):
            from note_taker.tokens import ERROR_POPOVER_AUTO_DISMISS_SECONDS

            popover_ctrl.showError_action_("Error", "Try again")
            mocks["timer_cls"].scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.assert_called_once()
            call_args = mocks["timer_cls"].scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.call_args
            assert call_args[0][0] == ERROR_POPOVER_AUTO_DISMISS_SECONDS

    def test_dismiss_timer_fired_closes_popover(self):
        """Task 2.8: dismissTimerFired_ closes the popover and invalidates timer."""
        with _error_popover_context() as (popover_ctrl, mocks):
            popover_ctrl._popover.isShown.return_value = True
            popover_ctrl._dismiss_timer = MagicMock()
            popover_ctrl.dismissTimerFired_(None)
            popover_ctrl._popover.close.assert_called_once()

    def test_dismiss_popover_is_idempotent(self):
        """Task 2.9: dismissPopover is safe to call when popover is not showing."""
        with _error_popover_context() as (popover_ctrl, mocks):
            popover_ctrl._dismiss_timer = None
            popover_ctrl._popover.isShown.return_value = False
            # Should not raise
            popover_ctrl.dismissPopover()

    def test_cleanup_releases_refs(self):
        """cleanup() closes popover, cancels timer, and nulls Cocoa refs."""
        with _error_popover_context() as (popover_ctrl, mocks):
            mock_timer = MagicMock()
            popover_ctrl._dismiss_timer = mock_timer
            popover_ctrl._popover.isShown.return_value = True

            popover_ctrl.cleanup()

            mock_timer.invalidate.assert_called_once()
            assert popover_ctrl._popover is None
            assert popover_ctrl._status_item is None
            assert popover_ctrl._state_manager is None

    def test_dismiss_timer_fired_handles_invalid_transition(self):
        """dismissTimerFired_ does not raise if transition to IDLE is invalid."""
        from note_taker.errors import NoteTakerError
        with _error_popover_context() as (popover_ctrl, mocks):
            sm = mocks["state_manager"]
            # IDLE state — ERROR→IDLE transition would be invalid from non-ERROR
            assert sm.current == AppState.IDLE

            popover_ctrl._popover.isShown.return_value = False
            # Should not raise even though state is not ERROR
            popover_ctrl.dismissTimerFired_(None)

    def test_show_error_while_showing_restarts_timer(self):
        """Task 2.10: If new error while showing, text updates and timer restarts."""
        with _error_popover_context() as (popover_ctrl, mocks):
            old_timer = MagicMock()
            popover_ctrl._dismiss_timer = old_timer
            popover_ctrl._popover.isShown.return_value = True

            popover_ctrl.showError_action_("New error", "New action")

            old_timer.invalidate.assert_called_once()
            popover_ctrl._label.setStringValue_.assert_called_with("New error — New action")


# ---------------------------------------------------------------------------
# Task 3: Wire ErrorPopoverController into MenuBarController (AC: #1, #3)
# ---------------------------------------------------------------------------


class TestMenuBarErrorWiring:
    """Task 3.1–3.4: MenuBarController creates and drives error popover."""

    def test_menubar_creates_error_popover(self):
        """Task 3.1: MenuBarController creates ErrorPopoverController in init."""
        with _menubar_controller_context() as (controller, mocks):
            assert controller._error_popover is not None

    def test_error_state_shows_popover_with_message(self):
        """Task 3.2: handleStateChanged_ with 'error' triggers popover."""
        with _menubar_controller_context() as (controller, mocks):
            notification = MagicMock()
            notification.userInfo.return_value = {
                "new": "error",
                "message": "Mic unavailable",
                "action": "Check System Settings",
            }
            controller.handleStateChanged_(notification)
            controller._error_popover.showError_action_.assert_called_with(
                "Mic unavailable", "Check System Settings"
            )

    def test_error_state_uses_fallback_text(self):
        """Task 3.3: handleStateChanged_ uses fallback when no message/action."""
        with _menubar_controller_context() as (controller, mocks):
            notification = MagicMock()
            notification.userInfo.return_value = {"new": "error"}
            controller.handleStateChanged_(notification)
            controller._error_popover.showError_action_.assert_called_with(
                "An error occurred", "Try again"
            )

    def test_error_state_logs_error(self):
        """Task 3.4: handleStateChanged_ logs the error."""
        with _menubar_controller_context() as (controller, mocks):
            notification = MagicMock()
            notification.userInfo.return_value = {
                "new": "error",
                "message": "Test msg",
                "action": "Test act",
            }
            with patch("note_taker.menubar.logger") as mock_logger:
                controller.handleStateChanged_(notification)
                mock_logger.error.assert_called_with("Error: %s — %s", "Test msg", "Test act")


# ---------------------------------------------------------------------------
# Task 4: Auto-recovery from ERROR to IDLE (AC: #2, #4)
# ---------------------------------------------------------------------------


class TestAutoRecovery:
    """Task 4.1–4.4: Auto-recovery from ERROR state to IDLE."""

    def test_dismiss_timer_transitions_to_idle(self):
        """Task 4.1: dismissTimerFired_ transitions state ERROR → IDLE."""
        with _error_popover_context() as (popover_ctrl, mocks):
            sm = mocks["state_manager"]
            sm.transition_to(AppState.ERROR, data={"message": "x", "action": "y"})
            assert sm.current == AppState.ERROR

            popover_ctrl._popover.isShown.return_value = True
            popover_ctrl.dismissTimerFired_(None)

            assert sm.current == AppState.IDLE

    def test_dismiss_timer_guards_state(self):
        """Task 4.3: Only transition to IDLE if current state is ERROR."""
        with _error_popover_context() as (popover_ctrl, mocks):
            sm = mocks["state_manager"]
            # State is IDLE (not ERROR) — should NOT attempt transition
            assert sm.current == AppState.IDLE

            popover_ctrl._popover.isShown.return_value = False
            popover_ctrl.dismissTimerFired_(None)

            # Should still be IDLE — no error raised
            assert sm.current == AppState.IDLE


# ---------------------------------------------------------------------------
# Task 5: Edge cases (AC: #1, #2, #4)
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Task 5.1–5.6: Error popover edge cases."""

    def test_non_error_state_dismisses_popover(self):
        """Task 5.4: handleStateChanged_ with non-error state dismisses popover."""
        with _menubar_controller_context() as (controller, mocks):
            notification = MagicMock()
            notification.userInfo.return_value = {"new": "idle"}
            controller.handleStateChanged_(notification)
            controller._error_popover.dismissPopover.assert_called()

    def test_cleanup_calls_error_popover_cleanup(self):
        """Task 5.5: cleanup() calls error popover cleanup to release refs."""
        with _menubar_controller_context() as (controller, mocks):
            controller.cleanup()
            controller._error_popover.cleanup.assert_called()

    def test_popover_dismisses_on_state_transition_from_error(self):
        """Task 5.3: Popover dismisses when transitioning away from error."""
        with _menubar_controller_context() as (controller, mocks):
            # First go to error
            err_notif = MagicMock()
            err_notif.userInfo.return_value = {"new": "error", "message": "X", "action": "Y"}
            controller.handleStateChanged_(err_notif)

            # Then transition to idle
            idle_notif = MagicMock()
            idle_notif.userInfo.return_value = {"new": "idle"}
            controller.handleStateChanged_(idle_notif)

            controller._error_popover.dismissPopover.assert_called()
