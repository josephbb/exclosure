"""Compare a project's files with someone else's originals, which are sealed in data/raw/.

This reports facts and changes nothing. The list of originals comes from an agent, so
each entry is checked against the sealed files, and each gap is shown.
"""

import csv
import io
import json
import math
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, DecimalException, InvalidOperation, Underflow, localcontext
from difflib import unified_diff
from itertools import zip_longest
from pathlib import Path

from exclosure.adapters.languages import language_of
from exclosure.core.errors import ExclosureError
from exclosure.core.manifest import hash_file, list_entries, sealed_files
from exclosure.core.origins import ORIGINS_FILE, PROBLEMS_FILE, read_origins
from exclosure.core.project import OUTPUTS, Project
from exclosure.verify.report import require_sealed_data

IDENTICAL, CHANGED, NO_ORIGINAL = "identical", "changed", "no stated original"
WRONG_ORIGINAL, DIFFERENT, MISSING = "wrong original", "different", "not made yet"

# An original with one of these endings is a script, and should have a counterpart.
_SCRIPTS = {
    ".r", ".rmd", ".qmd", ".rnw", ".py", ".ipynb", ".jl", ".m", ".do", ".ado", ".sas", ".sps", ".sh",
    ".stan", ".jags", ".bugs", ".sql", ".c", ".cpp",
}  # fmt: skip
_TRIED = "scratch/results"


@dataclass(frozen=True)
class Finding:
    """What the comparison found out about one file."""

    name: str
    status: str
    detail: str = ""


@dataclass(frozen=True)
class Audit:
    code: list[Finding]
    # Original scripts that no file in src/ came from, and lines that went missing.
    left_out: list[Finding]
    results: list[Finding]
    sealed_count: int
    # Results that nobody paired with an original.
    unpaired_results: int


def audit_project(project: Project) -> Audit:
    """Compare every file in src/, and every result that has a stated original."""
    sealed = _require_original(project)
    origins = read_origins(project)
    code = _code_files(project)
    known = {entry["sha256"]: path for path, entry in sealed.items()}
    used = Counter(original for name in code for original in origins.get(name, ()))
    copies = {name: known.get(hash_file(project.root / name)) for name in code}
    outputs = [
        str(path.relative_to(project.root)) for folder in OUTPUTS for path in list_entries(project.root / folder)
        if path.name != ".gitkeep"
    ]  # fmt: skip
    paired = {name: stated for name, stated in origins.items() if _is_output(name)}
    return Audit(
        code=[
            _compare_code(project, name, origins.get(name, ()), copies[name], sealed, used) for name in code
        ],
        left_out=_find_left_out(project, origins, code, set(copies.values()), sealed, used),
        results=[_compare_result(project, name, stated, sealed) for name, stated in sorted(paired.items())],
        sealed_count=len(sealed),
        unpaired_results=len(set(outputs) - set(paired)),
    )


def show_changes(project: Project, name: str) -> list[str]:
    """Return the line-by-line changes from a file's stated originals."""
    sealed = _require_original(project)
    path = project.root / name
    if name not in _code_files(project) and not (_is_output(name) and path.is_file()):
        raise ExclosureError(f"{name} is not a file in src/ or a result.", "Give its path in the project.")
    stated = read_origins(project).get(name, ())
    if not stated:
        raise ExclosureError(f"{name} has no stated original.", f"Add it to {ORIGINS_FILE}.")
    before = [line for original in stated for line in _require_text(_sealed_path(project, original, sealed))]
    return list(unified_diff(before, _require_text(path), ", ".join(stated), name, lineterm=""))


def _require_original(project: Project) -> dict[str, dict]:
    """Return the sealed files by path, once they are known to be as the user sealed them (AUD-1)."""
    require_sealed_data(project, "The audit did not start", "AUD-1")
    sealed = {entry["path"].removeprefix("data/raw/"): entry for entry in sealed_files(project)}
    if not sealed:
        raise ExclosureError(
            "There is no original to compare with.", "Seal it first with 'exclosure data add'.", "AUD-1"
        )
    return sealed


def _code_files(project: Project) -> list[str]:
    """Return every file in src/, except the two that describe the audit itself."""
    ignored = {ORIGINS_FILE, PROBLEMS_FILE}
    names = [path.relative_to(project.root) for path in list_entries(project.root / "src")]
    return [
        str(name) for name in names
        if str(name) not in ignored and name.name != ".gitkeep" and "__pycache__" not in name.parts
    ]  # fmt: skip


