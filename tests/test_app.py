"""Tests for note_taker.app module — App lifecycle & permission management."""

from unittest.mock import MagicMock, patch, call
import threading

import pytest


# ---------------------------------------------------------------------------
# Mock heavy macOS frameworks before importing app module
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def mock_appkit():
    """Mock AppKit and related macOS frameworks for all tests."""
    with (
        patch("note_taker.state.NSNotificationCenter") as mock_nc_cls,
    ):
        mock_center = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_center
        yield {"notification_center": mock_center}


# ---------------------------------------------------------------------------
# Task 1: AppDelegate class structure and launch sequence
# ---------------------------------------------------------------------------


class TestAppDelegateStructure:
    """Task 1.1–1.3: NoteTakerAppDelegate class exists with proper setup."""

    def test_app_delegate_class_exists(self):
        from note_taker.app import NoteTakerAppDelegate
        assert NoteTakerAppDelegate is not None

    def test_app_delegate_has_launch_method(self):
        from note_taker.app import NoteTakerAppDelegate
        assert hasattr(NoteTakerAppDelegate, "applicationDidFinishLaunching_")

    def test_app_delegate_has_terminate_method(self):
        from note_taker.app import NoteTakerAppDelegate
        assert hasattr(NoteTakerAppDelegate, "applicationWillTerminate_")


