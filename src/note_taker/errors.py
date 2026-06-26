"""Error types for Note Taker."""


class NoteTakerError(Exception):
    """Base error for Note Taker operations.

    Carries a human-readable message and a suggested action,
    designed to be caught at thread boundaries and surfaced to the user.
    """

    def __init__(self, message: str, action: str) -> None:
        super().__init__(message)
        self.message = message
        self.action = action

    def __str__(self) -> str:
        return f"{self.message} — {self.action}"
