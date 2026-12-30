"""RAW-19. Exercise ordinary storage failures with a real signed manifest."""

import os
from pathlib import Path

import pytest
from conftest import DESCRIPTION, everything

from exclosure.core.errors import ExclosureError
from exclosure.verify.checks import check_project, failures
from exclosure.workflows.data import add_files, remove_data


@pytest.mark.parametrize("failure", ["signature", "manifest", "destination"])
def test_raw_19_removal_restores_every_file(project, home, monkeypatch, failure):
    folder = home / "survey"
    folder.mkdir()
    for name in ("first.csv", "second.csv"):
        (folder / name).write_text("v\n1")
    add_files(project, [folder], DESCRIPTION)
    before = everything(project, without=())
    link, rename = os.link, Path.rename

    def fail_link(source, target, **options):
        if Path(target).parent == project.manifests and Path(target).suffix == failure_suffix:
            raise OSError("disk full")
        return link(source, target, **options)

    def fail_move(source, target):
        if failure == "destination" and target.name == "survey" and target.parent.name == "removed-data":
            raise PermissionError("cannot move")
        return rename(source, target)

    failure_suffix = {"signature": ".sig", "manifest": ".json", "destination": ""}[failure]
    with monkeypatch.context() as patch:
        patch.setattr(os, "link", fail_link)
        patch.setattr(Path, "rename", fail_move)
        with pytest.raises(ExclosureError, match="RAW-19"):
            remove_data(project, "survey")
    assert everything(project, without=()) == before
    assert failures(check_project(project)) == []


def test_raw_19_never_replaces_existing_files(project):
    path = project.root / "scratch/removed-data/cats.csv"
    path.parent.mkdir()
    path.write_text("another copy")
    with pytest.raises(ExclosureError, match="already exists"):
        remove_data(project, "cats.csv")
    assert path.read_text() == "another copy"
    assert failures(check_project(project)) == []


def test_raw_19_refuses_redirected_removals(project, home):
    elsewhere = home / "elsewhere"
    elsewhere.mkdir()
    (project.root / "scratch/removed-data").symlink_to(elsewhere)
    with pytest.raises(ExclosureError, match="RAW-19"):
        remove_data(project, "cats.csv")
    assert not list(elsewhere.iterdir())
    assert (project.raw / "cats.csv").is_file()
    assert failures(check_project(project)) == []
