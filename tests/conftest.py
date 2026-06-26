"""Shared test fixtures for Note Taker tests."""

import sys
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Stub out pyobjc-framework-AVFoundation so tests run on machines where the
# framework is not installed (e.g., CI or the test Python environment).
# Using MagicMock() as the module so any attribute access returns a mock
# rather than AttributeError.
# This must happen before any note_taker module is imported.
# ---------------------------------------------------------------------------
if "AVFoundation" not in sys.modules:
    sys.modules["AVFoundation"] = MagicMock()

if "whisper" not in sys.modules:
    sys.modules["whisper"] = MagicMock()

if "Quartz" not in sys.modules:
    sys.modules["Quartz"] = MagicMock()

from note_taker.state import AppState, StateManager


@pytest.fixture
def mock_notification_center():
    """Provide a mocked NSNotificationCenter for tests that don't need real notifications.

    Note: this patches note_taker.state.NSNotificationCenter only.
    Tests for Transcriber must separately patch note_taker.transcriber.NSNotificationCenter
    since Transcriber imports NSNotificationCenter directly from Foundation.
    """
    with patch("note_taker.state.NSNotificationCenter") as mock_cls:
        mock_center = MagicMock()
        mock_cls.defaultCenter.return_value = mock_center
        yield mock_center


@pytest.fixture
def state_manager(mock_notification_center):
    """Provide a StateManager with mocked notifications, starting in LOADING."""
    return StateManager()


@pytest.fixture
def idle_state_manager(state_manager):
    """Provide a StateManager already transitioned to IDLE."""
    state_manager.transition_to(AppState.IDLE)
    return state_manager
