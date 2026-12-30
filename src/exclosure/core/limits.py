"""How much of the computer a sandboxed program can use.

A project and a template both describe this in the same way:

    [limits]
    memory = "16G"
    processes = 500
"""

import json
import re
from dataclasses import dataclass

from exclosure.core.errors import ExclosureError

# A whole number of kibibytes, mebibytes, gibibytes or tebibytes, in nono's own notation.
_MEMORY = re.compile(r"[1-9][0-9]{0,5}[KMGT]")


@dataclass(frozen=True)
class Limits:
    """The most that a program can use, together with everything that it starts."""

    memory: str = ""  # Empty means no limit.
    processes: int = 0  # Zero means no limit. Each thread counts as well.

    def __bool__(self) -> bool:
        return bool(self.memory or self.processes)

    def __str__(self) -> str:
        parts = [f"{self.memory} of memory"] if self.memory else []
        parts += [f"{self.processes} processes"] if self.processes else []
        return " and ".join(parts) or "no limit"

    def to_toml(self) -> list[str]:
        """Return the lines of a [limits] table."""
        return ["[limits]", f"memory = {json.dumps(self.memory)}", f"processes = {self.processes}"]


def parse_limits(table: object, source: str) -> Limits:
    """Check a [limits] table. Without one, there is no limit."""
    values = {} if table is None else table
    if not isinstance(values, dict) or values.keys() - {"memory", "processes"}:
        raise _invalid(source, "[limits] can contain only memory and processes")
    memory, processes = values.get("memory", ""), values.get("processes", 0)
    if not isinstance(memory, str) or (memory and not _MEMORY.fullmatch(memory)):
        raise _invalid(source, 'memory must be a number and one of K, M, G or T, such as "16G"')
    # Python counts true and false as numbers.
    if not isinstance(processes, int) or isinstance(processes, bool) or processes < 0:
        raise _invalid(source, "processes must be a whole number, or 0 for no limit")
    return Limits(memory, processes)


def _invalid(source: str, reason: str) -> ExclosureError:
    return ExclosureError(f"{source} is not valid: {reason}.", "Correct the file.", "LIM-3")
