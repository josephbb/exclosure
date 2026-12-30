"""BLD-15. A failed output swap or record write leaves the previous build available."""

import os
from pathlib import Path

import pytest
from conftest import commit, everything

from exclosure.core.errors import ExclosureError
from exclosure.core.records import record_paths
from exclosure.workflows.build import build_project

CODE = """from pathlib import Path
for folder in ("results", "data/derived", "data/simulated"):
    (Path(folder) / "value").write_text("first")
"""


@pytest.mark.parametrize("failure", ["swap", "record", "interrupt"])
def test_bld_15_rollback(project, monkeypatch, failure):
    commit(project, CODE)
    first = build_project(project)
    commit(project, CODE.replace("first", "second"))
    before = everything(project)
    rename, link = Path.rename, os.link

    def replace(source, target):
        if failure == "swap" and target == project.root / "data/derived" and "new" in source.parts:
            raise OSError("cannot replace derived")
        return rename(source, target)

    def publish(source, target, **options):
        if Path(target).parent == project.builds:
            if failure == "interrupt":
                raise KeyboardInterrupt
            raise PermissionError("cannot write record")
        return link(source, target, **options)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", replace)
        patch.setattr(os, "link", publish)
        with pytest.raises(KeyboardInterrupt if failure == "interrupt" else ExclosureError):
            build_project(project)
    assert record_paths(project) == [first]
    assert everything(project) == before
    assert not list(project.root.glob(".build-*"))
    assert build_project(project).name == "0002.json"
    assert (project.root / "results/value").read_text() == "second"


def test_bld_15_refuses_redirected_backups(project, home):
    commit(project, CODE)
    earlier = project.root / "results/value"
    earlier.write_text("written by hand")
    elsewhere = home / "elsewhere"
    elsewhere.mkdir()
    (project.root / "scratch/replaced-results").symlink_to(elsewhere)
    with pytest.raises(ExclosureError, match="BLD-15"):
        build_project(project)
    assert not list(elsewhere.iterdir())
    assert earlier.read_text() == "written by hand"
    assert not record_paths(project)
