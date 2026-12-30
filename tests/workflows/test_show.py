"""Check that the drawing of a project tells the truth."""

import re
import shutil
import subprocess
import sys

import pytest
from conftest import in_terminal, set_writable

from exclosure.adapters.nono_trust import signature_of
from exclosure.core.machine import load_machine
from exclosure.core.project import AGENT_WRITABLE
from exclosure.workflows.agent import run_session
from exclosure.workflows.show import AGENTS, BUILD, SEALED, YOU, access_to, draw_project

SHOW = [sys.executable, "-m", "exclosure.cli", "show"]


@pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
@pytest.mark.parametrize("writable", [AGENT_WRITABLE, ("tests", "scratch"), ("scratch",), ()])
def test_agt_18_the_labels_match_what_the_sandbox_allows(project, writable):
    set_writable(project, list(writable))
    folders = [path for path in project.root.rglob("*") if path.is_dir() and ".git" not in path.parts]
    names = " ".join(f"'{path.relative_to(project.root)}'" for path in folders)
    run_session(
        project, ["/bin/sh", "-c", f'for f in {names}; do touch "$f/try"; done; true'], load_machine()
    )
    changed = {str(path.parent.relative_to(project.root)) for path in project.root.rglob("try")}
    shown = {str(path.relative_to(project.root)) for path in folders}
    assert {name for name in shown if access_to(name, project.agent_writable) == AGENTS} == changed
    assert {name.split("/")[0] for name in changed} == set(writable)


def test_each_kind_of_folder_has_its_label():
    def label(name):
        return access_to(name, AGENT_WRITABLE)

    assert label("src/models") == label("scratch") == AGENTS
    assert label("data/raw") == label("records/manifests") == SEALED
    assert label("results") == label("data/derived/x") == BUILD
    # Similar names, and anything unknown, are not open to agents.
    assert label("src2") == label("source") == label("config.toml") == label("new") == YOU
    assert access_to("src/models", ("scratch",)) == access_to("scratch", ()) == YOU


def test_leaves_out_the_signature_that_only_exclosure_writes(project):
    signature_of(project.root / "AGENTS.md").touch()
    assert "AGENTS.md" in draw_project(project) and ".bundle" not in draw_project(project)


def test_folders_from_the_template_show_their_use(project):
    drawing = draw_project(project)
    assert re.search(r"figures/ +agents +Draw the figures", drawing)
    assert re.search(r"raw/ +sealed +1 file", drawing)
    assert ".git" not in drawing


def test_colors_show_only_where_they_can(project):
    plain = subprocess.run(SHOW, cwd=project.root, capture_output=True, text=True, check=True).stdout
    assert "\033" not in plain and "sealed" in plain
    assert "\033[31msealed" in in_terminal(SHOW, project.root, {"TERM": "xterm-256color"})
    assert "\033" not in in_terminal(SHOW, project.root, {"TERM": "xterm-256color", "NO_COLOR": "1"})
    assert "\033" not in in_terminal(SHOW, project.root, {"TERM": "dumb"})
