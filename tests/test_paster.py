"""Tests for the Paster module — text insertion via clipboard + Cmd+V."""

from unittest.mock import MagicMock, patch

import pytest

from note_taker.state import AppState


@pytest.fixture
def mock_state_manager():
    return MagicMock()


@pytest.fixture
def paster(mock_state_manager):
    with patch("note_taker.paster.NSNotificationCenter"):
        from note_taker.paster import Paster

        p = Paster.alloc().initWithStateManager_(mock_state_manager)
        return p


def _make_notification(user_info):
    """Create a mock NSNotification with given userInfo."""
    notif = MagicMock()
    notif.userInfo.return_value = user_info
    return notif


# ------------------------------------------------------------------
# Task 7.1: TRANSCRIBING→IDLE with text triggers _paste_text
# ------------------------------------------------------------------


def test_transcribing_to_idle_with_text_triggers_paste(paster):
    notif = _make_notification({
        "old": AppState.TRANSCRIBING.value,
        "new": AppState.IDLE.value,
        "text": "hello world",
    })
    with patch.object(paster, "_paste_text") as mock_paste:
        paster.handleStateChanged_(notif)
        mock_paste.assert_called_once_with("hello world")


# ------------------------------------------------------------------
# Task 7.2: IDLE→RECORDING (no text) does NOT trigger paste
# ------------------------------------------------------------------


def test_idle_to_recording_does_not_trigger_paste(paster):
    notif = _make_notification({
        "old": AppState.IDLE.value,
        "new": AppState.RECORDING.value,
    })
    with patch.object(paster, "_paste_text") as mock_paste:
        paster.handleStateChanged_(notif)
        mock_paste.assert_not_called()


# ------------------------------------------------------------------
# Task 7.3: TRANSCRIBING→IDLE with empty text does NOT trigger paste
# ------------------------------------------------------------------


def test_transcribing_to_idle_empty_text_does_not_paste(paster):
    notif = _make_notification({
        "old": AppState.TRANSCRIBING.value,
        "new": AppState.IDLE.value,
        "text": "",
    })
    with patch.object(paster, "_paste_text") as mock_paste:
        paster.handleStateChanged_(notif)
        mock_paste.assert_not_called()


# ------------------------------------------------------------------
# Task 7.4: _copy_to_clipboard calls NSPasteboard correctly
# ------------------------------------------------------------------


def test_copy_to_clipboard_success(paster):
    with patch("note_taker.paster.NSPasteboard") as mock_pb_cls:
        mock_pb = MagicMock()
        mock_pb_cls.generalPasteboard.return_value = mock_pb
        mock_pb.setString_forType_.return_value = True

        result = paster._copy_to_clipboard("test text")

        assert result is True
        mock_pb.clearContents.assert_called_once()
        mock_pb.setString_forType_.assert_called_once_with("test text", "public.utf8-plain-text")


# ------------------------------------------------------------------
# Task 7.5: _copy_to_clipboard returns False when setString fails
# ------------------------------------------------------------------


def test_copy_to_clipboard_failure(paster):
    with patch("note_taker.paster.NSPasteboard") as mock_pb_cls:
        mock_pb = MagicMock()
        mock_pb_cls.generalPasteboard.return_value = mock_pb
        mock_pb.setString_forType_.return_value = False

        result = paster._copy_to_clipboard("test text")

        assert result is False


# ------------------------------------------------------------------
# Task 7.6: _simulate_cmd_v creates key down + key up with Cmd flag
# ------------------------------------------------------------------


def test_simulate_cmd_v_success(paster):
    with patch("note_taker.paster.Quartz") as mock_quartz:
        mock_quartz.CGEventCreateKeyboardEvent.return_value = MagicMock()

        result = paster._simulate_cmd_v()

        assert result is True
        assert mock_quartz.CGEventCreateKeyboardEvent.call_count == 2
        assert mock_quartz.CGEventSetFlags.call_count == 2
        assert mock_quartz.CGEventPost.call_count == 2


# ------------------------------------------------------------------
# Task 7.7: _simulate_cmd_v returns False when CGEvent returns None
# ------------------------------------------------------------------


def test_simulate_cmd_v_failure_key_down(paster):
    with patch("note_taker.paster.Quartz") as mock_quartz:
        mock_quartz.CGEventCreateKeyboardEvent.return_value = None

        result = paster._simulate_cmd_v()

        assert result is False