def _compare_code(
    project: Project, name: str, stated: tuple[str, ...], copy_of: str | None, sealed: dict, used: Counter
) -> Finding:
    path = project.root / name
    if path.is_symlink():
        return Finding(name, NO_ORIGINAL, "It is a link.")
    if copy_of and (not stated or copy_of in stated):
        is_data = Path(copy_of).suffix.lower() not in _SCRIPTS
        return Finding(name, IDENTICAL, f"{copy_of}{' (not a script)' if is_data else ''}")
    if not stated:
        is_main = name == language_of(project).main_script
        return Finding(name, NO_ORIGINAL, "Exclosure's main script, which runs the others" if is_main else "")
    unknown = [original for original in stated if original not in sealed]
    if unknown:
        return Finding(name, WRONG_ORIGINAL, f"{', '.join(unknown)} is not sealed")
    lines = _read_lines(path)
    originals = [_read_lines(_sealed_path(project, original, sealed)) for original in stated]
    if lines is None or None in originals:
        return Finding(name, CHANGED, f"{', '.join(stated)} (not text, so not compared by line)")
    if len(stated) == 1 and used[stated[0]] == 1:
        added, removed = _count_changes(originals[0], lines)
        count = f"+{added} -{removed} lines" if added or removed else "no line of code"
    else:
        # Files were split or merged, so the order of the lines says nothing.
        extra = Counter(lines) - Counter(line for original in originals for line in original)
        count = f"{_count(extra)} lines are not in its originals"
    return Finding(name, CHANGED, f"{', '.join(stated)} ({count})")


def _find_left_out(
    project: Project, origins: dict, code: list[str], copied: set[str | None], sealed: dict, used: Counter
) -> list[Finding]:
    """Find original scripts that are missing from src/, or missing in part (AUD-3)."""
    found = []
    for original in sorted(sealed):
        if Path(original).suffix.lower() not in _SCRIPTS or original in copied:
            continue
        users = [name for name in code if original in origins.get(name, ())]
        if not users:
            found.append(Finding(original, "no counterpart"))
        elif len(users) > 1 or any(len(origins[name]) > 1 for name in users):
            lines = _read_lines(_sealed_path(project, original, sealed))
            kept = Counter(line for name in users for line in _read_lines(project.root / name) or [])
            lost = _count(Counter(lines or []) - kept)
            if lost:
                found.append(
                    Finding(original, "partly missing", f"{lost} lines are not in {', '.join(users)}")
                )
    return found


def _compare_result(project: Project, name: str, stated: tuple[str, ...], sealed: dict) -> Finding:
    unknown = [original for original in stated if original not in sealed]
    if unknown or len(stated) != 1:
        return Finding(
            name, WRONG_ORIGINAL, f"{', '.join(unknown)} is not sealed" if unknown else "Give one file."
        )
    path, note = project.root / name, stated[0]
    if not path.is_file():
        # Before a build, compare what 'exclosure run' or the agent made.
        path = project.root / _TRIED / Path(name).relative_to(_output_folder(name))
        note += " (tried in scratch/, not built)"
    if path.is_symlink() or not path.is_file():
        return Finding(name, MISSING, stated[0])
    original = _sealed_path(project, stated[0], sealed)
    if hash_file(path) == sealed[stated[0]]["sha256"]:
        return Finding(name, IDENTICAL, note)
    if path.suffix.lower() == original.suffix.lower() == ".csv":
        return Finding(
            name, DIFFERENT, f"{note}: {_compare_tables(_read_table(original), _read_table(path))}"
        )
    return Finding(name, DIFFERENT, f"{note}: compare them yourself")


