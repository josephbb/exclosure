"""Damage files at random, as a stranger could. Exclosure must read each one, or refuse it with a clear error.

Hypothesis makes the damage. When a test fails, it looks for the smallest file that still fails, and shows it.
Any error except ExclosureError fails a test, because the user would see it as a crash.
"""

import contextlib
import io
import json
import tomllib
from argparse import Namespace

from conftest import commit, replace_manifest
from hypothesis import given, settings
from hypothesis import strategies as st

from exclosure.adapters import git
from exclosure.adapters.languages import language_of
from exclosure.commands.projects import _data_list
from exclosure.core import approvals
from exclosure.core.code import hash_commit
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.core.manifest import manifest_paths
from exclosure.core.origins import ORIGINS_FILE, read_origins
from exclosure.core.records import latest_build
from exclosure.core.templates import find_template, parse_template
from exclosure.verify.checks import check_project, failures
from exclosure.workflows.show import draw_project
from exclosure.workflows.templates import template_from_project

# Half of the time, use something that often causes trouble: the wrong type, a path that cannot exist or
# leads elsewhere, or a code that clears the terminal.
ODD = st.sampled_from([None, [], {}, 1, "x", "data/raw/\0", "data/raw/\ud800", "../x", "\x1b[2J"]) | st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=9),
    lambda inner: st.lists(inner, max_size=2) | st.dictionaries(st.text(max_size=9), inner, max_size=2),
    max_leaves=3,
)


@st.composite
def changed(draw, value):
    """Return a copy of a file's content in which one part, at any depth, is odd or missing."""
    names = list(value) if isinstance(value, dict) else range(len(value)) if isinstance(value, list) else ()
    if not names or draw(st.integers(0, 9)) == 0:
        return draw(ODD)
    name, copy = draw(st.sampled_from(names)), value.copy()
    if draw(st.integers(0, 4)) == 0:
        del copy[name]
    else:
        copy[name] = draw(changed(value[name]))
    return copy


@st.composite
def cut(draw, content):
    """Return a file in which other bytes replace a few, so it may no longer have a format at all."""
    start, length = draw(st.integers(0, len(content))), draw(st.integers(0, 9))
    new = draw(st.binary(max_size=9) | st.just(b"[" * 5_000))
    return content[:start] + new + content[start + length :]


def damaged_json(content: bytes):
    return changed(json.loads(content)).map(lambda value: json.dumps(value).encode()) | cut(content)


def damaged_toml(content: bytes):
    return changed(tomllib.loads(content.decode())).map(_write_toml) | cut(content)


def _write_toml(content) -> bytes:
    if not isinstance(content, dict):
        return _toml_value(content).encode()
    return "\n".join(f"{json.dumps(name)} = {_toml_value(value)}" for name, value in content.items()).encode()


def _toml_value(value) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{json.dumps(name)} = {_toml_value(part)}" for name, part in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(map(_toml_value, value)) + "]"
    return json.dumps(value)  # The two formats write anything else in nearly the same way.


def read_all(*readers) -> None:
    """Call each reader, even if an earlier one refuses the file."""
    for reader in readers:
        with contextlib.suppress(ExclosureError):
            reader()


def shown_by(action) -> str:
    with contextlib.redirect_stdout(io.StringIO()) as shown:
        read_all(action)
    return shown.getvalue()


def test_a_template():
    content = find_template("bayes-pymc").to_toml().encode()

    @settings(max_examples=500, deadline=None)
    @given(damaged_toml(content))
    def check(damaged):
        read_all(lambda: parse_template(damaged, "The template"))

    check()


def test_a_list_of_origins(project):
    path = project.root / ORIGINS_FILE
    path.parent.mkdir(exist_ok=True)

    @settings(max_examples=500, deadline=None)
    @given(damaged_toml(b'"src/a.py" = "x/a.py"\n"src/b.py" = ["x/b.py", "x/c.py"]\n'))
    def check(damaged):
        path.write_bytes(damaged)
        read_all(lambda: read_origins(project))

    check()


def test_project_settings(project):
    path = project.root / "exclosure.toml"
    more = b'\n[original]\nrestructure = "whole"\n'  # Only some templates add this table.

    @settings(max_examples=200, deadline=None)
    @given(damaged_toml(path.read_bytes() + more))
    def check(damaged):
        path.write_bytes(damaged)
        names = ("high_security", "agent_writable", "restructure", "network", "limits", "download_key")
        read_all(*(lambda name=name: getattr(project, name) for name in names))
        read_all(lambda: language_of(project), lambda: template_from_project(project, "copy", "A copy").to_toml())
        assert "\x1b" not in shown_by(lambda: print(draw_project(project)))

    check()


def test_a_manifest_that_a_stranger_signed(project):
    @settings(max_examples=100, deadline=None)
    @given(damaged_json(manifest_paths(project)[-1].read_bytes()))
    def check(damaged):
        replace_manifest(project, damaged)
        check_project(project)
        assert "\x1b" not in shown_by(lambda: _data_list(Namespace(all=False)))

    check()


def test_sig_1_no_change_to_a_signed_manifest_passes(project):
    path = manifest_paths(project)[-1]
    path.chmod(0o644)
    content = path.read_bytes()

    @settings(max_examples=100, deadline=None)
    @given(damaged_json(content).filter(lambda damaged: damaged != content))
    def check(damaged):
        path.write_bytes(damaged)
        assert failures(check_project(project))

    check()


def test_a_build_record(project):
    digest = "0" * 64
    record = {
        "number": 1, "commit": "0" * 40, "signer": {"name": "T", "key_id": "x"}, "signature": "x",
        "inputs": {"manifest_sha256": digest, "code": [{"path": "src/main.py", "sha256": digest}]},
        "outputs": [{"path": "results/x.txt", "sha256": digest, "bytes": 1}],
    }  # fmt: skip
    project.builds.mkdir(parents=True, exist_ok=True)

    @settings(max_examples=100, deadline=None)
    @given(damaged_json(json.dumps(record).encode()))
    def check(damaged):
        (project.builds / "0001.json").write_bytes(damaged)
        read_all(lambda: latest_build(project))
        check_project(project)

    check()


def test_an_approval_that_a_stranger_signed(project):
    commit(project)
    message = approvals.message("Why", hash_commit(project, "HEAD"))
    start = st.integers(0, len(message))

    @settings(max_examples=25, deadline=None)
    @given(start, st.integers(0, 99), st.text(st.characters(codec="utf-8", exclude_characters="\0"), max_size=9))
    def check(start, length, new):
        damaged = message[:start] + new + message[start + length :]
        git.sign_tag(project.root, approvals.next_name(project), "HEAD", damaged, load_machine().signing_key)
        check_project(project)

    check()
