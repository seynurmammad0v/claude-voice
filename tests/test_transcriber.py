"""Tests for the Transcriber module (Story 2.3)."""

import os
import threading
from unittest.mock import MagicMock, call, patch

import pytest

from note_taker.state import AppState
from note_taker.transcriber import Transcriber, _cleanup_temp_file


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_model():
    model = MagicMock()
    model.transcribe.return_value = {
        "text": " Hello world.",
        "segments": [],
        "language": "en",
    }
    return model


@pytest.fixture
def mock_state_manager():
    return MagicMock()


@pytest.fixture
def transcriber(mock_state_manager, mock_model):
    t = Transcriber.alloc().initWithStateManager_model_(mock_state_manager, mock_model)
    return t


# ---------------------------------------------------------------------------
# Task 8.1 — TRANSCRIBING notification triggers _run_transcription on a thread
# ---------------------------------------------------------------------------


def test_transcribing_notification_starts_background_thread(
    transcriber, mock_state_manager
):
    """TRANSCRIBING notification launches a daemon background thread."""
    notification = MagicMock()
    notification.userInfo.return_value = {
        "new": AppState.TRANSCRIBING.value,
        "audioPath": "/tmp/test.wav",
    }

    started_threads = []
    original_start = threading.Thread.start

    def patched_start(self_thread):
        started_threads.append(self_thread)
        original_start(self_thread)

    with patch.object(threading.Thread, "start", patched_start):
        transcriber.handleStateChanged_(notification)

    assert len(started_threads) == 1
    assert started_threads[0].daemon is True


# ---------------------------------------------------------------------------
# Task 8.2 — double-trigger guard: _is_transcribing prevents second start
# ---------------------------------------------------------------------------


def test_is_transcribing_guard_prevents_double_start(transcriber):
    """When _is_transcribing is already True, no new thread is started."""
    transcriber._is_transcribing = True

    notification = MagicMock()
    notification.userInfo.return_value = {
        "new": AppState.TRANSCRIBING.value,
        "audioPath": "/tmp/test.wav",
    }

    with patch("threading.Thread") as mock_thread_cls:
        transcriber.handleStateChanged_(notification)
        mock_thread_cls.assert_not_called()


# ---------------------------------------------------------------------------
# Task 8.3 — _run_transcription calls model.transcribe and strips text
# ---------------------------------------------------------------------------


def test_run_transcription_calls_model_transcribe(transcriber, mock_model):
    """_run_transcription calls model.transcribe(audio_path) and strips result text."""
    from PyObjCTools import AppHelper

    with patch.object(AppHelper, "callAfter") as mock_call_after:
        transcriber._run_transcription("/tmp/test.wav")

    mock_model.transcribe.assert_called_once_with("/tmp/test.wav", fp16=False)
    # Leading space is stripped
    mock_call_after.assert_called_once_with(
        transcriber._on_transcription_done, "Hello world.", "/tmp/test.wav"
    )


# ---------------------------------------------------------------------------
# Task 8.4 — success path: IDLE transition with {"text": ...}
# ---------------------------------------------------------------------------


def test_on_transcription_done_transitions_to_idle(transcriber, mock_state_manager):
    """Successful transcription transitions to IDLE with text in data."""
    transcriber._is_transcribing = True
    transcriber._on_transcription_done("Hello world.", "/tmp/fake.wav")

    assert not transcriber._is_transcribing
    mock_state_manager.transition_to.assert_called_once_with(
        AppState.IDLE, data={"text": "Hello world."}
    )


# ---------------------------------------------------------------------------
# Task 8.5 — success path: temp WAV file deleted
# ---------------------------------------------------------------------------


def test_on_transcription_done_deletes_temp_file(transcriber, mock_state_manager, tmp_path):
    """After successful transcription, the temp WAV file is deleted."""
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"RIFF")

    transcriber._is_transcribing = True
    transcriber._on_transcription_done("hello", str(wav))

    assert not wav.exists()


# ---------------------------------------------------------------------------
# Task 8.6 — failure path: ERROR transition dispatched
# ---------------------------------------------------------------------------


