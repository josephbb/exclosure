"""Compare a project with someone else's original, and try to hide changes from the audit."""

import json
import subprocess
import sys

import pytest
from conftest import DESCRIPTION

from exclosure.core.errors import ExclosureError
from exclosure.core.origins import ORIGINS_FILE
from exclosure.workflows.audit import audit_project, show_changes
from exclosure.workflows.data import add_files

CLEAN = "cats <- read.csv('C:/cats.csv')\ncats <- cats[cats$days < 40, ]\n\nprint(cats)\n"
MODEL = "fit <- lm(days ~ black, cats)\nsummary(fit)\n"


@pytest.fixture
def check(project, home):
    """Return a project with a sealed original that holds two scripts, a table and data."""
    original = home / "theirs"
    for name, content in {
        "clean.R": CLEAN, "model.R": MODEL, "cats.csv": "id,days\n1,10\n", "README.md": "Run it.\n",
        "output/table.csv": 'group,mean\na,1.50\nb,2.0\nc,NA\n', "output/plot.png": "\0one",
    }.items():  # fmt: skip
        (original / name).parent.mkdir(parents=True, exist_ok=True)
        (original / name).write_text(content)
    add_files(project, [original], DESCRIPTION)
    return project


def write(project, name, content):
    path = project.root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def state_origins(project, text):
    write(project, ORIGINS_FILE, text)


def found(findings):
    return {finding.name: (finding.status, finding.detail) for finding in findings}


def test_identical_and_changed_files_are_told_apart(check):
    write(check, "src/clean.R", CLEAN.replace("C:/", "data/raw/theirs/"))
    write(check, "src/model.R", MODEL)
    state_origins(check, '"src/clean.R" = "theirs/clean.R"\n"src/model.R" = "data/raw/theirs/model.R"\n')
    audit = audit_project(check)
    code = found(audit.code)
    assert code["src/clean.R"] == ("changed", "theirs/clean.R (+1 -1 lines)")
    assert code["src/model.R"] == ("identical", "theirs/model.R")
    assert audit.left_out == []
    changes = show_changes(check, "src/clean.R")
    assert "-cats <- read.csv('C:/cats.csv')" in changes
    assert "+cats <- read.csv('data/raw/theirs/cats.csv')" in changes


def test_aud_1_only_intact_sealed_files_count_as_the_original(check):
    write(check, "src/clean.R", CLEAN)
    path = check.raw / "theirs" / "clean.R"
    path.chmod(0o644)
    path.write_text(CLEAN + "# changed\n")
    with pytest.raises(ExclosureError, match="audit did not start"):
        audit_project(check)
    with pytest.raises(ExclosureError, match="audit did not start"):
        show_changes(check, "src/clean.R")


@pytest.mark.parametrize(
    "stated",
    ["theirs/nothing.R", "../../src/other.R", "/etc/hosts", "theirs/../../../src/other.R", "theirs", ""],
)
def test_aud_1_a_file_that_is_not_sealed_is_not_an_original(check, stated):
    # The agent could otherwise write its own "original", and match it perfectly.
    write(check, "src/other.R", "evil()\n")
    write(check, "src/clean.R", "evil()\n")
    state_origins(check, f'"src/clean.R" = "{stated}"\n')
    assert found(audit_project(check).code)["src/clean.R"][0] == "wrong original"
    with pytest.raises(ExclosureError, match="is not sealed"):
        show_changes(check, "src/clean.R")


def test_aud_2_a_file_without_an_original_is_always_listed(check):
    for name in (
        "src/new.R",
        "src/audit/hidden.R",
        "src/audit/deep/origins.toml",
        "src/.hidden.R",
        "src/data.csv",
    ):
        write(check, name, "x\n")
    (check.root / "src" / "link.R").symlink_to("new.R")
    code = found(audit_project(check).code)
    for name in (
        "src/new.R",
        "src/audit/hidden.R",
        "src/audit/deep/origins.toml",
        "src/.hidden.R",
        "src/data.csv",
    ):
        assert code[name][0] == "no stated original"
    assert code["src/link.R"] == ("no stated original", "It is a link.")
    assert "main script" in code["src/main.py"][1]


