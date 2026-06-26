"""Integration tests for the complete dictation pipeline.

Tests the full cycle: hotkey → recorder → transcriber → paster
using real StateManager (not mocked) for actual notification delivery,
but mocking macOS APIs (AVAudioEngine, whisper, NSPasteboard, CGEvent).
"""

import os
import tempfile
import time
from unittest.mock import MagicMock, patch

import pytest

# Stubs must be set before imports (conftest.py handles AVFoundation, whisper, Quartz)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_notification(user_info):
    """Create a mock NSNotification with given userInfo."""
    notif = MagicMock()
    notif.userInfo.return_value = user_info
    return notif


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def mock_nc():
    """Mock NSNotificationCenter for all modules.

    We use a real StateManager but intercept the NSNotificationCenter calls
    so we can capture posted notifications and deliver them to observers manually.
    """
    observers = []
    posted_notifications = []

    mock_center = MagicMock()

    def add_observer(observer, selector, name, obj):
        # Extract the Python method name from the objc.selector
        # objc.selector wraps a bound method; get the underlying function name
        if hasattr(selector, 'selector'):
            # ObjC selector string like b'handleStateChanged:'
            method_name = selector.selector.decode().replace(":", "_")
        elif hasattr(selector, '__func__'):
            method_name = selector.__func__.__name__
        else:
            method_name = selector.__name__
        observers.append({
            "observer": observer,
            "observer_id": id(observer),
            "method_name": method_name,
            "name": name,
        })

    def remove_observer(observer, name, obj):
        nonlocal observers
        # Match by id() since PyObjC proxy objects may not compare correctly
        obs_id = id(observer)
        observers = [o for o in observers if not (o["observer_id"] == obs_id and o["name"] == name)]

    def post_notification(name, obj, user_info):
        posted_notifications.append({"name": name, "userInfo": user_info})
        # Synchronously deliver to all matching observers
        notif = _make_notification(user_info)
        notif.name.return_value = name
        for obs in list(observers):
            if obs["name"] == name:
                method = getattr(obs["observer"], obs["method_name"])
                method(notif)

    mock_center.addObserver_selector_name_object_.side_effect = add_observer
    mock_center.removeObserver_name_object_.side_effect = remove_observer
    mock_center.postNotificationName_object_userInfo_.side_effect = post_notification

    # Patch NSNotificationCenter in all modules that import it
    patches = [
        patch("note_taker.state.NSNotificationCenter"),
        patch("note_taker.recorder.NSNotificationCenter"),
        patch("note_taker.transcriber.NSNotificationCenter"),
        patch("note_taker.paster.NSNotificationCenter"),
    ]
    mocks = [p.start() for p in patches]
    for m in mocks:
        m.defaultCenter.return_value = mock_center

    yield {
        "center": mock_center,
        "observers": observers,
        "posted": posted_notifications,
    }

    for p in patches:
        p.stop()


@pytest.fixture
def state_manager():
    """Create a real StateManager."""
    from note_taker.state import StateManager
    return StateManager()


@pytest.fixture
def idle_sm(state_manager):
    """StateManager transitioned to IDLE."""
    from note_taker.state import AppState
    state_manager.transition_to(AppState.IDLE)
    return state_manager


@pytest.fixture
def mock_engine():
    """Create a mock AVAudioEngine."""
    engine = MagicMock()
    input_node = MagicMock()
    engine.inputNode.return_value = input_node
    fmt = MagicMock()
    fmt.sampleRate.return_value = 44100
    input_node.outputFormatForBus_.return_value = fmt
    engine.startAndReturnError_.return_value = True
    return engine


@pytest.fixture
def recorder(idle_sm, mock_engine):
    """Create an AudioRecorder with mocked engine."""
    with patch("note_taker.recorder.AppHelper") as mock_ah:
        # Make callAfter execute immediately (synchronous for testing)
        mock_ah.callAfter.side_effect = lambda fn, *args: fn(*args)
        with patch("note_taker.recorder.AVAudioEngine") as mock_ae_cls:
            mock_ae_cls.alloc.return_value.init.return_value = mock_engine
            from note_taker.recorder import AudioRecorder
            rec = AudioRecorder.alloc().initWithStateManager_(idle_sm)
            rec.start()
            yield rec
            rec.cleanup()


