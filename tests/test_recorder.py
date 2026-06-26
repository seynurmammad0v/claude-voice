"""Tests for note_taker.recorder module — AudioRecorder."""

import struct
import time
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_fresh_recorder(state_manager):
    """Import AudioRecorder (possibly for the first time) and instantiate it."""
    # Ensure a clean import of the recorder module using the stubs
    with (
        patch("note_taker.recorder.NSNotificationCenter"),
        patch("note_taker.recorder.AppHelper"),
    ):
        from note_taker.recorder import AudioRecorder
        recorder = AudioRecorder.alloc().initWithStateManager_(state_manager)
    return recorder


class _MockVarlist:
    """Simulates a PyObjC varlist — supports indexing like a C float pointer."""

    def __init__(self, values):
        self._values = list(values)

    def __getitem__(self, index):
        return self._values[index]

    def __bool__(self):
        return True


def make_audio_buffer(num_samples=100, values=None):
    """Create a mock AVAudioPCMBuffer using floatChannelData() pattern."""
    if values is None:
        values = [0.0] * num_samples
    num_samples = len(values)

    ch0 = _MockVarlist(values)

    buf = MagicMock()
    buf.frameLength.return_value = num_samples
    buf.floatChannelData.return_value = (ch0,)

    return buf, ch0  # return ch0 to keep reference alive


# ---------------------------------------------------------------------------
# Autouse fixture: mock NSNotificationCenter for state.py
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def mock_nc_for_state():
    with patch("note_taker.state.NSNotificationCenter") as mock_nc_cls:
        mock_center = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_center
        yield mock_center


# ---------------------------------------------------------------------------
# Task 9.1 / 9.2: RECORDING state notification triggers _start_recording
# ---------------------------------------------------------------------------


class TestStateChangeObservation:
    def test_recording_state_triggers_start_recording(self):
        """AC #1: RECORDING state notification dispatches _start_recording via callAfter."""
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            notification = MagicMock()
            notification.userInfo.return_value = {"new": AppState.RECORDING.value}
            recorder.handleStateChanged_(notification)

        mock_ah.callAfter.assert_called_once_with(recorder._start_recording)

    def test_non_recording_state_while_recording_triggers_force_stop(self):
        """Task 9.2 / AC #1: Non-RECORDING state while recording triggers _force_stop."""
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            notification = MagicMock()
            notification.userInfo.return_value = {"new": AppState.IDLE.value}
            recorder.handleStateChanged_(notification)

        mock_ah.callAfter.assert_called_once_with(recorder._force_stop)

    def test_non_recording_state_when_not_recording_does_nothing(self):
        """Non-RECORDING state when not recording — no dispatch."""
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = False

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            notification = MagicMock()
            notification.userInfo.return_value = {"new": AppState.IDLE.value}
            recorder.handleStateChanged_(notification)

        mock_ah.callAfter.assert_not_called()


# ---------------------------------------------------------------------------
# Task 9.3 / 9.4: RMS computation in tap block
# ---------------------------------------------------------------------------