def test_run_transcription_failure_dispatches_on_failed(transcriber, mock_model):
    """model.transcribe() raising an exception dispatches _on_transcription_failed."""
    from PyObjCTools import AppHelper

    mock_model.transcribe.side_effect = RuntimeError("model crash")

    with patch.object(AppHelper, "callAfter") as mock_call_after:
        transcriber._run_transcription("/tmp/test.wav")

    mock_call_after.assert_called_once_with(
        transcriber._on_transcription_failed, "model crash", "/tmp/test.wav"
    )


def test_on_transcription_failed_transitions_to_error_then_idle(transcriber, mock_state_manager):
    """Failed transcription transitions to ERROR then IDLE for NFR12 recovery."""
    transcriber._is_transcribing = True
    transcriber._on_transcription_failed("boom", "/tmp/fake.wav")

    assert not transcriber._is_transcribing
    calls = mock_state_manager.transition_to.call_args_list
    assert calls[0] == call(AppState.ERROR, data={"message": "Transcription failed", "action": "Try again"})
    assert calls[1] == call(AppState.IDLE)


# ---------------------------------------------------------------------------
# Task 8.7 — failure path: temp file still cleaned up
# ---------------------------------------------------------------------------


def test_on_transcription_failed_still_deletes_temp_file(
    transcriber, mock_state_manager, tmp_path
):
    """Even on transcription failure the temp WAV file is deleted."""
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"RIFF")

    transcriber._is_transcribing = True
    transcriber._on_transcription_failed("error", str(wav))

    assert not wav.exists()


# ---------------------------------------------------------------------------
# Task 8.8 — empty audioPath guard
# ---------------------------------------------------------------------------


def test_empty_audio_path_does_not_start_thread(transcriber):
    """TRANSCRIBING notification with empty audioPath does not start transcription."""
    notification = MagicMock()
    notification.userInfo.return_value = {
        "new": AppState.TRANSCRIBING.value,
        "audioPath": "",
    }

    with patch("threading.Thread") as mock_thread_cls:
        transcriber.handleStateChanged_(notification)
        mock_thread_cls.assert_not_called()

    assert not transcriber._is_transcribing


# ---------------------------------------------------------------------------
# Task 8.9 — None userInfo guard
# ---------------------------------------------------------------------------


def test_none_user_info_does_not_crash(transcriber):
    """handleStateChanged_ with userInfo() == None does not raise."""
    notification = MagicMock()
    notification.userInfo.return_value = None

    # Should not raise
    transcriber.handleStateChanged_(notification)

    assert not transcriber._is_transcribing


# ---------------------------------------------------------------------------
# Task 8.10 — cleanup() sets _shutting_down and removes observer
# ---------------------------------------------------------------------------


def test_cleanup_sets_shutting_down_and_removes_observer(transcriber):
    """cleanup() sets _shutting_down and calls removeObserver_name_object_."""
    with patch("note_taker.transcriber.NSNotificationCenter") as mock_nc_cls:
        mock_center = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_center

        transcriber.cleanup()

    assert transcriber._shutting_down
    mock_center.removeObserver_name_object_.assert_called_once_with(
        transcriber, "com.note-taker.stateChanged", None
    )


# ---------------------------------------------------------------------------
# Task 8.11 — _shutting_down guard in _run_transcription
# ---------------------------------------------------------------------------


def test_run_transcription_returns_early_when_shutting_down(transcriber, mock_model):
    """_run_transcription returns without calling model.transcribe when shutting down."""
    transcriber._shutting_down = True
    transcriber._run_transcription("/tmp/test.wav")
    mock_model.transcribe.assert_not_called()


# ---------------------------------------------------------------------------
# Task 8.12 — _cleanup_temp_file with non-existent path
# ---------------------------------------------------------------------------


def test_cleanup_temp_file_nonexistent_path_no_error():
    """_cleanup_temp_file does not raise OSError for non-existent path."""
    _cleanup_temp_file("/tmp/does_not_exist_xyz_123.wav")  # should not raise


def test_cleanup_temp_file_empty_path_no_error():
    """_cleanup_temp_file with empty string does nothing."""
    _cleanup_temp_file("")  # should not raise