def test_aud_2_naming_the_wrong_original_shows_the_difference(check):
    write(check, "src/clean.R", CLEAN)
    write(check, "src/evil.R", "a()\nb()\nc()\n")
    state_origins(check, '"src/evil.R" = "theirs/model.R"\n"src/clean.R" = "theirs/model.R"\n')
    code = found(audit_project(check).code)
    assert code["src/evil.R"] == ("changed", "theirs/model.R (3 lines are not in its originals)")
    # An exact copy of one script does not pass as another.
    assert code["src/clean.R"][0] == "changed"


def test_aud_3_scripts_that_are_left_out_are_listed(check):
    write(check, "src/clean.R", CLEAN)
    assert found(audit_project(check).left_out) == {"theirs/model.R": ("no counterpart", "")}


def test_aud_3_lines_lost_in_a_split_or_merge_are_counted(check):
    first, second = CLEAN.split("\n\n")
    write(check, "src/one.R", first + "\n")
    write(check, "src/two.R", MODEL + "extra()\n")
    origins = '"src/one.R" = "theirs/clean.R"\n"src/two.R" = ["theirs/clean.R", "theirs/model.R"]\n'
    state_origins(check, origins)
    audit = audit_project(check)
    assert "0 lines are not in" in found(audit.code)["src/one.R"][1]
    assert "1 lines are not in" in found(audit.code)["src/two.R"][1]
    lost = found(audit.left_out)
    assert lost == {"theirs/clean.R": ("partly missing", "1 lines are not in src/one.R, src/two.R")}
    write(check, "src/two.R", MODEL + second)
    assert audit_project(check).left_out == []


@pytest.mark.parametrize(
    ("table", "status", "detail"),
    [
        ("group,mean\na,1.50\nb,2.0\nc,NA\n", "identical", ""),
        ("group,mean\r\na,1.5\r\nb,2\r\nc,NA\r\n", "different", "the same values, written differently"),
        ("group,mean\na,1.50\nb,2.5\nc,NA\n", "different", "1 of 8 cells differ; the largest difference is 0.5, or 25.00%"),
        ("group,mean\na,1.50\nb,2.0\nc,3\n", "different", "1 of 8 cells differ; 1 are not both numbers"),
        ("group,mean\na,1.50\nb,2.0\n", "different", "3 rows and 2 columns, not 4 and 2"),
        ("group,mean\na,1.50\nb,2.0,9\nc,NA\n", "different", "4 rows and 3 columns, not 4 and 2"),
        ("", "different", "0 rows and 0 columns, not 4 and 2"),
    ],
)  # fmt: skip
def test_results_are_compared_with_the_authors_own(check, table, status, detail):
    write(check, "results/table.csv", table)
    write(check, "results/plot.png", "\0two")
    write(check, "results/more.csv", "x\n")
    state_origins(
        check,
        '"results/table.csv" = "theirs/output/table.csv"\n"results/plot.png" = "theirs/output/plot.png"\n',
    )
    audit = audit_project(check)
    results = found(audit.results)
    assert results["results/table.csv"][0] == status and results["results/table.csv"][1].endswith(detail)
    assert results["results/plot.png"][1].endswith("compare them yourself")
    assert audit.unpaired_results == 1


@pytest.mark.parametrize(
    ("original", "result", "expected"),
    [
        ("9007199254740992", "9007199254740993", "the largest difference is 1, or 1.11e-14%"),
        ("1.0000000000000001", "1", "the same values, written differently"),
        # numpy.savetxt writes the first, and pandas the second.
        ("1.000000000000000056e-01", "0.1", "the same values, written differently"),
        ("0.1", "0.10000000000000002", "1 of 5 cells differ"),
        ("1e1000000,a", "0,b", "arithmetic; 1 are not both numbers"),
        ("1e-400", "0", "1 of 5 cells differ"),
        ("1e1000000", "0", "outside the range"),
        ("1e-1000000", "1", "outside the range"),
        ("1.00", "1e0", "the same values, written differently"),
        ("1,2,3,4", "1", "3 of 8 cells differ"),
        ("1", "1,2,,", "3 of 8 cells differ"),
    ],
)
def test_csv_comparison_counts_each_value_exactly(project, home, original, result, expected):
    header = "a,b,c,d\n"
    table = home / "table.csv"
    table.write_text(header + original + "\n")
    add_files(project, [table], DESCRIPTION)
    write(project, "results/table.csv", header + result + "\n")
    state_origins(project, '"results/table.csv" = "table.csv"\n')
    assert expected in audit_project(project).results[0].detail


