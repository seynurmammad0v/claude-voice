"""Tests for note_taker.errors module."""

import pytest

from note_taker.errors import NoteTakerError


class TestNoteTakerError:
    def test_instantiation_with_message_and_action(self):
        err = NoteTakerError("Mic not found", "Check System Preferences")
        assert err.message == "Mic not found"
        assert err.action == "Check System Preferences"

    def test_str_format(self):
        err = NoteTakerError("Transcription failed", "Retry recording")
        assert str(err) == "Transcription failed — Retry recording"

    def test_is_exception_subclass(self):
        assert issubclass(NoteTakerError, Exception)

    def test_raise_and_catch(self):
        with pytest.raises(NoteTakerError) as exc_info:
            raise NoteTakerError("Test error", "Test action")
        assert exc_info.value.message == "Test error"
        assert exc_info.value.action == "Test action"

    def test_catch_as_exception(self):
        """NoteTakerError can be caught at thread boundaries as generic Exception."""
        try:
            raise NoteTakerError("Thread error", "Restart thread")
        except Exception as e:
            assert isinstance(e, NoteTakerError)
            assert e.message == "Thread error"