# ---------------------------------------------------------------------------
# Task 8.13 — NoteTakerError from transition_to is caught and logged
# ---------------------------------------------------------------------------


def test_on_transcription_done_catches_note_taker_error(transcriber, mock_state_manager):
    """NoteTakerError from transition_to in _on_transcription_done is caught."""
    from note_taker.errors import NoteTakerError

    mock_state_manager.transition_to.side_effect = NoteTakerError(
        "bad transition", "retry"
    )

    # Should not raise
    transcriber._is_transcribing = True
    transcriber._on_transcription_done("text", "/tmp/fake.wav")

    assert not transcriber._is_transcribing


def test_on_transcription_failed_catches_note_taker_error(
    transcriber, mock_state_manager
):
    """NoteTakerError from transition_to in _on_transcription_failed is caught."""
    from note_taker.errors import NoteTakerError

    mock_state_manager.transition_to.side_effect = NoteTakerError(
        "bad transition", "retry"
    )

    # Should not raise
    transcriber._is_transcribing = True
    transcriber._on_transcription_failed("some error", "/tmp/fake.wav")

    assert not transcriber._is_transcribing


# ---------------------------------------------------------------------------
# New: P-1 — shutdown race: _run_transcription resets flag and cleans temp file
# ---------------------------------------------------------------------------


def test_run_transcription_resets_flag_and_cleans_file_when_shutting_down(
    transcriber, mock_model, tmp_path
):
    """When _shutting_down is True at thread entry, flag is reset and temp file deleted."""
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"RIFF")

    transcriber._is_transcribing = True
    transcriber._shutting_down = True
    transcriber._run_transcription(str(wav))

    assert not transcriber._is_transcribing
    assert not wav.exists()
    mock_model.transcribe.assert_not_called()


# ---------------------------------------------------------------------------
# New: P-2 — shutting_down guard in callbacks
# ---------------------------------------------------------------------------


def test_on_transcription_done_skips_transition_when_shutting_down(
    transcriber, mock_state_manager
):
    """_on_transcription_done does not call transition_to when _shutting_down is True."""
    transcriber._is_transcribing = True
    transcriber._shutting_down = True
    transcriber._on_transcription_done("hello", "/tmp/fake.wav")

    assert not transcriber._is_transcribing
    mock_state_manager.transition_to.assert_not_called()


def test_on_transcription_failed_skips_transition_when_shutting_down(
    transcriber, mock_state_manager
):
    """_on_transcription_failed does not call transition_to when _shutting_down is True."""
    transcriber._is_transcribing = True
    transcriber._shutting_down = True
    transcriber._on_transcription_failed("error", "/tmp/fake.wav")

    assert not transcriber._is_transcribing
    mock_state_manager.transition_to.assert_not_called()


# ---------------------------------------------------------------------------
# New: P-3 — empty transcription text routes to failure path
# ---------------------------------------------------------------------------


def test_run_transcription_empty_text_dispatches_failure(transcriber, mock_model):
    """Empty Whisper result dispatches _on_transcription_failed instead of success."""
    from PyObjCTools import AppHelper

    mock_model.transcribe.return_value = {"text": "   ", "segments": [], "language": "en"}

    with patch.object(AppHelper, "callAfter") as mock_call_after:
        transcriber._run_transcription("/tmp/test.wav")

    mock_call_after.assert_called_once()
    assert mock_call_after.call_args[0][0] == transcriber._on_transcription_failed


# ---------------------------------------------------------------------------
# New: P-11 — missing audioPath in TRANSCRIBING notification triggers ERROR
# ---------------------------------------------------------------------------


def test_missing_audio_path_transitions_to_error(transcriber, mock_state_manager):
    """TRANSCRIBING notification with absent audioPath triggers ERROR transition."""
    notification = MagicMock()
    notification.userInfo.return_value = {
        "new": AppState.TRANSCRIBING.value,
        # audioPath intentionally absent
    }

    transcriber.handleStateChanged_(notification)

    assert not transcriber._is_transcribing
    mock_state_manager.transition_to.assert_called_once_with(
        AppState.ERROR,
        data={"message": "Recording error", "action": "Try again"},
    )
