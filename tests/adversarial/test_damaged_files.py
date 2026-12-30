"""Read files that a stranger damaged, or wrote to mislead the person who reads them."""

import json
import subprocess
import sys

import pytest

from exclosure.adapters.languages import language_of
from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.core.manifest import manifest_paths, sealed_files, signature_path
from exclosure.core.origins import ORIGINS_FILE, read_origins
from exclosure.core.templates import parse_template
from exclosure.verify.checks import FAILED, check_project
from exclosure.workflows.approve import require_decided

NOT_TEXT, TOO_DEEP = b'x = "\xff"', b"x = " + b"[" * 5_000
CLEAR_SCREEN = "\x1b[2J"


def seal_again(project, change):
    """Change the manifest and sign it. The key travels with a project, so a stranger can do this."""
    path = manifest_paths(project)[-1]
    content = json.loads(path.read_bytes())
    change(content)
    signature = signing.sign(json.dumps(content).encode(), load_machine().signing_key)
    for file, new in ((path, json.dumps(content).encode()), (signature_path(path), signature)):
        file.chmod(0o644)
        file.write_bytes(new)


def problems(project):
    return {result.requirement for result in check_project(project) if result.status == FAILED}


@pytest.mark.parametrize("content", [NOT_TEXT, TOO_DEEP], ids=["not text", "too deep"])
def test_damaged_settings_are_explained(project, content):
    for name, read in {
        "exclosure.toml": lambda: project.agent_writable,
        ORIGINS_FILE: lambda: read_origins(project),
        "config.toml": lambda: require_decided(project),
    }.items():
        path = project.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
        with pytest.raises(ExclosureError, match=name):
            read()
    with pytest.raises(ExclosureError, match="not valid TOML"):
        parse_template(content, "The template")
    assert "PRJ-1" in problems(project)


@pytest.mark.parametrize("name", ["project", "structure", "protection", "original", "download"])
def test_prj_1_a_setting_in_place_of_a_table_is_explained(project, name):
    (project.root / "exclosure.toml").write_text(f'{name} = "x"\n')
    with pytest.raises(ExclosureError, match=f"PRJ-1.*{name} must be a table"):
        project.description()


def test_prj_1_a_language_must_be_a_name(project):
    (project.root / "exclosure.toml").write_text("[project]\nlanguage = []\n")
    with pytest.raises(ExclosureError, match="PRJ-1"):
        language_of(project)


@pytest.mark.parametrize(
    "change",
    [{"path": "data/raw/\0"}, {"path": "data/raw/\ud800"}, {"path": 1}, {"sha256": [1]}, {"bytes": "x"},
     {"archive": "x"}],
    ids=str,
)  # fmt: skip
def test_raw_6_a_signed_manifest_can_still_be_damaged(project, change):
    seal_again(project, lambda manifest: manifest["files"][0].update(change))
    assert "RAW-6" in problems(project)
    with pytest.raises(ExclosureError, match="RAW-6"):
        sealed_files(project)


def test_ver_14_text_from_a_project_cannot_control_the_terminal(project):
    """Such text could wipe a warning, or draw a label that is not true."""
    (project.root / "src" / f"{CLEAR_SCREEN}folder").mkdir()
    settings = project.root / "exclosure.toml"
    settings.write_text(settings.read_text().replace("[structure]", '[structure]\n"results" = "\\u001b[2Jnote"'))
    seal_again(project, lambda manifest: manifest["files"][0].update(source=f"{CLEAR_SCREEN}source"))
    for command in (["show"], ["data", "list"], ["data", "list", "--all"], ["verify"]):
        shown = subprocess.run(
            [sys.executable, "-m", "exclosure.cli", *command], cwd=project.root, capture_output=True, text=True
        ).stdout
        assert shown and "\x1b" not in shown, command
        assert command != ["show"] or "\\x1b[2Jnote" in shown
        assert command[0] != "data" or "\\x1b[2Jsource" in shown