class TestRmsComputation:
    def test_silence_buffer_produces_level_zero(self):
        """Task 9.3: All-zero samples → level = 0.0."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        recorder._silence_start = time.monotonic()

        buf, _ = make_audio_buffer(100, values=[0.0] * 100)

        posted_levels = []

        def fake_call_after(fn, *args):
            if fn == recorder._post_audio_level and args:
                posted_levels.append(args[0])

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            mock_ah.callAfter.side_effect = fake_call_after
            recorder._tap_block(buf, None)

        assert len(posted_levels) == 1
        assert posted_levels[0] == 0.0

    def test_full_amplitude_buffer_clamps_level_to_one(self):
        """Task 9.4: Full-amplitude samples → level clamps to 1.0."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        recorder._silence_start = time.monotonic()

        # Value of 1.0 → rms=1.0, scaled ×8 → clamped to 1.0
        buf, _ = make_audio_buffer(100, values=[1.0] * 100)

        posted_levels = []

        def fake_call_after(fn, *args):
            if fn == recorder._post_audio_level and args:
                posted_levels.append(args[0])

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            mock_ah.callAfter.side_effect = fake_call_after
            recorder._tap_block(buf, None)

        assert len(posted_levels) == 1
        assert posted_levels[0] == 1.0

    def test_tap_block_skipped_when_not_recording(self):
        """Tap block early-exits when not recording."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = False

        buf, _ = make_audio_buffer(100)

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            recorder._tap_block(buf, None)

        mock_ah.callAfter.assert_not_called()

    def test_tap_block_handles_none_float_channel_data(self):
        """Tap block returns early when floatChannelData() returns None."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        buf = MagicMock()
        buf.floatChannelData.return_value = None

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            recorder._tap_block(buf, None)

        mock_ah.callAfter.assert_not_called()

    def test_tap_block_handles_empty_float_channel_data(self):
        """Tap block returns early when floatChannelData() returns empty tuple."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        buf = MagicMock()
        buf.floatChannelData.return_value = ()

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            recorder._tap_block(buf, None)

        mock_ah.callAfter.assert_not_called()


# ---------------------------------------------------------------------------
# Task 9.5 / 9.6: Silence detection timing
# ---------------------------------------------------------------------------


class TestSilenceDetection:
    def test_silence_for_two_seconds_calls_stop_on_silence(self):
        """Task 9.5: 2s of silence → _stop_on_silence dispatched via callAfter."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        # Set silence_start to 3 seconds ago (exceeds 2s threshold)
        recorder._silence_start = time.monotonic() - 3.0

        buf, _ = make_audio_buffer(100, values=[0.0] * 100)

        dispatched = []

        def fake_call_after(fn, *args):
            dispatched.append(fn)

        with patch("note_taker.recorder.AppHelper") as mock_ah:
            mock_ah.callAfter.side_effect = fake_call_after
            recorder._tap_block(buf, None)

        assert recorder._stop_on_silence in dispatched

    def test_speech_resets_silence_timer(self):
        """Task 9.6: Speech above threshold resets _silence_start."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        old_silence_start = time.monotonic() - 5.0
        recorder._silence_start = old_silence_start

        # Value of 0.5 → rms=0.5 → scaled to min(1.0, 4.0) = 1.0 > threshold 0.02
        buf, _ = make_audio_buffer(100, values=[0.5] * 100)

        with patch("note_taker.recorder.AppHelper"):
            recorder._tap_block(buf, None)

        assert recorder._silence_start > old_silence_start


# ---------------------------------------------------------------------------
# Task 9.7 / 9.8 / 9.9 / 9.10: _stop_recording / _stop_on_silence
# ---------------------------------------------------------------------------


class TestStopRecording:
    def test_stop_recording_saves_wav_file(self, tmp_path):
        """Task 9.7: _stop_recording(transition_to_idle=False) writes WAV file."""
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        wav_path = str(tmp_path / "test_recording.wav")
        recorder._temp_path = wav_path
        recorder._audio_frames = [struct.pack("<100h", *([1000] * 100))]

        mock_format = MagicMock()
        mock_format.sampleRate.return_value = 44100.0
        recorder._audio_format = mock_format

        recorder._engine = MagicMock()
        recorder._stop_recording(transition_to_idle=False)

        import wave as wave_mod
        with wave_mod.open(wav_path, "rb") as wav:
            assert wav.getnchannels() == 1
            assert wav.getsampwidth() == 2
            assert wav.getframerate() == 44100
            assert wav.getnframes() == 100

    def test_stop_recording_to_idle_does_not_save_wav(self, tmp_path):
        """Task 9.8: _stop_recording(transition_to_idle=True) does NOT create WAV file."""
        import os
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        wav_path = str(tmp_path / "should_not_exist.wav")
        recorder._temp_path = wav_path
        recorder._audio_frames = []
        recorder._engine = MagicMock()

        recorder._stop_recording(transition_to_idle=True)

        assert not os.path.exists(wav_path)

    def test_stop_recording_passes_audio_path_to_transcribing(self, tmp_path, mock_nc_for_state):
        """Task 9.9: _stop_recording(transition_to_idle=False) passes audioPath to TRANSCRIBING."""
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        wav_path = str(tmp_path / "output.wav")
        recorder._temp_path = wav_path
        recorder._audio_frames = [struct.pack("<10h", *([500] * 10))]

        mock_format = MagicMock()
        mock_format.sampleRate.return_value = 44100.0
        recorder._audio_format = mock_format
        recorder._engine = MagicMock()

        recorder._stop_recording(transition_to_idle=False)

        assert sm.current == AppState.TRANSCRIBING
        # Verify audioPath was passed in the notification userInfo
        calls = mock_nc_for_state.postNotificationName_object_userInfo_.call_args_list
        transcribing_call = next(
            (c for c in calls if c[0][2].get("new") == AppState.TRANSCRIBING.value), None
        )
        assert transcribing_call is not None
        assert transcribing_call[0][2].get("audioPath") == wav_path

    def test_no_speech_detected_flag_goes_to_idle(self):
        """Task 9.10 / AC #5: No speech detected (_speech_detected=False) → IDLE, no error."""
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        recorder._speech_detected = False  # no speech above threshold
        recorder._audio_frames = [b"\x00" * 10]  # frames exist but were all silence
        recorder._engine = MagicMock()

        recorder._stop_on_silence()

        assert sm.current == AppState.IDLE

    def test_stop_recording_guard_returns_early_if_not_recording(self):
        """_stop_recording is a no-op when _is_recording is False."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = False
        recorder._engine = MagicMock()

        recorder._stop_recording(transition_to_idle=False)

        recorder._engine.inputNode.assert_not_called()

    def test_stop_on_silence_guard_no_double_call(self):
        """_stop_on_silence is idempotent — second call is a no-op."""
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        recorder._speech_detected = False
        recorder._audio_frames = []
        recorder._engine = MagicMock()

        recorder._stop_on_silence()
        recorder._stop_on_silence()  # second call — already not recording

        assert sm.current == AppState.IDLE


# ---------------------------------------------------------------------------
# Task 9.11: NoteTakerError from transition_to() is caught, not raised
# ---------------------------------------------------------------------------


class TestErrorHandling:
    def test_transcribing_transition_error_is_caught(self, tmp_path):
        """Task 9.11: NoteTakerError from transition_to(TRANSCRIBING) is caught."""
        from note_taker.errors import NoteTakerError
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        wav_path = str(tmp_path / "output.wav")
        recorder._temp_path = wav_path
        recorder._audio_frames = [struct.pack("<10h", *([100] * 10))]

        mock_format = MagicMock()
        mock_format.sampleRate.return_value = 44100.0
        recorder._audio_format = mock_format
        recorder._engine = MagicMock()

        with patch.object(sm, "transition_to", side_effect=NoteTakerError("forced", "test")):
            recorder._stop_recording(transition_to_idle=False)  # must not raise

    def test_idle_transition_error_is_caught(self):
        """Task 9.11: NoteTakerError from transition_to(IDLE) is caught."""
        from note_taker.errors import NoteTakerError
        from note_taker.state import AppState, StateManager

        sm = StateManager()
        sm.transition_to(AppState.IDLE)
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        recorder._speech_detected = False  # triggers IDLE path
        recorder._audio_frames = []
        recorder._engine = MagicMock()

        with patch.object(sm, "transition_to", side_effect=NoteTakerError("forced", "test")):
            recorder._stop_on_silence()  # must not raise


# ---------------------------------------------------------------------------
# Task 9.12: cleanup() stops engine if recording, removes observer
# ---------------------------------------------------------------------------


class TestCleanup:
    def test_cleanup_removes_observer(self):
        """Task 9.12: cleanup() calls removeObserver_name_object_ on NSNotificationCenter."""
        from note_taker.state import StateManager

        sm = StateManager()

        with patch("note_taker.recorder.NSNotificationCenter") as mock_nc_cls:
            mock_center = MagicMock()
            mock_nc_cls.defaultCenter.return_value = mock_center

            with patch("note_taker.recorder.AppHelper"):
                from note_taker.recorder import AudioRecorder
                recorder = AudioRecorder.alloc().initWithStateManager_(sm)
                recorder.start()
                recorder._is_recording = False
                recorder.cleanup()

        # Recorder now registers 2 observers (stateChanged + stopRecording)
        assert mock_center.removeObserver_name_object_.call_count == 2
        mock_center.removeObserver_name_object_.assert_any_call(
            recorder, "com.note-taker.stateChanged", None
        )
        mock_center.removeObserver_name_object_.assert_any_call(
            recorder, "com.note-taker.stopRecording", None
        )

    def test_cleanup_force_stops_if_recording(self):
        """Task 9.12: cleanup() calls _force_stop when recording is active."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True
        mock_engine = MagicMock()
        recorder._engine = mock_engine

        with patch("note_taker.recorder.NSNotificationCenter"):
            recorder.cleanup()

        assert recorder._engine is None
        assert recorder._is_recording is False


# ---------------------------------------------------------------------------
# Additional: _post_audio_level guard
# ---------------------------------------------------------------------------


class TestPostAudioLevel:
    def test_post_audio_level_skipped_when_not_recording(self):
        """_post_audio_level does not post when _is_recording is False."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = False

        with patch("note_taker.recorder.NSNotificationCenter") as mock_nc_cls:
            mock_center = MagicMock()
            mock_nc_cls.defaultCenter.return_value = mock_center
            recorder._post_audio_level(0.5)

        mock_center.postNotificationName_object_userInfo_.assert_not_called()

    def test_post_audio_level_posts_when_recording(self):
        """_post_audio_level posts com.note-taker.audioLevel when recording."""
        from note_taker.state import StateManager

        sm = StateManager()
        recorder = _make_fresh_recorder(sm)
        recorder._is_recording = True

        with patch("note_taker.recorder.NSNotificationCenter") as mock_nc_cls:
            mock_center = MagicMock()
            mock_nc_cls.defaultCenter.return_value = mock_center
            recorder._post_audio_level(0.42)

        mock_center.postNotificationName_object_userInfo_.assert_called_once_with(
            "com.note-taker.audioLevel", None, {"level": 0.42}
        )