def test_a_result_that_was_only_tried_is_labeled(check):
    state_origins(check, '"results/table.csv" = "theirs/output/table.csv"\n')
    assert found(audit_project(check).results)["results/table.csv"][0] == "not made yet"
    write(check, "scratch/results/table.csv", "group,mean\na,1.50\nb,2.0\nc,NA\n")
    status, detail = found(audit_project(check).results)["results/table.csv"]
    assert status == "identical" and "not built" in detail


@pytest.mark.parametrize(
    "text", ['src/clean.R = "theirs/clean.R"', '"src/x.R" = 1', '"src/x.R" = [1]', '"/etc/x" = "theirs/clean.R"',
             '"src/../exclosure.toml" = "theirs/clean.R"', '"config.toml" = "theirs/clean.R"', "not toml"]
)  # fmt: skip
def test_an_unusable_list_is_explained(check, text):
    state_origins(check, text)
    with pytest.raises(ExclosureError, match="Cannot use src/audit/origins.toml"):
        audit_project(check)


def test_aud_4_an_audit_changes_nothing_and_cannot_control_the_terminal(check):
    write(check, "src/clean.R", CLEAN + "\033[2J\u202e\n")
    write(check, "src/a\033[2Jb.R", "x\n")
    state_origins(check, '"src/clean.R" = "theirs/clean.R"\n')
    before = {path: path.read_bytes() for path in check.root.rglob("*") if path.is_file()}
    for arguments in ([], ["src/clean.R"]):
        command = [sys.executable, "-m", "exclosure.cli", "audit", *arguments]
        done = subprocess.run(command, cwd=check.root, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        assert "\033" not in done.stdout and "\u202e" not in done.stdout and "\\x1b[2J" in done.stdout
    assert {path: path.read_bytes() for path in check.root.rglob("*") if path.is_file()} == before


def notebook(code, output="1", version=4, **extra):
    cells = [
        {"cell_type": "markdown", "source": ["# Title"]},
        {"cell_type": "code", "source": code.splitlines(keepends=True), "outputs": [output]},
    ]
    return json.dumps({"nbformat": version, "cells": cells, **extra})


def test_a_notebook_is_compared_by_its_code(project, home):
    (home / "theirs").mkdir()
    for name in ("a.ipynb", "b.ipynb"):
        (home / "theirs" / name).write_text(notebook("x = 1\ny = 2\n"))
    add_files(project, [home / "theirs"], DESCRIPTION)
    write(project, "src/a.py", "x = 1\ny = 3\n")
    write(project, "src/b.ipynb", notebook("x = 1\ny = 2\n", output="2"))
    state_origins(project, '"src/a.py" = "theirs/a.ipynb"\n"src/b.ipynb" = "theirs/b.ipynb"\n')
    code = found(audit_project(project).code)
    assert code["src/a.py"] == ("changed", "theirs/a.ipynb (+1 -1 lines)")
    assert code["src/b.ipynb"][0] == "changed" and "no line of code" in code["src/b.ipynb"][1]


@pytest.mark.parametrize(
    "hidden",
    [
        notebook("x = 1\n", version=3, worksheets=[{"cells": [{"input": "steal()"}]}]),
        '{"nbformat": 4, "cells": "steal()"}',
        '{"nbformat": 4, "steal()": ' + "[" * 100_000,
        "steal()",
    ],
    ids=["old", "text", "deep", "script"],
)
def test_aud_2_code_cannot_hide_in_an_unusual_notebook(project, home, hidden):
    (home / "theirs").mkdir()
    (home / "theirs" / "a.ipynb").write_text(notebook("x = 1\n"))
    add_files(project, [home / "theirs"], DESCRIPTION)
    write(project, "src/a.ipynb", hidden)
    state_origins(project, '"src/a.ipynb" = "theirs/a.ipynb"\n')
    status, detail = found(audit_project(project).code)["src/a.ipynb"]
    assert status == "changed" and "no line of code" not in detail
    assert "steal()" in "\n".join(show_changes(project, "src/a.ipynb"))


def test_an_audit_needs_an_original(home, project):
    from exclosure.workflows.new import create_project

    with pytest.raises(ExclosureError, match="no original"):
        audit_project(create_project(home / "empty", None, ask=False))
