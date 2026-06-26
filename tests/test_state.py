"""Tests for note_taker.state module."""

import threading
from unittest.mock import MagicMock, patch

import pytest

from note_taker.errors import NoteTakerError
from note_taker.state import AppState, StateManager


class TestAppState:
    def test_has_five_states(self):
        states = list(AppState)
        assert len(states) == 5

    def test_state_values(self):
        assert AppState.LOADING.value == "loading"
        assert AppState.IDLE.value == "idle"
        assert AppState.RECORDING.value == "recording"
        assert AppState.TRANSCRIBING.value == "transcribing"
        assert AppState.ERROR.value == "error"


class TestStateManagerInit:
    def test_initial_state_is_loading(self, state_manager):
        assert state_manager.current == AppState.LOADING

    def test_current_is_readonly(self, state_manager):
        with pytest.raises(AttributeError):
            state_manager.current = AppState.IDLE


class TestValidTransitions:
    def test_loading_to_idle(self, state_manager):
        state_manager.transition_to(AppState.IDLE)
        assert state_manager.current == AppState.IDLE

    def test_idle_to_recording(self, idle_state_manager):
        idle_state_manager.transition_to(AppState.RECORDING)
        assert idle_state_manager.current == AppState.RECORDING

    def test_recording_to_transcribing(self, idle_state_manager):
        idle_state_manager.transition_to(AppState.RECORDING)
        idle_state_manager.transition_to(AppState.TRANSCRIBING)
        assert idle_state_manager.current == AppState.TRANSCRIBING

    def test_transcribing_to_idle(self, idle_state_manager):
        idle_state_manager.transition_to(AppState.RECORDING)
        idle_state_manager.transition_to(AppState.TRANSCRIBING)
        idle_state_manager.transition_to(AppState.IDLE)
        assert idle_state_manager.current == AppState.IDLE

    def test_any_to_error(self, mock_notification_center):
        non_error_states = [s for s in AppState if s != AppState.ERROR]
        for start_state in non_error_states:
            sm = StateManager()
            # Navigate to the start state
            if start_state == AppState.LOADING:
                pass
            elif start_state == AppState.IDLE:
                sm.transition_to(AppState.IDLE)
            elif start_state == AppState.RECORDING:
                sm.transition_to(AppState.IDLE)
                sm.transition_to(AppState.RECORDING)
            elif start_state == AppState.TRANSCRIBING:
                sm.transition_to(AppState.IDLE)
                sm.transition_to(AppState.RECORDING)
                sm.transition_to(AppState.TRANSCRIBING)

            sm.transition_to(AppState.ERROR)
            assert sm.current == AppState.ERROR, f"Failed from {start_state}"

    def test_error_to_error_raises(self, state_manager):
        """ERROR→ERROR self-loop is not allowed — prevents notification spam."""
        state_manager.transition_to(AppState.ERROR)
        with pytest.raises(NoteTakerError):
            state_manager.transition_to(AppState.ERROR)
        assert state_manager.current == AppState.ERROR

    def test_error_to_idle(self, state_manager):
        state_manager.transition_to(AppState.ERROR)
        state_manager.transition_to(AppState.IDLE)
        assert state_manager.current == AppState.IDLE


class TestInvalidTransitions:
    def test_loading_to_recording_raises(self, state_manager):
        with pytest.raises(NoteTakerError):
            state_manager.transition_to(AppState.RECORDING)
        assert state_manager.current == AppState.LOADING  # state unchanged

    def test_idle_to_transcribing_raises(self, idle_state_manager):
        with pytest.raises(NoteTakerError):
            idle_state_manager.transition_to(AppState.TRANSCRIBING)
        assert idle_state_manager.current == AppState.IDLE

    def test_recording_to_idle_allowed(self, idle_state_manager):
        """RECORDING→IDLE is valid for no-speech detection (silent return)."""
        idle_state_manager.transition_to(AppState.RECORDING)
        idle_state_manager.transition_to(AppState.IDLE)
        assert idle_state_manager.current == AppState.IDLE

    def test_loading_to_loading_raises(self, state_manager):
        with pytest.raises(NoteTakerError):
            state_manager.transition_to(AppState.LOADING)

    def test_error_to_recording_raises(self, state_manager):
        state_manager.transition_to(AppState.ERROR)
        with pytest.raises(NoteTakerError):
            state_manager.transition_to(AppState.RECORDING)
        assert state_manager.current == AppState.ERROR