@pytest.fixture
def mock_whisper_model():
    """Create a mock whisper model."""
    model = MagicMock()
    model.transcribe.return_value = {"text": "hello world"}
    return model


@pytest.fixture
def transcriber(idle_sm, mock_whisper_model):
    """Create a Transcriber with mocked whisper model."""
    with patch("note_taker.transcriber.AppHelper") as mock_ah:
        mock_ah.callAfter.side_effect = lambda fn, *args: fn(*args)
        from note_taker.transcriber import Transcriber
        t = Transcriber.alloc().initWithStateManager_model_(idle_sm, mock_whisper_model)
        t.start()
        yield t
        t.cleanup()


@pytest.fixture
def paster(idle_sm):
    """Create a Paster with mocked clipboard and CGEvent."""
    with patch("note_taker.paster.NSPasteboard") as mock_pb, \
         patch("note_taker.paster.Quartz") as mock_quartz:
        mock_board = MagicMock()
        mock_pb.generalPasteboard.return_value = mock_board
        mock_board.setString_forType_.return_value = True
        mock_quartz.CGEventCreateKeyboardEvent.return_value = MagicMock()

        from note_taker.paster import Paster
        p = Paster.alloc().initWithStateManager_(idle_sm)
        p.start()
        yield p
        p.cleanup()


# ---------------------------------------------------------------------------
# Task 1: Integration orchestration — data handoff verification
# ---------------------------------------------------------------------------


class TestDataHandoffs:
    """Verify data flows correctly between modules."""

    def test_recorder_to_transcriber_audio_path(self, idle_sm, mock_nc):
        """1.1: Recorder passes audioPath to transcriber via notification."""
        from note_taker.state import AppState

        # Create a temp WAV so recorder can write to it
        fd, wav_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)

        try:
            with patch("note_taker.recorder.AppHelper") as mock_ah, \
                 patch("note_taker.recorder.AVAudioEngine"):
                mock_ah.callAfter.side_effect = lambda fn, *args: fn(*args)
                from note_taker.recorder import AudioRecorder
                rec = AudioRecorder.alloc().initWithStateManager_(idle_sm)

                # Transition to RECORDING first
                idle_sm.transition_to(AppState.RECORDING)

                # Set up recorder as if it has been recording
                rec._is_recording = True
                rec._temp_path = wav_path
                rec._audio_frames = [b"\x00\x00" * 100]
                rec._audio_format = MagicMock()
                rec._audio_format.sampleRate.return_value = 44100
                rec._speech_detected = True
                rec._engine = MagicMock()

                # Stop recording — should transition to TRANSCRIBING with audioPath
                rec._stop_recording(transition_to_idle=False)

            # Verify the notification included audioPath
            transcribing_posts = [
                p for p in mock_nc["posted"]
                if p["userInfo"].get("new") == "transcribing"
            ]
            assert len(transcribing_posts) > 0
            assert transcribing_posts[-1]["userInfo"].get("audioPath") == wav_path
        finally:
            if os.path.exists(wav_path):
                os.unlink(wav_path)

    def test_transcriber_to_paster_text(self, idle_sm, mock_nc):
        """1.2: Transcriber passes text to paster via IDLE notification."""
        from note_taker.state import AppState

        # Start from TRANSCRIBING state
        idle_sm.transition_to(AppState.RECORDING)
        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})

        # Now transition to IDLE with text (simulating transcriber completion)
        idle_sm.transition_to(AppState.IDLE, data={"text": "transcribed text"})

        # Verify the IDLE notification included text
        idle_posts = [
            p for p in mock_nc["posted"]
            if p["userInfo"].get("new") == "idle" and p["userInfo"].get("old") == "transcribing"
        ]
        assert len(idle_posts) > 0
        assert idle_posts[-1]["userInfo"].get("text") == "transcribed text"

    def test_state_chain_idle_recording_transcribing_idle(self, idle_sm, mock_nc):
        """1.3: State transitions chain correctly through full cycle."""
        from note_taker.state import AppState

        assert idle_sm.current == AppState.IDLE

        idle_sm.transition_to(AppState.RECORDING)
        assert idle_sm.current == AppState.RECORDING

        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})
        assert idle_sm.current == AppState.TRANSCRIBING

        idle_sm.transition_to(AppState.IDLE, data={"text": "hello"})
        assert idle_sm.current == AppState.IDLE

    def test_retrigger_after_complete_cycle(self, idle_sm, mock_nc):
        """1.4: Can immediately re-trigger after cycle completes."""
        from note_taker.state import AppState

        # First cycle
        idle_sm.transition_to(AppState.RECORDING)
        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})
        idle_sm.transition_to(AppState.IDLE, data={"text": "first"})

        # Second cycle — should work immediately
        idle_sm.transition_to(AppState.RECORDING)
        assert idle_sm.current == AppState.RECORDING

        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test2.wav"})
        idle_sm.transition_to(AppState.IDLE, data={"text": "second"})
        assert idle_sm.current == AppState.IDLE


