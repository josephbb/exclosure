"""BLD-14. Keep approval, verification and clean copies on the same paths."""

import pytest
from conftest import commit, git

from exclosure.adapters import git as repository
from exclosure.core.errors import ExclosureError
from exclosure.core.project import PROJECT_CODE
from exclosure.verify.checks import check_project, failures
from exclosure.workflows.approve import current_approval, require_committed
from exclosure.workflows.build import build_project


def test_bld_14_clean_copy_has_only_reviewed_inputs(project, home):
    for name in ["weights.csv", "tests/weights.csv", "inputs/lookup.csv", "notes.txt"]:
        path = project.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("2")
    (project.root / ".gitattributes").write_text("inputs/lookup.csv export-ignore\n")
    commit(project)
    copy = home / "copy"
    repository.copy_commit(project.root, repository.current_commit(project.root), copy, PROJECT_CODE)
    assert (copy / "inputs/lookup.csv").read_text() == "2"
    assert {item.name for item in copy.iterdir()} <= set(PROJECT_CODE)
    assert not (copy / "weights.csv").exists()


def test_bld_14_changing_weights_requires_review(project):
    weights = project.root / "inputs/weights.csv"
    weights.parent.mkdir()
    weights.write_text("2")
    (project.root / "weights.csv").write_text("unreviewed")
    commit(project, """from pathlib import Path
assert not Path("weights.csv").exists()
w = int(Path("inputs/weights.csv").read_text())
Path("results/total").write_text(str(w * 10))
""")
    build_project(project)
    assert (project.root / "results/total").read_text() == "20"
    weights.write_text("3")
    with pytest.raises(ExclosureError, match="BLD-3"):
        require_committed(project)
    git(project, "add", "inputs")
    git(project, "commit", "-m", "Change weights")
    assert current_approval(project) is None
    assert {"APR-3", "VER-10"} <= {item.requirement for item in failures(check_project(project))}
    with pytest.raises(ExclosureError, match="BLD-2"):
        build_project(project)


def test_bld_14_links_are_not_reviewed_files(project, home):
    (project.root / "src/link").symlink_to("main.py")
    with pytest.raises(ExclosureError, match="BLD-14"):
        commit(project)  # The approval refuses, once Git has the commit.
    with pytest.raises(ExclosureError, match="BLD-14"):
        repository.copy_commit(project.root, repository.current_commit(project.root), home / "copy", PROJECT_CODE)
