"""Tests for note_taker.hotkey module — Global hotkey listener."""

from unittest.mock import MagicMock, patch
import time

import pytest


# ---------------------------------------------------------------------------
# Mock heavy macOS frameworks before importing hotkey module
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def mock_appkit():
    """Mock AppKit and Foundation for all hotkey tests."""
    with patch("note_taker.state.NSNotificationCenter") as mock_nc_cls:
        mock_center = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_center
        yield {"notification_center": mock_center}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

OPTION_MASK = 0x00080000
ALL_MODIFIER_MASK = 0x001F0000


def make_event(flags):
    """Create a mock NSEvent with the given modifierFlags value."""
    event = MagicMock()
    event.modifierFlags.return_value = flags
    return event


def make_listener(state_manager, trigger_key="option"):
    """Create a HotkeyListener with mocked NSUserDefaults and NSEvent."""
    from note_taker.hotkey import HotkeyListener

    with (
        patch("note_taker.hotkey.NSUserDefaults") as mock_defaults_cls,
        patch("note_taker.hotkey.NSEvent"),
    ):
        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = trigger_key

        listener = HotkeyListener.alloc().initWithStateManager_(state_manager)

    return listener


# ---------------------------------------------------------------------------
# Task 1: HotkeyListener class structure
# ---------------------------------------------------------------------------