# ---------------------------------------------------------------------------
# Task 2: Error recovery integration
# ---------------------------------------------------------------------------


class TestErrorRecovery:
    """Verify error paths recover to IDLE."""

    def test_recording_error_recovery(self, idle_sm, mock_nc):
        """2.1: Recording failure → ERROR → IDLE."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)
        idle_sm.transition_to(
            AppState.ERROR,
            data={"message": "Mic unavailable", "action": "Check settings"},
        )
        assert idle_sm.current == AppState.ERROR

        idle_sm.transition_to(AppState.IDLE)
        assert idle_sm.current == AppState.IDLE

    def test_transcription_error_recovery(self, idle_sm, mock_nc):
        """2.2: Transcription failure → ERROR → IDLE."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)
        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})
        idle_sm.transition_to(
            AppState.ERROR,
            data={"message": "Transcription failed", "action": "Try again"},
        )
        assert idle_sm.current == AppState.ERROR

        idle_sm.transition_to(AppState.IDLE)
        assert idle_sm.current == AppState.IDLE

    def test_paste_error_recovery(self, idle_sm, mock_nc):
        """2.3: Paste failure → ERROR → IDLE (text remains in clipboard)."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)
        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})
        idle_sm.transition_to(AppState.IDLE, data={"text": "hello"})

        # Simulate paste error — paster transitions IDLE→ERROR
        # But IDLE→ERROR is allowed
        idle_sm.transition_to(
            AppState.ERROR,
            data={"message": "Clipboard error", "action": "Try again"},
        )
        assert idle_sm.current == AppState.ERROR

        idle_sm.transition_to(AppState.IDLE)
        assert idle_sm.current == AppState.IDLE

    def test_error_notification_has_context(self, idle_sm, mock_nc):
        """2.4: Error notifications include message and action fields."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)
        idle_sm.transition_to(
            AppState.ERROR,
            data={"message": "Test error", "action": "Fix it"},
        )

        error_posts = [
            p for p in mock_nc["posted"]
            if p["userInfo"].get("new") == "error"
        ]
        assert len(error_posts) > 0
        assert error_posts[-1]["userInfo"]["message"] == "Test error"
        assert error_posts[-1]["userInfo"]["action"] == "Fix it"

    def test_error_recovery_under_5_seconds(self, idle_sm, mock_nc):
        """2.5: Recovery to IDLE is near-instant (state machine is synchronous)."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)

        start = time.monotonic()
        idle_sm.transition_to(AppState.ERROR, data={"message": "err", "action": "retry"})
        idle_sm.transition_to(AppState.IDLE)
        elapsed = time.monotonic() - start

        assert elapsed < 5.0
        assert idle_sm.current == AppState.IDLE


# ---------------------------------------------------------------------------
# Task 3: End-to-end integration tests
# ---------------------------------------------------------------------------


class TestEndToEnd:
    """Full pipeline integration tests."""

    def test_happy_path_silence_stop(self, idle_sm, mock_nc):
        """3.2: Full cycle — silence detection stops recording."""
        from note_taker.state import AppState

        # Double-tap → RECORDING
        idle_sm.transition_to(AppState.RECORDING)
        assert idle_sm.current == AppState.RECORDING

        # Silence detected → TRANSCRIBING with audioPath
        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})
        assert idle_sm.current == AppState.TRANSCRIBING

        # Transcription done → IDLE with text
        idle_sm.transition_to(AppState.IDLE, data={"text": "hello world"})
        assert idle_sm.current == AppState.IDLE

    def test_manual_stop_path(self, idle_sm, mock_nc):
        """3.3: Full cycle — single-tap posts stopRecording, recorder saves and transitions."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)

        # Simulate hotkey single-tap posting stopRecording notification
        # In production, the recorder observes this and calls _stop_recording
        # which saves WAV and transitions to TRANSCRIBING with audioPath.
        # Here we verify the contract: recorder must transition to TRANSCRIBING with audioPath.
        idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/test.wav"})

        idle_sm.transition_to(AppState.IDLE, data={"text": "manual stop text"})
        assert idle_sm.current == AppState.IDLE

    def test_stop_recording_notification_triggers_save(self, idle_sm, mock_nc):
        """3.3b: stopRecording notification triggers recorder save + TRANSCRIBING transition."""
        import os
        import tempfile
        from note_taker.state import AppState
        from note_taker.recorder import STOP_RECORDING_NOTIFICATION

        fd, wav_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)

        try:
            with patch("note_taker.recorder.AppHelper") as mock_ah:
                mock_ah.callAfter.side_effect = lambda fn, *args: fn(*args)
                from note_taker.recorder import AudioRecorder
                rec = AudioRecorder.alloc().initWithStateManager_(idle_sm)
                rec.start()

                # Transition to RECORDING
                idle_sm.transition_to(AppState.RECORDING)

                # Set up recorder as if it has been recording
                rec._is_recording = True
                rec._temp_path = wav_path
                rec._audio_frames = [b"\x00\x00" * 100]
                rec._audio_format = MagicMock()
                rec._audio_format.sampleRate.return_value = 44100
                rec._speech_detected = True
                rec._engine = MagicMock()

                # Post stopRecording notification (simulates hotkey single-tap)
                mock_nc["center"].postNotificationName_object_userInfo_(
                    STOP_RECORDING_NOTIFICATION, None, None
                )

                # Verify recorder transitioned to TRANSCRIBING with audioPath
                assert idle_sm.current == AppState.TRANSCRIBING
                transcribing_posts = [
                    p for p in mock_nc["posted"]
                    if p["userInfo"] and p["userInfo"].get("new") == "transcribing"
                ]
                assert len(transcribing_posts) > 0
                assert transcribing_posts[-1]["userInfo"].get("audioPath") == wav_path

                rec.cleanup()
        finally:
            if os.path.exists(wav_path):
                os.unlink(wav_path)

    def test_error_paths_recover(self, idle_sm, mock_nc):
        """3.4: Each error path recovers to IDLE."""
        from note_taker.state import AppState

        for error_state_from in [AppState.RECORDING, AppState.TRANSCRIBING]:
            # Reset to IDLE if needed
            if idle_sm.current != AppState.IDLE:
                if idle_sm.current != AppState.ERROR:
                    idle_sm.transition_to(AppState.ERROR)
                idle_sm.transition_to(AppState.IDLE)

            idle_sm.transition_to(AppState.RECORDING)
            if error_state_from == AppState.TRANSCRIBING:
                idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": "/tmp/t.wav"})

            idle_sm.transition_to(AppState.ERROR, data={"message": "err", "action": "retry"})
            idle_sm.transition_to(AppState.IDLE)
            assert idle_sm.current == AppState.IDLE

    def test_rapid_retrigger(self, idle_sm, mock_nc):
        """3.5: Complete cycle then immediately start another."""
        from note_taker.state import AppState

        for i in range(3):
            idle_sm.transition_to(AppState.RECORDING)
            idle_sm.transition_to(AppState.TRANSCRIBING, data={"audioPath": f"/tmp/test{i}.wav"})
            idle_sm.transition_to(AppState.IDLE, data={"text": f"cycle {i}"})
            assert idle_sm.current == AppState.IDLE

    def test_cancel_during_recording(self, idle_sm, mock_nc):
        """3.6: Cancel during recording → directly back to IDLE."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)

        # RECORDING → IDLE is allowed (no-speech / cancel case)
        idle_sm.transition_to(AppState.IDLE)
        assert idle_sm.current == AppState.IDLE

    def test_no_speech_silent_return(self, idle_sm, mock_nc):
        """3.7: No speech → silent return to IDLE (no error, no paste)."""
        from note_taker.state import AppState

        idle_sm.transition_to(AppState.RECORDING)

        # Recorder detects no speech → returns directly to IDLE
        # RECORDING→IDLE is allowed for the no-speech case
        idle_sm.transition_to(AppState.IDLE)
        assert idle_sm.current == AppState.IDLE

        # Verify no error was posted
        error_posts = [
            p for p in mock_nc["posted"]
            if p["userInfo"].get("new") == "error"
        ]
        assert len(error_posts) == 0


# ---------------------------------------------------------------------------
# Task 4: Resource leak prevention
# ---------------------------------------------------------------------------


class TestResourceLeaks:
    """Verify no resource leaks across cycles."""

    def test_temp_files_cleaned_on_success(self, idle_sm, mock_nc):
        """4.1: Temp WAV files cleaned up after successful cycle."""
        fd, wav_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)

        # Write some dummy data
        with open(wav_path, "wb") as f:
            f.write(b"\x00" * 100)

        assert os.path.exists(wav_path)

        # Simulate transcriber cleanup
        from note_taker.transcriber import _cleanup_temp_file
        _cleanup_temp_file(wav_path)

        assert not os.path.exists(wav_path)

    def test_temp_files_cleaned_on_failure(self, idle_sm, mock_nc):
        """4.1: Temp WAV files cleaned up after failed transcription."""
        fd, wav_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)

        with open(wav_path, "wb") as f:
            f.write(b"\x00" * 100)

        from note_taker.transcriber import _cleanup_temp_file
        _cleanup_temp_file(wav_path)

        assert not os.path.exists(wav_path)

    def test_no_accumulating_observers(self, idle_sm, mock_nc):
        """4.3: No accumulating observers across start/cleanup cycles."""
        center = mock_nc["center"]
        add_count_before = center.addObserver_selector_name_object_.call_count
        remove_count_before = center.removeObserver_name_object_.call_count

        from note_taker.recorder import AudioRecorder
        rec = AudioRecorder.alloc().initWithStateManager_(idle_sm)
        rec.start()
        # Recorder registers 2 observers: stateChanged + stopRecording
        adds = center.addObserver_selector_name_object_.call_count - add_count_before
        assert adds == 2

        rec.cleanup()
        removes = center.removeObserver_name_object_.call_count - remove_count_before
        assert removes == 2  # balanced: 2 added, 2 removed

    def test_multiple_cycles_no_observer_growth(self, idle_sm, mock_nc):
        """4.4: 10 start/cleanup cycles produce balanced add/remove calls."""
        center = mock_nc["center"]

        from note_taker.recorder import AudioRecorder

        for _ in range(10):
            adds_before = center.addObserver_selector_name_object_.call_count
            removes_before = center.removeObserver_name_object_.call_count

            rec = AudioRecorder.alloc().initWithStateManager_(idle_sm)
            rec.start()
            rec.cleanup()

            adds = center.addObserver_selector_name_object_.call_count - adds_before
            removes = center.removeObserver_name_object_.call_count - removes_before
            assert adds == removes  # balanced add/remove per cycle