def _compare_tables(before: list[list[str]], after: list[list[str]]) -> str:
    """Describe how two tables differ, as facts. How much matters is for a person to judge."""
    shapes = [(len(table), max(map(len, table), default=0)) for table in (before, after)]
    if shapes[0] != shapes[1]:
        return "{} rows and {} columns, not {} and {}".format(*shapes[1], *shapes[0])
    pairs = [
        (old, new)
        for old_row, new_row in zip(before, after, strict=True)
        for old, new in zip_longest(old_row, new_row)
        if old != new
    ]
    numbers = [(_number(old), _number(new)) for old, new in pairs]
    changed = [(old, new) for old, new in numbers if old is None or new is None or not _same(old, new)]
    if not changed:
        return "the same values, written differently"
    count = sum(max(map(len, rows)) for rows in zip(before, after, strict=True))
    text = f"{len(changed):,} of {count:,} cells differ"
    numeric = [(old, new) for old, new in changed if old is not None and new is not None]
    if numeric:
        text += _largest_difference(numeric)
    words = len(changed) - len(numeric)
    return text + (f"; {words:,} are not both numbers" if words else "")


def _same(old: Decimal, new: Decimal) -> bool:
    """Return whether two numbers are equal, or are one stored number written with more or fewer digits.

    For example, some programs write 0.1 as 0.1000000000000000056. Whole numbers can be IDs, and
    long ones lose digits when they are stored that way, so those must match exactly.
    """
    if old == new:
        return True
    both_whole = old == old.to_integral_value() and new == new.to_integral_value()
    return not both_whole and float(old) == float(new) != 0


def _largest_difference(pairs: list[tuple[Decimal, Decimal]]) -> str:
    """Keep the count even when an exponent is too large to calculate the difference."""
    with localcontext() as context:
        context.traps[Underflow] = True
        try:
            size, old = max((abs(new - old), old) for old, new in pairs)
            usual = float(size)
            detail = f"; the largest difference is {usual if 0 < usual < math.inf else size:.3g}"
            if not old:
                return detail
            percent = abs(size / old) * 100
            # Avoid rounding a real difference to 0.00% or printing thousands of digits.
            if percent < Decimal("0.005") or percent.adjusted() > 6:
                return f"{detail}, or {percent:.3g}%"
            return f"{detail}, or {percent:.2f}%"
        except DecimalException:
            return "; the largest difference is outside the range of decimal arithmetic"


def _number(text: str | None) -> Decimal | None:
    # A missing cell differs even from an empty one. A float can round distinct IDs to the same value.
    if text is None:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _count_changes(before: list[str], after: list[str]) -> tuple[int, int]:
    """Count the lines that were added and removed, but not empty ones."""
    before, after = ([line for line in lines if line.strip()] for lines in (before, after))
    changes = list(unified_diff(before, after, lineterm="", n=0))[2:]
    return sum(line.startswith("+") for line in changes), sum(line.startswith("-") for line in changes)


def _count(lines: Counter) -> int:
    """Count lines, but not empty ones, which say nothing about where code came from."""
    return sum(number for line, number in lines.items() if line.strip())


def _read_lines(path: Path) -> list[str] | None:
    """Return a file's lines, or None if it is not text."""
    content = path.read_bytes()
    if b"\0" in content:
        return None
    text = _decode(content)
    return (_notebook_code(text) if path.suffix.lower() == ".ipynb" else text).splitlines()


def _notebook_code(text: str) -> str:
    """Return a notebook's code, without the output and layout that change on every run."""
    try:
        notebook = json.loads(text)
        if notebook["nbformat"] < 4:
            return text  # Older notebooks keep their code in another place.
        cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
        return "\n".join("".join(cell["source"]) for cell in cells)
    except (json.JSONDecodeError, KeyError, TypeError, RecursionError):
        return text  # An unusual notebook. Its raw contents show more changes, never fewer.


def _read_table(path: Path) -> list[list[str]]:
    return list(csv.reader(io.StringIO(_decode(path.read_bytes()), newline="")))


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:  # Older files are often in this encoding, which reads any byte.
        return content.decode("latin-1")


def _require_text(path: Path) -> list[str]:
    lines = _read_lines(path)
    if lines is None:
        raise ExclosureError(f"{path.name} is not text.", "Open both files to compare them.")
    return lines


def _sealed_path(project: Project, original: str, sealed: dict) -> Path:
    if original not in sealed:
        raise ExclosureError(f"{original} is not sealed.", f"Correct {ORIGINS_FILE}.", "AUD-1")
    return project.raw / original


def _is_output(name: str) -> bool:
    return _output_folder(name) is not None


def _output_folder(name: str) -> str | None:
    return next((folder for folder in OUTPUTS if Path(name).is_relative_to(folder)), None)
