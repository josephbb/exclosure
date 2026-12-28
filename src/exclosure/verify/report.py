"""Show the outcome of each check to a person."""

from exclosure.colors import DIM, GREEN, RED, colored, visible
from exclosure.core.errors import ExclosureError
from exclosure.core.project import Project
from exclosure.verify.checks import FAILED, NOT_CHECKED, PASSED, Result, check_sealed_data, failures

_COLORS = {PASSED: GREEN, FAILED: RED, NOT_CHECKED: DIM}


def print_results(results: list[Result]) -> None:
    for result in results:
        status = colored(f"{result.status:<12}", _COLORS[result.status])
        # A message can name a file, and an agent could choose a name that fakes a passed check.
        print(f"{status} {result.requirement:<6} {visible(result.message)}")
        if result.status == FAILED:
            print(f"{'':<19} Next step: {visible(result.next_step)}")


def print_verdict(results: list[Result]) -> None:
    failed = len(failures(results))
    print(
        colored(f"\n{failed} check(s) failed." if failed else "\nNo check failed.", RED if failed else GREEN)
    )


def require_sealed_data(project: Project, consequence: str, requirement: str) -> None:
    """Stop, and say what did not happen, if the sealed data fail a check."""
    problems = failures(check_sealed_data(project))
    if problems:
        print_results(problems)
        raise ExclosureError(
            f"{consequence}, because the sealed data failed a check.",
            "Resolve the failures above, then try again.",
            requirement,
        )
