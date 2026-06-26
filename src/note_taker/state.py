"""Application state management for Note Taker.

All inter-module communication flows through StateManager + NSNotificationCenter.
Only StateManager can change state. Thread-safe via threading.Lock.
"""

import logging
import threading
from enum import Enum

from Foundation import NSNotificationCenter

from note_taker.errors import NoteTakerError

logger = logging.getLogger(__name__)

STATE_CHANGED_NOTIFICATION = "com.note-taker.stateChanged"
_RESERVED_USERINFO_KEYS = frozenset({"old", "new"})


class AppState(Enum):
    """Application states for the Note Taker lifecycle."""

    LOADING = "loading"
    IDLE = "idle"
    RECORDING = "recording"
    TRANSCRIBING = "transcribing"
    ERROR = "error"


ALLOWED_TRANSITIONS: dict[AppState, set[AppState]] = {
    AppState.LOADING: {AppState.IDLE, AppState.ERROR},
    AppState.IDLE: {AppState.RECORDING, AppState.ERROR},
    AppState.RECORDING: {AppState.TRANSCRIBING, AppState.IDLE, AppState.ERROR},
    AppState.TRANSCRIBING: {AppState.IDLE, AppState.ERROR},
    AppState.ERROR: {AppState.IDLE},
}


class StateManager:
    """Thread-safe state machine that posts NSNotifications on transitions.

    Usage:
        sm = StateManager()          # starts in LOADING
        sm.transition_to(AppState.IDLE)
        sm.transition_to(AppState.RECORDING)
    """

    def __init__(self) -> None:
        self._state = AppState.LOADING
        self._lock = threading.RLock()

    @property
    def current(self) -> AppState:
        """Current application state (read-only, thread-safe)."""
        with self._lock:
            return self._state

    def transition_to(self, target: AppState, data: dict | None = None) -> None:
        """Transition to a new state, posting an NSNotification on success.

        Args:
            target: The desired new state.
            data: Optional dict merged into the notification userInfo.

        Raises:
            NoteTakerError: If the transition is not allowed.
        """
        # Validate data keys before acquiring lock to avoid mutating state
        # then raising on bad data (leaves system in inconsistent state)
        if data:
            conflicts = _RESERVED_USERINFO_KEYS & data.keys()
            if conflicts:
                raise NoteTakerError(
                    f"Reserved userInfo keys in data: {conflicts}",
                    "Remove 'old'/'new' keys from the data dict",
                )

        with self._lock:
            old = self._state
            allowed = ALLOWED_TRANSITIONS.get(old, set())

            if target not in allowed:
                raise NoteTakerError(
                    f"Invalid transition: {old.value} → {target.value}",
                    "Check application state before requesting transition",
                )

            self._state = target
            logger.debug("State: %s → %s", old.value, target.value)

            # Post notification inside lock so state change + notification are
            # atomic. This prevents TOCTOU races where another thread changes
            # state between our commit and notification, causing observers to
            # see out-of-order notifications or stale sm.current.
            # Safe because all observers use AppHelper.callAfter() for real
            # work — no observer calls transition_to synchronously.
            user_info = {"old": old.value, "new": target.value}
            if data:
                user_info.update(data)

            center = NSNotificationCenter.defaultCenter()
            center.postNotificationName_object_userInfo_(
                STATE_CHANGED_NOTIFICATION,
                None,
                user_info,
            )
