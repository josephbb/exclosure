"""Set up a computer, including the ways in which setup can go wrong."""

import dataclasses
import json
import os
import shutil
import subprocess
import sys

import pytest

from exclosure.adapters import opencode
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import agent_home, load_machine, save_machine
from exclosure.core.network import ASK, LISTED, LOCAL, Network
from exclosure.workflows.setup import set_up_computer

needs_nono = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")


def make_program(path, version="2.6.7", script=""):
    """Write a stand-in for OpenCode that knows its version and two models."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f'#!/bin/sh\n{script}\n[ "$1" = --version ] && echo "opencode v{version}" && exit\n'
        "echo local/one\necho local/two\n"
    )
    path.chmod(0o755)
    return str(path)


def write_user_settings(home, text):
    path = home / ".config" / "opencode" / "opencode.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def run_setup(home, answer=True):
    parts = set_up_computer(load_machine(), make_program(home / "oc" / "opencode"), lambda _: answer)
    return {part.name: part for part in parts}


def test_finds_the_newest_working_copy_and_skips_broken_ones(home, monkeypatch):
    make_program(home / "a" / "opencode", script="kill -9 $$")
    make_program(home / "b" / "opencode", version="1.18.4")
    make_program(home / "c" / "opencode", version="98.0.0")
    # Compared as text, 98 would seem newer than 100.
    newest = make_program(home / "d" / "opencode", version="100.0.0")
    folders = [str(home / name) for name in "abcd"]
    monkeypatch.setenv("PATH", os.pathsep.join([*folders, os.environ["PATH"]]))
    assert opencode.find_opencode("opencode") == newest


@needs_nono
def test_everything_ready(home):
    settings = write_user_settings(home, '{"model": "local/one"}')
    parts = run_setup(home)
    assert [part.name for part in parts.values() if not part.ready] == []
    assert "local/one" in parts["Models"].detail
    copy = agent_home() / "config" / "opencode" / "opencode.json"
    assert copy.read_bytes() == settings.read_bytes()
    assert load_machine().opencode == str(home / "oc" / "opencode")
    assert not list(home.glob(".exclosure-setup-*"))


@needs_nono
def test_settings_are_copied_only_with_permission(home):
    write_user_settings(home, "{}")
    run_setup(home, answer=False)
    assert not (agent_home() / "config" / "opencode" / "opencode.json").exists()


def test_a_mistake_in_the_settings_is_explained_without_quoting_the_file(home):
    write_user_settings(home, '# my-secret\n{"model": "local/one"}')
    models = run_setup(home)["Models"]
    assert not models.ready
    assert "line 1" in models.detail and "//, not #" in models.detail
    assert "my-secret" not in models.detail + models.next_step


@needs_nono
def test_a_missing_default_model_is_reported(home):
    write_user_settings(home, '{"model": "strata/gone"}')
    models = run_setup(home)["Models"]
    assert not models.ready and "strata/gone" in models.detail


def test_a_missing_agent_does_not_stop_the_rest(home):
    parts = set_up_computer(load_machine(), str(home / "nothing"), lambda _: True)
    ready = {part.name: part.ready for part in parts}
    assert ready["Signing key"] and not ready["Agent"]
    assert all(part.next_step for part in parts if not part.ready)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"a": "http://x", /* two\nlines */ "b": 1, // end\n}', {"a": "http://x", "b": 1}),
        ('{"a": "x,}", "b": ["y",]}', {"a": "x,}", "b": ["y"]}),
        ('{"a": "\\"// no comment"}', {"a": '"// no comment'}),
    ],
)
def test_settings_may_have_comments_and_trailing_commas(home, text, expected):
    assert opencode.read_configuration(write_user_settings(home, text)) == expected


def test_the_line_number_is_right_after_a_long_comment(home):
    with pytest.raises(ExclosureError, match="line 4"):
        opencode.read_configuration(write_user_settings(home, '/* one\ntwo */\n{"a": 1,\nb}'))


@pytest.mark.parametrize("command", [["start"], ["sandbox", "ls"], ["data", "add", "x"], ["new", "x"]])
def test_commands_before_setup_say_to_run_setup(project, home, command):
    (home / ".config" / "exclosure" / "config.toml").unlink()
    result = subprocess.run(
        [sys.executable, "-m", "exclosure.cli", *command],
        cwd=project.root, capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    assert result.returncode == 1 and "Run 'exclosure setup'" in result.stderr


def test_agents_keep_their_names_when_setup_runs_again(home):
    machine = dataclasses.replace(load_machine(), agents={"strata": 'strata/a "quoted" model'})
    save_machine(machine)
    assert load_machine() == machine


@needs_nono
def test_agent_commands(home):
    save_machine(dataclasses.replace(load_machine(), opencode=make_program(home / "oc" / "opencode")))

    def run(*arguments):
        return subprocess.run(
            [sys.executable, "-m", "exclosure.cli", "agent", *arguments],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )  # fmt: skip

    assert run("add", "mine", "local/two").returncode == 0
    assert load_machine().agents == {"mine": "local/two"}
    assert "mine             local/two" in run("list").stdout
    assert "Choose one of these: local/one" in run("add", "other", "local/gone").stderr
    assert run("add", "--x", "local/one").returncode != 0
    assert run("remove", "mine").returncode == 0
    assert load_machine().agents == {}


def test_a_named_agent_sets_only_the_model():
    chosen = opencode.session_settings("local/two")
    assert json.loads(chosen.pop("OPENCODE_CONFIG_CONTENT")) == {"model": "local/two"}
    assert chosen == opencode.session_settings(None)


@pytest.mark.parametrize("network", [Network(ASK), Network(LISTED, ("pypi.org",)), Network(LOCAL)], ids=str)
def test_opencode_looks_up_new_models_only_with_open_access(network):
    """With any other access, the lookup would fail or ask the user, at every start."""
    setting = "OPENCODE_DISABLE_MODELS_FETCH"
    assert setting not in opencode.session_settings(None)
    assert opencode.session_settings(None, network=network)[setting] == "1"
