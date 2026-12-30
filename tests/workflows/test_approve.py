"""Approve code, and try to pass off code that nobody approved."""

import shutil
import subprocess
import sys

import pytest
from conftest import in_terminal, make_key

from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.verify.checks import FAILED, NOT_CHECKED, PASSED, check_project
from exclosure.workflows.approve import approve_code, current_approval
from exclosure.workflows.build import build_project
from exclosure.workflows.new import create_project


@pytest.fixture(autouse=True)
def git_identity(monkeypatch):
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "T")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "t@example.org")


def git(project, *arguments):
    subprocess.run(["git", *arguments], cwd=project.root, check=True, capture_output=True)


def commit(project, code="x = 1\n"):
    (project.root / "src" / "main.py").write_text(code)
    git(project, "add", ".")
    git(project, "commit", "-m", f"write {code.strip()}")


def approve(project, reason="Ready"):
    return approve_code(project, lambda changes: reason)


def outcome(project, trusted_key=None):
    results = [r for r in check_project(project, trusted_key) if r.requirement.startswith("APR")]
    return [(result.requirement, result.status) for result in results]


def test_apr_1_to_3_an_approval_covers_one_version(project):
    commit(project)
    assert outcome(project) == [("APR-3", NOT_CHECKED)]
    approval = approve(project, "First version")
    assert (approval.name, approval.reason) == ("approved/0001", "First version")
    assert outcome(project) == [("APR-3", PASSED)]
    (project.root / "src" / "main.py").write_text("x = 2\n")
    assert outcome(project) == [("APR-3", FAILED)]
    commit(project, "x = 2\n")
    assert outcome(project) == [("APR-3", FAILED)] and current_approval(project) is None
    assert approve(project).name == "approved/0002"
    assert outcome(project) == [("APR-3", PASSED)]


def test_other_files_can_change_after_an_approval(project):
    commit(project)
    approve(project)
    readme = project.root / "README.md"
    readme.write_text(readme.read_text() + "more")
    (project.root / "manuscript" / "main.tex").write_text("text")
    git(project, "add", ".")
    git(project, "commit", "-m", "text")
    assert current_approval(project) is not None


def test_apr_2_an_approval_by_another_key_does_not_count(project, home):
    commit(project)
    other = make_key(home / "other")
    git(project, "-c", "gpg.format=ssh", "tag", "-u", str(other), "-m", "x", "approved/0001")
    assert outcome(project) == [("APR-2", FAILED)]
    with pytest.raises(ExclosureError, match="not a valid approval"):
        current_approval(project)


@pytest.mark.parametrize("options", [["-a", "-m", "x"], []])
def test_apr_2_an_unsigned_tag_does_not_count(project, options):
    commit(project)
    git(project, "tag", "--no-sign", *options, "approved/0001")
    assert outcome(project)[0][1] == FAILED


def test_apr_2_an_old_approval_cannot_be_moved_or_renamed(project):
    commit(project)
    approve(project)
    commit(project, "x = 2\n")
    git(project, "update-ref", "refs/tags/approved/0002", "refs/tags/approved/0001")
    assert outcome(project) == [("APR-2", FAILED)]


def test_apr_2_a_manifest_signature_is_not_an_approval(project):
    commit(project)
    signature = (project.root / "records" / "manifests" / "0001.json.sig").read_text()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project.root, capture_output=True, text=True)
    content = f"object {head.stdout.strip()}\ntype commit\ntag approved/0001\ntagger T <t@e.org> 1 +0000\n\nx\n{signature}"
    made = subprocess.run(
        ["git", "mktag"], cwd=project.root, input=content, capture_output=True, text=True, check=True
    )
    git(project, "update-ref", "refs/tags/approved/0001", made.stdout.strip())
    assert outcome(project) == [("APR-2", FAILED)]


def test_apr_4_the_signer_sees_every_change(project):
    commit(project)
    approve(project)
    commit(project, "x = 2\n")
    commit(project, "x = 3\n")
    seen = []
    assert approve_code(project, seen.append) is None  # The answer is None, so nothing is approved.
    assert "Since approved/0001" in seen[0] and "x = 2" in seen[0] and "x = 3" in seen[0]
    assert "x = 1" not in seen[0] and "src/main.py" in seen[0]
    assert current_approval(project) is None


def test_apr_7_without_git_approvals_are_not_checked(project):
    shutil.rmtree(project.root / ".git")
    assert outcome(project) == [("APR-7", NOT_CHECKED)]


def test_bld_2_unapproved_code_is_not_built(project):
    commit(project)
    with pytest.raises(ExclosureError) as caught:
        build_project(project)
    assert caught.value.requirement == "BLD-2"


def test_a_project_without_data_can_be_approved(home):
    project = create_project(home / "simulation", None, ask=False)
    commit(project)
    approve(project)
    assert [r.message for r in check_project(project) if r.status == FAILED] == []
    assert outcome(project) == [("APR-3", PASSED)]


def test_agents_cannot_approve(project, monkeypatch):
    commit(project)
    monkeypatch.setenv("EXCLOSURE_SESSION", "1")
    with pytest.raises(ExclosureError, match="cannot approve"):
        approve(project)


def test_a_trusted_key_checks_approvals_too(project, home):
    commit(project)
    approve(project)
    own = load_machine().signing_key
    assert outcome(project, own.with_name(own.name + ".pub")) == [("APR-3", PASSED)]
    other = make_key(home / "other")
    assert outcome(project, other.with_name("other.pub")) == [("APR-2", FAILED)]


def test_apr_6_the_signer_is_reminded_to_push(project):
    commit(project)
    result = subprocess.run(
        [sys.executable, "-m", "exclosure.cli", "approve", "--reason", "Ready"],
        cwd=project.root, capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    assert result.returncode == 0 and "git push origin approved/0001" in result.stdout


def test_the_changes_have_colors_but_cannot_hide_text(project):
    commit(project)
    (project.root / "src" / "main.py").write_text("x = 1\ny = 2\n")
    git(project, "commit", "-a", "-m", "add y\033[8m and more")
    command = [sys.executable, "-m", "exclosure.cli", "approve", "--reason", "Ready"]
    shown = in_terminal(command, project.root, {"TERM": "xterm-256color"})
    assert "\033[1m  " in shown and "\033[32m+" in shown and "\033[32mApproved commit" in shown
    assert "\033[8m" not in shown and "add y\\x1b[8m and more" in shown
