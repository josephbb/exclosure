"""Ask the signer to approve the project code."""

import re

from exclosure.colors import BOLD, GREEN, RED, colored, visible
from exclosure.core.project import Project
from exclosure.questions import ask, ask_yes_or_no
from exclosure.workflows.approve import approve_code

# The lines in a list of changes, such as "  babb44c  2026-12-28  Ana: Fit" and " src/main.py | 5 +++--".
_COMMIT_LINE = re.compile(r"  [0-9a-f]{7,}  ")
_FILE_LINE = re.compile(r"( .+\| +\d+ )(\+*)(-*)")


def ask_approval(project: Project, reason: str | None = None) -> bool:
    """Ask the signer to approve the project code, and return whether they did."""

    def ask_reason(changes: str) -> str | None:
        print("\n".join(_color_change(visible(line)) for line in changes.split("\n")) + "\n")
        if reason:
            return reason
        if not ask_yes_or_no("Have you read this version, and do you approve it?", default="no"):
            return None
        return ask("Why is it ready? This is kept with the approval")

    approval = approve_code(project, ask_reason)
    if approval is None:
        print("Nothing was approved.")
        return False
    print(colored(f"Approved commit {approval.commit[:7]} as {approval.name}.", GREEN))
    print(f"To keep a copy elsewhere: git push origin {approval.name}\n")
    return True


def _color_change(line: str) -> str:
    """Color one line of the list of changes, which Git lays out."""
    file = _FILE_LINE.fullmatch(line)
    if file:
        name, added, removed = file.groups()
        return name + colored(added, GREEN) + colored(removed, RED)
    return colored(line, BOLD) if _COMMIT_LINE.match(line) else line
