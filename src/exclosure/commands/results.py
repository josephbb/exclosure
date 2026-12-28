"""The commands that run the project's code."""

import argparse
import re
from dataclasses import astuple
from pathlib import Path

from exclosure.colors import BOLD, GREEN, RED, colored, visible
from exclosure.core.origins import ORIGINS_FILE
from exclosure.core.project import Project, find_project
from exclosure.questions import ask, ask_yes_or_no
from exclosure.verify.report import require_sealed_data
from exclosure.workflows.approve import approve_code, current_approval, require_committed
from exclosure.workflows.audit import IDENTICAL, Finding, audit_project, show_changes
from exclosure.workflows.build import build_project
from exclosure.workflows.run import run_code
from exclosure.workflows.sandbox import refuse_inside_session

_DIFF_COLORS = {"+": GREEN, "-": RED}
# The lines in a list of changes, such as "  babb44c  2026-12-28  Ana: Fit" and " src/main.py | 5 +++--".
_COMMIT_LINE = re.compile(r"  [0-9a-f]{7,}  ")
_FILE_LINE = re.compile(r"( .+\| +\d+ )(\+*)(-*)")


def add_result_commands(commands: argparse._SubParsersAction) -> None:
    run = commands.add_parser("run", help="try the code; it can write only to scratch/")
    run.add_argument(
        "arguments", nargs=argparse.REMAINDER, metavar="SCRIPT",
        help="a script and its arguments (the project's main script, unless you give another)",
    )  # fmt: skip
    run.set_defaults(run=_run)

    approve = commands.add_parser("approve", help="sign the committed code, once you have read it")
    approve.add_argument("--reason", help="why this version is ready; approves without asking")
    approve.set_defaults(run=_approve)

    build = commands.add_parser("build", help="produce results/ from approved code, and record how")
    build.set_defaults(run=_build)

    audit = commands.add_parser("audit", help="compare the project with someone else's original")
    audit.add_argument("file", nargs="?", help="show this file's changes, line by line")
    audit.set_defaults(run=_audit)


def _run(arguments: argparse.Namespace) -> int:
    return run_code(find_project(Path.cwd()), arguments.arguments)


def _approve(arguments: argparse.Namespace) -> int:
    return 0 if _ask_approval(find_project(Path.cwd()), arguments.reason) else 1


def _build(arguments: argparse.Namespace) -> int:
    refuse_inside_session("build the results")
    project = find_project(Path.cwd())
    require_sealed_data(project, "The build did not start", "BLD-1")
    require_committed(project)
    if current_approval(project) is None and not _ask_approval(project):
        return 1
    build_project(project)
    return 0


def _audit(arguments: argparse.Namespace) -> int:
    project = find_project(Path.cwd())
    if arguments.file:
        for line in show_changes(project, arguments.file):
            print(colored(visible(line), _DIFF_COLORS.get(line[:1], "")))
        return 0
    audit = audit_project(project)
    print(f"The original: {audit.sealed_count:,} sealed files, all as you received them.")
    _print_findings("Files in src/", audit.code)
    _print_findings("Original scripts that are left out", audit.left_out)
    _print_findings("Results", audit.results)
    if audit.unpaired_results:
        print(f"  {audit.unpaired_results:,} other result(s) have no stated original.")
    print("\nTo see a file's changes: exclosure audit FILE")
    print(
        f"An agent wrote {ORIGINS_FILE}, which says what to compare. This checked it against the sealed files."
    )
    return 0


def _print_findings(title: str, findings: list[Finding]) -> None:
    print(f"\n{title}")
    width = max((len(finding.name) for finding in findings), default=0)
    for name, status, detail in map(astuple, findings):
        padded = colored(f"{status:<18}", "" if status == IDENTICAL else BOLD)
        print(f"  {visible(name):<{width}}  {padded}  {visible(detail)}".rstrip())
    if not findings:
        print("  none")


def _color_change(line: str) -> str:
    """Color one line of the list of changes, which Git lays out."""
    file = _FILE_LINE.fullmatch(line)
    if file:
        name, added, removed = file.groups()
        return name + colored(added, GREEN) + colored(removed, RED)
    return colored(line, BOLD) if _COMMIT_LINE.match(line) else line


def _ask_approval(project: Project, reason: str | None = None) -> bool:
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
