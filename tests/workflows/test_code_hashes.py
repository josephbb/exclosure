"""Swap approved code, and try to hide it from the checks (APR-3, APR-8 to APR-10, VER-13)."""

import hashlib
import json
import subprocess
import zlib

import pytest
from conftest import commit, git

from exclosure.adapters import git as repository
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.verify.checks import FAILED, NOT_CHECKED, PASSED, check_project
from exclosure.verify.rebuild import check_rebuild
from exclosure.verify.strict import incomplete_checks
from exclosure.workflows.approve import approve_code, current_approval
from exclosure.workflows.build import build_project

CODE = 'from pathlib import Path\nPath("results/total").write_text("1")\n'
OTHER_CODE = 'from pathlib import Path\nPath("results/total").write_text("2")\n'


def output_of(project, *arguments):
    return subprocess.run(
        ["git", *arguments], cwd=project.root, check=True, capture_output=True, text=True
    ).stdout


def statuses(project):
    return {result.requirement: result.status for result in check_project(project)}


def forge_collision(project, content):
    """Store other content under the ID of src/main.py, as two files with one SHA-1 hash would do."""
    identifier = output_of(project, "rev-parse", "HEAD:src/main.py").strip()
    stored = project.root / ".git" / "objects" / identifier[:2] / identifier[2:]
    stored.chmod(0o644)
    stored.write_bytes(zlib.compress(b"blob %d\0" % len(content) + content.encode()))
    (project.root / "src" / "main.py").write_text(content)
    assert output_of(project, "cat-file", "blob", identifier) == content


def approve_like_0_1_4(project):
    """Approve the code as Exclosure 0.1.4 did, without the hashes."""
    key = load_machine().signing_key
    repository.sign_tag(project.root, "approved/0001", repository.current_commit(project.root), "Old", key)


def test_apr_8_an_approval_lists_the_hash_of_each_file(project):
    (project.root / "inputs").mkdir()
    (project.root / "inputs" / "größe 1.csv").write_text("2")
    commit(project, CODE)
    signed = output_of(project, "cat-file", "tag", "approved/0001")
    for name in ("src/main.py", "inputs/größe 1.csv", "exclosure.toml"):
        digest = hashlib.sha256((project.root / name).read_bytes()).hexdigest()
        assert f"{digest}  {name}\n" in signed.partition("-----BEGIN SSH SIGNATURE-----")[0]
    assert "README.md" not in signed
    assert statuses(project)["APR-3"] == PASSED and "APR-10" not in statuses(project)


def test_apr_8_two_files_with_one_git_id_are_told_apart(project):
    commit(project, CODE)
    build_project(project)
    forge_collision(project, OTHER_CODE)
    found = statuses(project)
    assert found["APR-3"] == FAILED and found["VER-10"] == FAILED


def test_apr_9_other_code_with_the_same_git_id_never_runs(project):
    commit(project, 'raise SystemExit("approved code")\n')
    forge_collision(project, 'raise SystemExit("other code")\n')
    with pytest.raises(ExclosureError, match="BLD-2"):
        build_project(project)


def test_apr_9_a_clean_copy_checks_the_hashes_itself(project, monkeypatch, capfd):
    commit(project, 'raise SystemExit("approved code")\n')
    approval = current_approval(project)
    forge_collision(project, 'raise SystemExit("other code")\n')
    monkeypatch.setattr("exclosure.workflows.build.require_approved", lambda project: approval)
    with pytest.raises(ExclosureError, match="APR-9"):
        build_project(project)
    assert "other code" not in capfd.readouterr().err


def test_apr_9_a_rebuild_checks_the_hashes_in_the_record(project, monkeypatch):
    commit(project, CODE)
    build_project(project)
    results = check_project(project)
    forge_collision(project, OTHER_CODE)
    monkeypatch.setattr("exclosure.verify.rebuild.check_project", lambda *_: results)
    last = check_rebuild(project)[-1]
    assert last.status == FAILED and "not the ones that were approved" in last.message


def test_apr_10_an_older_approval_is_reported_and_must_be_renewed(project):
    (project.root / "src" / "main.py").write_text(CODE)
    git(project, "add", ".")
    git(project, "commit", "-m", "x")
    approve_like_0_1_4(project)
    found = statuses(project)
    assert found["APR-3"] == PASSED and found["APR-10"] == NOT_CHECKED
    assert "APR-10" in incomplete_checks(check_project(project))
    with pytest.raises(ExclosureError, match="BLD-2"):
        build_project(project)
    seen = []
    assert approve_code(project, lambda changes: seen.append(changes) or "Again").name == "approved/0002"
    assert "approved/0001 does not list a SHA-256 hash" in seen[0]
    build_project(project)
    assert "APR-10" not in statuses(project)