class TestHotkeyListenerInit:
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_init_stores_state_manager(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        assert listener._state_manager is sm

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_init_monitors_are_none(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        assert listener._global_monitor is None
        assert listener._local_monitor is None

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_init_double_tap_state_zeroed(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        assert listener._modifier_is_down is False
        assert listener._last_release_time == 0.0
        assert listener._tap_count == 0


# ---------------------------------------------------------------------------
# Task 2: Modifier key mask detection (AC: #5)
# ---------------------------------------------------------------------------


class TestModifierMaskConfiguration:
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_default_option_mask(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener, MODIFIER_MAP
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        assert listener._modifier_mask == MODIFIER_MAP["option"]
        assert listener._modifier_mask == 0x00080000

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_configurable_command_mask(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener, MODIFIER_MAP
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "command"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        assert listener._modifier_mask == MODIFIER_MAP["command"]
        assert listener._modifier_mask == 0x00100000

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_unknown_key_falls_back_to_option(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener, MODIFIER_MAP
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "capslock"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        assert listener._modifier_mask == MODIFIER_MAP["option"]

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_none_key_falls_back_to_option(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener, MODIFIER_MAP
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = None

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        assert listener._modifier_mask == MODIFIER_MAP["option"]


# ---------------------------------------------------------------------------
# Task 6/10: start() and stop() register and remove monitors (AC: #6)
# ---------------------------------------------------------------------------


class TestStartStop:
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_start_registers_global_and_local_monitors(
        self, mock_nsevent, mock_defaults_cls
    ):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        fake_global = object()
        fake_local = object()
        mock_nsevent.addGlobalMonitorForEventsMatchingMask_handler_.return_value = (
            fake_global
        )
        mock_nsevent.addLocalMonitorForEventsMatchingMask_handler_.return_value = (
            fake_local
        )

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener.start()

        mock_nsevent.addGlobalMonitorForEventsMatchingMask_handler_.assert_called_once()
        mock_nsevent.addLocalMonitorForEventsMatchingMask_handler_.assert_called_once()
        assert listener._global_monitor is fake_global
        assert listener._local_monitor is fake_local

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_stop_removes_both_monitors(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        fake_global = object()
        fake_local = object()
        mock_nsevent.addGlobalMonitorForEventsMatchingMask_handler_.return_value = (
            fake_global
        )
        mock_nsevent.addLocalMonitorForEventsMatchingMask_handler_.return_value = (
            fake_local
        )

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener.start()
        listener.stop()

        assert mock_nsevent.removeMonitor_.call_count == 2
        assert listener._global_monitor is None
        assert listener._local_monitor is None

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_stop_safe_when_not_started(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener.stop()  # Should not raise

        mock_nsevent.removeMonitor_.assert_not_called()

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_cleanup_calls_stop(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        fake_global = object()
        fake_local = object()
        mock_nsevent.addGlobalMonitorForEventsMatchingMask_handler_.return_value = (
            fake_global
        )
        mock_nsevent.addLocalMonitorForEventsMatchingMask_handler_.return_value = (
            fake_local
        )

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener.start()
        listener.cleanup()

        assert listener._global_monitor is None
        assert listener._local_monitor is None

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_local_handler_returns_event(self, mock_nsevent, mock_defaults_cls):
        """Local monitor handler must return the event to not swallow it."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        captured_local_handler = []

        def capture_local(mask, handler):
            captured_local_handler.append(handler)
            return object()

        mock_nsevent.addLocalMonitorForEventsMatchingMask_handler_.side_effect = (
            capture_local
        )
        mock_nsevent.addGlobalMonitorForEventsMatchingMask_handler_.return_value = (
            object()
        )

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener.start()

        assert len(captured_local_handler) == 1
        handler = captured_local_handler[0]

        # Call handler with a non-modifier event (nothing held down)
        fake_event = make_event(0)
        result = handler(fake_event)

        assert result is fake_event


# ---------------------------------------------------------------------------
# Task 2/3: Modifier key detection and double-tap logic
# ---------------------------------------------------------------------------


class TestHandleFlagsChanged:
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_modifier_down_sets_flag(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        listener._handle_flags_changed(make_event(OPTION_MASK))
        assert listener._modifier_is_down is True

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_modifier_release_clears_flag(self, mock_nsevent, mock_defaults_cls):
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._modifier_is_down = True

        with patch.object(listener, "_on_modifier_release"):
            listener._handle_flags_changed(make_event(0))

        assert listener._modifier_is_down is False

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_dirty_release_with_other_modifier_does_not_count(
        self, mock_nsevent, mock_defaults_cls
    ):
        """Clean release check: other modifiers still held → no tap."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._modifier_is_down = True

        with patch.object(listener, "_on_modifier_release") as mock_release:
            # Option released but Shift still held
            listener._handle_flags_changed(make_event(0x00020000))

        mock_release.assert_not_called()
        assert listener._tap_count == 0


# ---------------------------------------------------------------------------
# Task 3/4: Double-tap detection triggers IDLE→RECORDING (AC: #1)
# ---------------------------------------------------------------------------


class TestDoubleTapFromIdle:
    @patch("note_taker.hotkey.NSTimer")
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_double_tap_within_window_triggers_recording(
        self, mock_nsevent, mock_defaults_cls, mock_timer
    ):
        """AC #1: Double-tap within 400ms window triggers IDLE→RECORDING."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        # Simulate two clean option releases within 400ms
        t0 = time.monotonic()
        listener._last_release_time = t0 - 0.2  # First tap was 200ms ago
        listener._tap_count = 1

        # Cancel any pending timer mock
        mock_timer_instance = MagicMock()
        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.return_value = (
            mock_timer_instance
        )

        listener._on_modifier_release()

        assert sm.current == AppState.RECORDING

    @patch("note_taker.hotkey.NSTimer")
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_two_slow_taps_do_not_trigger_recording(
        self, mock_nsevent, mock_defaults_cls, mock_timer
    ):
        """AC #1: Taps >400ms apart should NOT trigger double-tap."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        # First tap (>400ms ago resets count to 1)
        listener._last_release_time = time.monotonic() - 0.5
        listener._tap_count = 0

        listener._on_modifier_release()  # count becomes 1

        assert sm.current == AppState.IDLE
        assert listener._tap_count == 1

    @patch("note_taker.hotkey.NSTimer")
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_double_tap_in_recording_is_ignored(
        self, mock_nsevent, mock_defaults_cls, mock_timer
    ):
        """AC #3: Double-tap in RECORDING state is ignored."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._last_release_time = time.monotonic() - 0.2
        listener._tap_count = 1

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.return_value = MagicMock()

        listener._on_modifier_release()  # second tap fires double-tap

        # Must remain RECORDING — double-tap does nothing from RECORDING
        assert sm.current == AppState.RECORDING

    @patch("note_taker.hotkey.NSTimer")
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_double_tap_in_transcribing_is_ignored(
        self, mock_nsevent, mock_defaults_cls, mock_timer
    ):
        """AC #3: Double-tap in TRANSCRIBING state is ignored."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)
        sm.transition_to(AppState.TRANSCRIBING)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._last_release_time = time.monotonic() - 0.2
        listener._tap_count = 1

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.return_value = MagicMock()

        listener._on_modifier_release()

        assert sm.current == AppState.TRANSCRIBING

    @patch("note_taker.hotkey.NSTimer")
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_double_tap_in_loading_is_ignored(
        self, mock_nsevent, mock_defaults_cls, mock_timer
    ):
        """AC #3: Double-tap in LOADING state is ignored."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()  # starts in LOADING

        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._last_release_time = time.monotonic() - 0.2
        listener._tap_count = 1

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.return_value = MagicMock()

        listener._on_modifier_release()

        assert sm.current == AppState.LOADING


# ---------------------------------------------------------------------------
# Task 5: Single-tap in RECORDING triggers TRANSCRIBING (AC: #2)
# ---------------------------------------------------------------------------


class TestSingleTapFromRecording:
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_single_tap_in_recording_posts_stop_notification(
        self, mock_nsevent, mock_defaults_cls
    ):
        """AC #2: Single tap in RECORDING posts stopRecording notification."""
        from note_taker.hotkey import HotkeyListener, STOP_RECORDING_NOTIFICATION
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        with patch("note_taker.hotkey.NSNotificationCenter") as mock_nc_cls:
            mock_center = MagicMock()
            mock_nc_cls.defaultCenter.return_value = mock_center
            listener._on_single_tap()
            mock_center.postNotificationName_object_userInfo_.assert_called_once_with(
                STOP_RECORDING_NOTIFICATION, None, None
            )

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_single_tap_in_idle_is_ignored(self, mock_nsevent, mock_defaults_cls):
        """AC #2: Single tap in IDLE is ignored (no transition)."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._on_single_tap()

        assert sm.current == AppState.IDLE

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_single_tap_in_transcribing_is_ignored(
        self, mock_nsevent, mock_defaults_cls
    ):
        """AC #2: Single tap in TRANSCRIBING is ignored."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)
        sm.transition_to(AppState.TRANSCRIBING)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._on_single_tap()

        assert sm.current == AppState.TRANSCRIBING

    @patch("note_taker.hotkey.NSTimer")
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_single_tap_timer_is_scheduled_on_first_tap(
        self, mock_nsevent, mock_defaults_cls, mock_timer
    ):
        """Task 5.3: NSTimer is scheduled for delayed single-tap evaluation."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        fake_timer = MagicMock()
        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.return_value = (
            fake_timer
        )

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        listener._last_release_time = time.monotonic() - 1.0  # fresh first tap
        listener._tap_count = 0

        listener._on_modifier_release()

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.assert_called_once()
        call_args = mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.call_args[0]
        assert call_args[4] is False  # non-repeating

    @patch("note_taker.hotkey.NSTimer")
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_double_tap_cancels_pending_single_tap_timer(
        self, mock_nsevent, mock_defaults_cls, mock_timer
    ):
        """Task 5.2: Second tap cancels pending single-tap timer."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        # Simulate a pending single-tap timer from first tap
        pending_timer = MagicMock()
        listener._single_tap_timer = pending_timer
        listener._last_release_time = time.monotonic() - 0.2
        listener._tap_count = 1  # already have one tap

        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.return_value = MagicMock()

        listener._on_modifier_release()  # Second tap triggers double-tap

        pending_timer.invalidate.assert_called_once()
        assert sm.current == AppState.RECORDING

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_single_tap_timer_fired_calls_on_single_tap(
        self, mock_nsevent, mock_defaults_cls
    ):
        """Task 5.3: singleTapTimerFired_ calls _on_single_tap."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)
        fake_timer = MagicMock()
        listener._single_tap_timer = fake_timer

        with patch("note_taker.hotkey.NSNotificationCenter") as mock_nc_cls:
            mock_center = MagicMock()
            mock_nc_cls.defaultCenter.return_value = mock_center
            listener.singleTapTimerFired_(fake_timer)

        assert listener._single_tap_timer is None
        # Single tap now posts stopRecording notification instead of transitioning
        assert sm.current == AppState.RECORDING  # state unchanged; recorder handles transition


# ---------------------------------------------------------------------------
# Task 4: Error handling — transition errors are caught, not raised
# ---------------------------------------------------------------------------


class TestErrorHandling:
    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_transition_error_in_double_tap_is_swallowed(
        self, mock_nsevent, mock_defaults_cls
    ):
        """Task 4.4: NoteTakerError from transition_to is caught and logged."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager
        from note_taker.errors import NoteTakerError

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        # Force a failing transition by putting state_manager in IDLE and
        # patching transition_to to raise
        with patch.object(
            sm,
            "transition_to",
            side_effect=NoteTakerError("forced", "test"),
        ):
            # Should not raise
            listener._on_double_tap()

    @patch("note_taker.hotkey.NSUserDefaults")
    @patch("note_taker.hotkey.NSEvent")
    def test_transition_error_in_single_tap_is_swallowed(
        self, mock_nsevent, mock_defaults_cls
    ):
        """Task 4.4: NoteTakerError from transition_to on single-tap is caught."""
        from note_taker.hotkey import HotkeyListener
        from note_taker.state import AppState, StateManager
        from note_taker.errors import NoteTakerError

        mock_defaults = MagicMock()
        mock_defaults_cls.standardUserDefaults.return_value = mock_defaults
        mock_defaults.stringForKey_.return_value = "option"

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)

        listener = HotkeyListener.alloc().initWithStateManager_(sm)

        with patch.object(
            sm,
            "transition_to",
            side_effect=NoteTakerError("forced", "test"),
        ):
            # Should not raise
            listener._on_single_tap()