def test_simulate_cmd_v_failure_key_up(paster):
    with patch("note_taker.paster.Quartz") as mock_quartz:
        mock_quartz.CGEventCreateKeyboardEvent.side_effect = [MagicMock(), None]

        result = paster._simulate_cmd_v()

        assert result is False
        mock_quartz.CGEventPost.assert_not_called()


# ------------------------------------------------------------------
# Task 7.8: _paste_text calls clipboard then Cmd+V in order
# ------------------------------------------------------------------


def test_paste_text_success(paster, mock_state_manager):
    with patch("note_taker.paster.NSPasteboard") as mock_pb_cls, \
         patch("note_taker.paster.Quartz") as mock_quartz:
        mock_pb = MagicMock()
        mock_pb_cls.generalPasteboard.return_value = mock_pb
        mock_pb.setString_forType_.return_value = True
        mock_quartz.CGEventCreateKeyboardEvent.return_value = MagicMock()

        paster._paste_text("Hello world")

        mock_pb.clearContents.assert_called_once()
        mock_pb.setString_forType_.assert_called_once_with("Hello world", "public.utf8-plain-text")
        assert mock_quartz.CGEventPost.call_count == 2
        mock_state_manager.transition_to.assert_not_called()


# ------------------------------------------------------------------
# Task 7.9: clipboard failure → ERROR transition
# ------------------------------------------------------------------


def test_paste_text_clipboard_failure(paster, mock_state_manager):
    with patch("note_taker.paster.NSPasteboard") as mock_pb_cls:
        mock_pb = MagicMock()
        mock_pb_cls.generalPasteboard.return_value = mock_pb
        mock_pb.setString_forType_.return_value = False

        paster._paste_text("Hello world")

        # P-2 fix: paster now recovers to IDLE after ERROR (2 calls)
        assert mock_state_manager.transition_to.call_count == 2
        error_call = mock_state_manager.transition_to.call_args_list[0]
        assert error_call[0][0] == AppState.ERROR
        assert "Clipboard error" in error_call[1]["data"]["message"]
        idle_call = mock_state_manager.transition_to.call_args_list[1]
        assert idle_call[0][0] == AppState.IDLE


# ------------------------------------------------------------------
# Task 7.10: Cmd+V failure → ERROR with helpful message
# ------------------------------------------------------------------


def test_paste_text_cmd_v_failure(paster, mock_state_manager):
    with patch("note_taker.paster.NSPasteboard") as mock_pb_cls, \
         patch("note_taker.paster.Quartz") as mock_quartz:
        mock_pb = MagicMock()
        mock_pb_cls.generalPasteboard.return_value = mock_pb
        mock_pb.setString_forType_.return_value = True
        mock_quartz.CGEventCreateKeyboardEvent.return_value = None

        paster._paste_text("Hello world")

        # P-2 fix: paster now recovers to IDLE after ERROR (2 calls)
        assert mock_state_manager.transition_to.call_count == 2
        error_call = mock_state_manager.transition_to.call_args_list[0]
        assert error_call[0][0] == AppState.ERROR
        assert "Couldn't paste" in error_call[1]["data"]["message"]
        assert "clipboard" in error_call[1]["data"]["message"].lower()
        idle_call = mock_state_manager.transition_to.call_args_list[1]
        assert idle_call[0][0] == AppState.IDLE


# ------------------------------------------------------------------
# Task 7.11: cleanup sets _shutting_down and removes observer
# ------------------------------------------------------------------


def test_cleanup_sets_shutting_down(paster):
    with patch("note_taker.paster.NSNotificationCenter") as mock_nc_cls:
        mock_nc = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_nc

        paster.cleanup()

        assert paster._shutting_down is True
        mock_nc.removeObserver_name_object_.assert_called_once()


# ------------------------------------------------------------------
# Task 7.12: _shutting_down = True → handleStateChanged_ returns early
# ------------------------------------------------------------------


def test_shutting_down_skips_paste(paster):
    paster._shutting_down = True
    notif = _make_notification({
        "old": AppState.TRANSCRIBING.value,
        "new": AppState.IDLE.value,
        "text": "hello world",
    })
    with patch.object(paster, "_paste_text") as mock_paste:
        paster.handleStateChanged_(notif)
        mock_paste.assert_not_called()


# ------------------------------------------------------------------
# Task 7.13: notification.userInfo() returning None → no crash
# ------------------------------------------------------------------


def test_none_userinfo_no_crash(paster):
    notif = MagicMock()
    notif.userInfo.return_value = None

    paster.handleStateChanged_(notif)  # Should not raise