def test_apr_8_a_reason_cannot_add_hashes(project):
    fake = f"Ready\n\nSHA-256 of each approved file:\n{'0' * 64}  src/main.py"
    (project.root / "src" / "main.py").write_text(CODE)
    git(project, "add", ".")
    git(project, "commit", "-m", "x")
    approval = approve_code(project, lambda changes: fake)
    assert approval.files["src/main.py"] == hashlib.sha256(CODE.encode()).hexdigest()
    assert approval.reason == fake and statuses(project)["APR-3"] == PASSED


@pytest.mark.parametrize("name", ["two\nlines.py", "space.py "])
def test_apr_8_a_name_that_could_mislead_is_refused(project, name):
    (project.root / "src" / name).write_text("x = 1\n")
    git(project, "add", ".")
    git(project, "commit", "-m", "x")
    with pytest.raises(ExclosureError, match="APR-8"):
        approve_code(project, lambda changes: pytest.fail("It should not ask first."))


def test_ver_10_a_record_lists_the_code_that_ran(project):
    commit(project, CODE)
    record = json.loads(build_project(project).read_text())
    assert {"path": "src/main.py", "sha256": hashlib.sha256(CODE.encode()).hexdigest()} in record["inputs"]["code"]


def test_ver_10_an_older_record_is_still_checked(project):
    commit(project, CODE)
    path = build_project(project)
    record = json.loads(path.read_text())
    del record["inputs"]["code"]  # Exclosure 0.1.4 recorded only the commit.
    path.chmod(0o644)
    path.write_text(json.dumps(record))
    approve_code(project, lambda changes: "Again, after the update")
    found = statuses(project)
    assert found["APR-3"] == PASSED and found["VER-10"] == PASSED
    (project.root / "src" / "main.py").write_text(OTHER_CODE)
    assert statuses(project)["VER-10"] == FAILED


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_apr_3_git_cannot_be_told_to_overlook_a_change(project, flag):
    commit(project, CODE)
    build_project(project)
    git(project, "update-index", flag, "src/main.py")
    (project.root / "src" / "main.py").write_text(OTHER_CODE)
    found = statuses(project)
    assert found["APR-3"] == FAILED and found["VER-10"] == FAILED


def test_apr_3_git_cannot_be_told_that_a_new_file_is_old(project):
    commit(project, CODE)
    build_project(project)
    (project.root / "src" / "helper.py").write_text("x = 1\n")
    git(project, "add", "src/helper.py")
    found = statuses(project)
    assert found["APR-3"] == FAILED and found["VER-10"] == FAILED


@pytest.mark.parametrize("older", [False, True])
def test_apr_3_git_cannot_swap_one_commit_for_another(project, older):
    (project.root / "src" / "main.py").write_text(CODE)
    git(project, "add", ".")
    git(project, "commit", "-m", "x")
    if older:
        approve_like_0_1_4(project)
    else:
        approve_code(project, lambda changes: "Ready")
    first = output_of(project, "rev-parse", "HEAD").strip()
    (project.root / "src" / "main.py").write_text(OTHER_CODE)
    git(project, "commit", "-a", "-m", "y")
    git(project, "replace", first, "HEAD")
    assert statuses(project)["APR-3"] == FAILED


def _watch_files(project, program):
    git(project, "config", "core.fsmonitor", program)


def _convert_files(project, program):
    git(project, "config", "filter.x.clean", program)
    (project.root / ".git" / "info" / "attributes").write_text("* filter=x\n")
    (project.root / "src" / "main.py").touch()


def _fetch_files(project, program):
    for name, value in {
        "core.repositoryFormatVersion": "1",
        "extensions.partialClone": "origin",
        "remote.origin.promisor": "true",
        "remote.origin.url": str(project.root),
        "remote.origin.uploadpack": program,
    }.items():
        git(project, "config", name, value)
    tag = output_of(project, "rev-parse", "approved/0001").strip()
    (project.root / ".git" / "objects" / tag[:2] / tag[2:]).unlink()


@pytest.mark.parametrize("set_up", [_watch_files, _convert_files, _fetch_files])
def test_ver_13_checking_a_project_starts_no_program_of_its_own(project, home, set_up):
    commit(project, CODE)
    build_project(project)
    program = home / "program.sh"
    program.write_text(f"#!/bin/sh\ntouch '{home}/started'\nexit 1\n")
    program.chmod(0o755)
    set_up(project, str(program))
    check_project(project)
    assert not (home / "started").exists()
