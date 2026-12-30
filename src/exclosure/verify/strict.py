"""Evidence a reviewer needs when checking a published result."""

from exclosure.verify.checks import NOT_CHECKED, PASSED, Result

# RAW-7 requires a backup the reader cannot see. VER-4 requires executing code, which a
# read-only verification must never start on its own.
_SEPARATE = {"RAW-7", "VER-4"}
_REQUIRED = {"PRJ-1", "RAW-2", "RAW-3", "RAW-4", "RAW-6", "SIG-1", "SIG-3", "SIG-5", "APR-3", "VER-5", "VER-10"}


def incomplete_checks(results: list[Result]) -> list[str]:
    """Require affirmative evidence even when no check reported a mismatch (VER-11)."""
    passed = {item.requirement for item in results if item.status == PASSED}
    unchecked = {item.requirement for item in results if item.status == NOT_CHECKED}
    return sorted((_REQUIRED - passed) | (unchecked - _SEPARATE))