class TestLaunchSequence:
    """Task 1.2, 1.4–1.8: applicationDidFinishLaunching_ orchestrates properly."""

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_launch_creates_state_manager_in_loading(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 1.4: StateManager starts in LOADING."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        assert delegate.state_manager is not None
        assert delegate.state_manager.current == AppState.LOADING

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_launch_sets_activation_policy(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 1.3: Sets accessory activation policy."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        mock_nsapp.sharedApplication().setActivationPolicy_.assert_called()

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_launch_registers_defaults(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 1.5: Calls _register_defaults."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        mock_defaults.standardUserDefaults().registerDefaults_.assert_called_once()

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_launch_starts_model_loading_when_accessible(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 1.7: If accessibility granted, starts model loading."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        # Should have started a background thread for model loading
        mock_threading.Thread.assert_called_once()
        mock_threading.Thread.return_value.start.assert_called_once()

    @patch("note_taker.app.NSWorkspace")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_launch_registers_sleep_wake_observers(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax, mock_workspace
    ):
        """Task 1.8: Registers for sleep/wake notifications."""
        from note_taker.app import NoteTakerAppDelegate

        mock_ws_nc = MagicMock()
        mock_workspace.sharedWorkspace().notificationCenter.return_value = mock_ws_nc

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        # Should register for both sleep and wake notifications
        assert mock_ws_nc.addObserver_selector_name_object_.call_count == 2


# ---------------------------------------------------------------------------
# Task 2: NSUserDefaults zero-config
# ---------------------------------------------------------------------------


class TestRegisterDefaults:
    """Task 2: Default settings registration."""

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_defaults_include_trigger_key(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 2.2: triggerKey defaults to 'option'."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        defaults_dict = mock_defaults.standardUserDefaults().registerDefaults_.call_args[0][0]
        assert defaults_dict["triggerKey"] == "option"

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_defaults_include_model_name(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 2.3: modelName defaults to 'small'."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        defaults_dict = mock_defaults.standardUserDefaults().registerDefaults_.call_args[0][0]
        assert defaults_dict["modelName"] == "small"


# ---------------------------------------------------------------------------
# Task 3: Accessibility permission check
# ---------------------------------------------------------------------------


class TestAccessibilityCheck:
    """Task 3: Permission gate for Accessibility."""

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_accessibility_granted_proceeds_to_model_loading(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 3.2: If AXIsProcessTrusted returns True, proceed immediately."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        # Model loading should have been started
        mock_threading.Thread.assert_called_once()

    @patch("note_taker.app.NSTimer")
    @patch("note_taker.app.HIServices")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=False)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_accessibility_not_granted_starts_polling(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax, mock_hi, mock_timer
    ):
        """Task 3.3–3.4: If not trusted, prompt and start polling timer."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        # Should NOT have started model loading yet
        mock_threading.Thread.assert_not_called()

        # Should have called AXIsProcessTrustedWithOptions to show prompt
        mock_hi.AXIsProcessTrustedWithOptions.assert_called_once()

        # Should have started a polling timer
        mock_timer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_.assert_called_once()

    @patch("note_taker.app.NSTimer")
    @patch("note_taker.app.HIServices")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=False)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_accessibility_timer_callback_checks_again(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax_initial, mock_hi, mock_timer
    ):
        """Task 3.5: Timer callback rechecks and invalidates when granted."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        # Now simulate timer firing with AX becoming trusted
        mock_timer_instance = MagicMock()
        with patch("note_taker.app.AXIsProcessTrusted", return_value=True):
            delegate.checkAccessibilityTimer_(mock_timer_instance)

        # Timer should be invalidated
        mock_timer_instance.invalidate.assert_called_once()

        # Model loading should now start
        mock_threading.Thread.assert_called_once()


# ---------------------------------------------------------------------------
# Task 4: Background Whisper model loading
# ---------------------------------------------------------------------------


class TestModelLoading:
    """Task 4: Background model loading and state transitions."""

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_model_loading_reads_model_name_from_defaults(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 4.1: Reads modelName from NSUserDefaults."""
        from note_taker.app import NoteTakerAppDelegate

        mock_defaults.standardUserDefaults().stringForKey_.return_value = "small"

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        mock_defaults.standardUserDefaults().stringForKey_.assert_called_with("modelName")

    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    @patch("note_taker.app.threading")
    def test_model_loading_uses_daemon_thread(
        self, mock_threading, mock_nsapp, mock_defaults, mock_ax
    ):
        """Task 4.2: Model loading thread is daemon."""
        from note_taker.app import NoteTakerAppDelegate

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.applicationDidFinishLaunching_(None)

        mock_threading.Thread.assert_called_once()
        call_kwargs = mock_threading.Thread.call_args
        assert call_kwargs[1].get("daemon") is True

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    def test_on_model_loaded_transitions_to_idle(
        self, mock_nsapp, mock_defaults, mock_ax, mock_app_helper
    ):
        """Task 4.5: _on_model_loaded transitions state to IDLE."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState

        delegate = NoteTakerAppDelegate.alloc().init()
        # Manually set up state_manager for isolated test
        from note_taker.state import StateManager
        delegate.state_manager = StateManager()

        mock_model = MagicMock()
        delegate._on_model_loaded(mock_model)

        assert delegate.state_manager.current == AppState.IDLE

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    def test_on_model_load_failed_transitions_to_error(
        self, mock_nsapp, mock_defaults, mock_ax, mock_app_helper
    ):
        """Task 4.6: _on_model_load_failed transitions to ERROR."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState, StateManager

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.state_manager = StateManager()

        delegate._on_model_load_failed("Model file not found")

        assert delegate.state_manager.current == AppState.ERROR


# ---------------------------------------------------------------------------
# Task 5: Sleep/wake handling
# ---------------------------------------------------------------------------


class TestSleepWakeHandling:
    """Task 5: System sleep/wake observers."""

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    def test_handle_wake_transitions_to_idle_from_recording(
        self, mock_nsapp, mock_defaults, mock_ax, mock_app_helper
    ):
        """Task 5.3: On wake, if not IDLE/LOADING, transition to IDLE."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState, StateManager

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.state_manager = StateManager()
        delegate.state_manager.transition_to(AppState.IDLE)
        delegate.state_manager.transition_to(AppState.RECORDING)

        delegate.handleSystemWake_(None)

        # RECORDING → ERROR (only valid path) → IDLE, or direct IDLE if allowed
        # Actually, state machine allows RECORDING → ERROR → IDLE
        # The wake handler should recover to IDLE
        assert delegate.state_manager.current == AppState.IDLE

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    def test_handle_wake_recovers_from_error_to_idle(
        self, mock_nsapp, mock_defaults, mock_ax, mock_app_helper
    ):
        """Task 5.3: On wake, if in ERROR, recover to IDLE without ERROR→ERROR loop."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState, StateManager

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.state_manager = StateManager()
        delegate.state_manager.transition_to(AppState.ERROR)

        delegate.handleSystemWake_(None)

        assert delegate.state_manager.current == AppState.IDLE

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    def test_handle_wake_no_op_when_idle(
        self, mock_nsapp, mock_defaults, mock_ax, mock_app_helper
    ):
        """Task 5.3: On wake, if already IDLE, no action needed."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState, StateManager

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.state_manager = StateManager()
        delegate.state_manager.transition_to(AppState.IDLE)

        delegate.handleSystemWake_(None)

        assert delegate.state_manager.current == AppState.IDLE

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    def test_handle_sleep_discards_recording(
        self, mock_nsapp, mock_defaults, mock_ax, mock_app_helper
    ):
        """Task 5.4: On sleep, if RECORDING, stop and discard."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState, StateManager

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.state_manager = StateManager()
        delegate.state_manager.transition_to(AppState.IDLE)
        delegate.state_manager.transition_to(AppState.RECORDING)

        delegate.handleSystemSleep_(None)

        # Should transition away from RECORDING
        assert delegate.state_manager.current != AppState.RECORDING

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AXIsProcessTrusted", return_value=True)
    @patch("note_taker.app.NSUserDefaults")
    @patch("note_taker.app.NSApplication")
    def test_handle_sleep_discards_transcribing(
        self, mock_nsapp, mock_defaults, mock_ax, mock_app_helper
    ):
        """Task 5.4: On sleep, if TRANSCRIBING, stop and discard."""
        from note_taker.app import NoteTakerAppDelegate
        from note_taker.state import AppState, StateManager

        delegate = NoteTakerAppDelegate.alloc().init()
        delegate.state_manager = StateManager()
        delegate.state_manager.transition_to(AppState.IDLE)
        delegate.state_manager.transition_to(AppState.RECORDING)
        delegate.state_manager.transition_to(AppState.TRANSCRIBING)

        delegate.handleSystemSleep_(None)

        assert delegate.state_manager.current == AppState.IDLE


# ---------------------------------------------------------------------------
# Task 6: Microphone permission check utility
# ---------------------------------------------------------------------------


class TestMicrophonePermission:
    """Task 6: Microphone permission check utility function."""

    def test_check_microphone_permission_exists(self):
        """Task 6.1: Function exists and is importable."""
        from note_taker.app import check_microphone_permission
        assert callable(check_microphone_permission)

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AVCaptureDevice")
    def test_microphone_authorized_calls_callback_true(self, mock_av, mock_helper):
        """Task 6.2: If authorized, callback(True) via callAfter."""
        from note_taker.app import check_microphone_permission

        mock_av.authorizationStatusForMediaType_.return_value = 3  # AVAuthorizationStatusAuthorized
        callback = MagicMock()

        check_microphone_permission(callback)

        mock_helper.callAfter.assert_called_once_with(callback, True)

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AVCaptureDevice")
    def test_microphone_denied_calls_callback_false(self, mock_av, mock_helper):
        """Task 6.4: If denied, callback(False) via callAfter."""
        from note_taker.app import check_microphone_permission

        mock_av.authorizationStatusForMediaType_.return_value = 2  # AVAuthorizationStatusDenied
        callback = MagicMock()

        check_microphone_permission(callback)

        mock_helper.callAfter.assert_called_once_with(callback, False)

    @patch("note_taker.app.AppHelper")
    @patch("note_taker.app.AVCaptureDevice")
    def test_microphone_not_determined_requests_access(self, mock_av, mock_helper):
        """Task 6.3: If not determined, request access."""
        from note_taker.app import check_microphone_permission

        mock_av.authorizationStatusForMediaType_.return_value = 0  # AVAuthorizationStatusNotDetermined

        callback = MagicMock()
        check_microphone_permission(callback)

        mock_av.requestAccessForMediaType_completionHandler_.assert_called_once()


# ---------------------------------------------------------------------------
# Task 7: __main__.py wiring
# ---------------------------------------------------------------------------


class TestMainModule:
    """Task 7: __main__.py NSApplication bootstrap."""

    def test_main_function_exists(self):
        from note_taker.__main__ import main
        assert callable(main)