class TestTransitionData:
    def test_transition_with_data(self, idle_state_manager):
        idle_state_manager.transition_to(AppState.RECORDING)
        # Should not raise — data dict is optional
        idle_state_manager.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/audio.wav"})
        assert idle_state_manager.current == AppState.TRANSCRIBING

    def test_transition_without_data(self, state_manager):
        state_manager.transition_to(AppState.IDLE)
        assert state_manager.current == AppState.IDLE

    @patch("note_taker.state.NSNotificationCenter")
    def test_reserved_keys_in_data_raises(self, mock_center_cls):
        mock_center = MagicMock()
        mock_center_cls.defaultCenter.return_value = mock_center

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        with pytest.raises(NoteTakerError, match="Reserved userInfo keys"):
            sm.transition_to(AppState.RECORDING, data={"old": "hacked"})
        # Validation happens before state mutation — state must remain IDLE
        assert sm.current == AppState.IDLE

    @patch("note_taker.state.NSNotificationCenter")
    def test_reserved_key_new_in_data_raises(self, mock_center_cls):
        mock_center = MagicMock()
        mock_center_cls.defaultCenter.return_value = mock_center

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        with pytest.raises(NoteTakerError, match="Reserved userInfo keys"):
            sm.transition_to(AppState.RECORDING, data={"new": "fake"})


class TestNotificationPosting:
    @patch("note_taker.state.NSNotificationCenter")
    def test_posts_notification_on_transition(self, mock_center_cls):
        mock_center = MagicMock()
        mock_center_cls.defaultCenter.return_value = mock_center

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        mock_center.postNotificationName_object_userInfo_.assert_called_once_with(
            "com.note-taker.stateChanged",
            None,
            {"old": "loading", "new": "idle"},
        )

    @patch("note_taker.state.NSNotificationCenter")
    def test_notification_includes_data(self, mock_center_cls):
        mock_center = MagicMock()
        mock_center_cls.defaultCenter.return_value = mock_center

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        mock_center.reset_mock()

        sm.transition_to(AppState.RECORDING)
        mock_center.reset_mock()

        sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})
        mock_center.postNotificationName_object_userInfo_.assert_called_once_with(
            "com.note-taker.stateChanged",
            None,
            {"old": "recording", "new": "transcribing", "audioPath": "/tmp/test.wav"},
        )

    @patch("note_taker.state.NSNotificationCenter")
    def test_no_notification_on_invalid_transition(self, mock_center_cls):
        mock_center = MagicMock()
        mock_center_cls.defaultCenter.return_value = mock_center

        sm = StateManager()
        mock_center.reset_mock()

        with pytest.raises(NoteTakerError):
            sm.transition_to(AppState.RECORDING)

        mock_center.postNotificationName_object_userInfo_.assert_not_called()


class TestThreadSafety:
    @patch("note_taker.state.NSNotificationCenter")
    def test_concurrent_transitions(self, mock_center_cls):
        mock_center = MagicMock()
        mock_center_cls.defaultCenter.return_value = mock_center

        sm = StateManager()
        sm.transition_to(AppState.IDLE)

        errors = []
        results = []

        def try_transition(target):
            try:
                sm.transition_to(target)
                results.append(target)
            except NoteTakerError:
                errors.append(target)

        # From IDLE, only RECORDING and ERROR are valid.
        # Launch multiple threads trying different transitions.
        threads = []
        for _ in range(10):
            t = threading.Thread(target=try_transition, args=(AppState.RECORDING,))
            threads.append(t)
        for _ in range(10):
            t = threading.Thread(target=try_transition, args=(AppState.ERROR,))
            threads.append(t)

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Exactly one should have succeeded to RECORDING (the first),
        # then others may get ERROR or fail. The important thing:
        # state should be consistent (one of the valid states, not corrupted).
        # From IDLE, only RECORDING and ERROR are reachable targets
        assert sm.current in (AppState.RECORDING, AppState.ERROR)

    @patch("note_taker.state.NSNotificationCenter")
    def test_notification_atomic_with_state_change(self, mock_center_cls):
        """Notification is posted while lock is held — sm.current matches userInfo['new']."""
        mock_center = MagicMock()
        mock_center_cls.defaultCenter.return_value = mock_center

        sm = StateManager()

        observed_states = []

        def capture_notification(*args):
            # Called during postNotificationName_object_userInfo_ — lock is held.
            # sm.current should already reflect the new state.
            user_info = args[2] if len(args) > 2 else {}
            observed_states.append({
                "current": sm._state.value,  # bypass property lock (we're inside it)
                "new": user_info.get("new"),
            })

        mock_center.postNotificationName_object_userInfo_.side_effect = capture_notification

        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)

        assert len(observed_states) == 2
        for obs in observed_states:
            assert obs["current"] == obs["new"], (
                f"State mismatch at notification time: current={obs['current']}, new={obs['new']}"
            )
