"""The one error type that Exclosure shows to users."""


class ExclosureError(Exception):
    """A problem that stops a command.

    Every message names a requirement in docs/standard.md, when one applies, and
    says what to do next (VER-8).
    """

    def __init__(self, message: str, next_step: str, requirement: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.next_step = next_step
        self.requirement = requirement

    def __str__(self) -> str:
        label = f"[{self.requirement}] " if self.requirement else ""
        return f"{label}{self.message}\n  Next step: {self.next_step}"
