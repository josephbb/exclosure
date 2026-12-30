"""Limit memory and processes, and check that a limit is never ignored in silence."""

import shutil
import sys

import pytest
from conftest import git

from exclosure.adapters import nono
from exclosure.core.errors import ExclosureError
from exclosure.core.limits import Limits, parse_limits
from exclosure.core.machine import load_machine
from exclosure.workflows.agent import run_session
from exclosure.workflows.approve import approve_code
from exclosure.workflows.build import build_project
from exclosure.workflows.run import run_code

needs_nono = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
only_linux = pytest.mark.skipif(sys.platform != "linux", reason="nono limits these only on Linux")
only_mac = pytest.mark.skipif(sys.platform != "darwin", reason="Linux can apply the limits")

# Python that asks for 600 MB, and for 80 processes at the same time.
FILL_MEMORY = "b = bytearray(600 * 2**20); b[::4096] = b'x' * len(b[::4096]); print('done')"
START_MANY = "import os, time; [os.fork() or (time.sleep(5), os._exit(0)) for _ in range(80)]; print('done')"


def limit(project, table):
    path = project.root / "exclosure.toml"
    start, _, rest = path.read_text().partition("[limits]")
    path.write_text(f"{start}[limits]\n{table}\n\n{rest[rest.index('[structure]') :]}")


def start(project, script="echo ran > scratch/ran"):
    return run_session(project, ["/bin/sh", "-c", script], load_machine())


def ran(project):
    return (project.root / "scratch" / "ran").exists()


def build(project):
    git(project, "add", ".")
    git(project, "commit", "-m", "start")
    approve_code(project, lambda changes: "Reviewed")
    build_project(project)


@only_mac
@needs_nono
@pytest.mark.parametrize("table", ['memory = "1G"', "processes = 64"])
@pytest.mark.parametrize("use", [start, lambda project: run_code(project, ["src/main.py"]), build])
def test_lim_1_every_use_of_the_project_passes_the_limit_to_nono(project, table, use, monkeypatch):
    """nono refuses a limit on a Mac, which shows here that it received one."""
    limit(project, table)
    monkeypatch.setattr(nono, "can_limit_resources", lambda: True)
    with pytest.raises(ExclosureError, match="resource limits are only enforced on Linux"):
        use(project)
    assert not ran(project)


def test_lim_1_uses_systemd_only_for_a_limit_on_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    for platform, limits, expected in (
        ("linux", Limits(memory="1G"), True), ("linux", Limits(), False), ("darwin", Limits(memory="1G"), False),
    ):  # fmt: skip
        monkeypatch.setattr(sys, "platform", platform)
        assert ("systemd-run" in nono.sandboxed(tmp_path, ["true"], limits=limits)) == expected


@only_linux
@needs_nono
@pytest.mark.parametrize(
    ("table", "code"), [('memory = "256M"', FILL_MEMORY), ("processes = 40", START_MANY)]
)
def test_lim_1_stops_a_program_that_uses_too_much(project, table, code):
    (project.root / "scratch" / "greedy.py").write_text(code)
    script = "/usr/bin/python3 scratch/greedy.py > scratch/found"
    assert start(project, script) == 0 and (project.root / "scratch" / "found").read_text().startswith("done")
    limit(project, table)
    assert start(project, script) != 0
    assert (project.root / "scratch" / "found").read_text() == ""


@only_mac
@needs_nono
def test_lim_2_says_that_a_limit_does_not_apply(project, capfd):
    assert start(project) == 0 and "limits do not apply" not in capfd.readouterr().out
    limit(project, 'memory = "16G"\nprocesses = 500')
    assert start(project) == 0 and ran(project)
    said = capfd.readouterr().out
    assert "limits do not apply on this computer: 16G of memory and 500 processes" in said


@pytest.mark.parametrize(
    "table",
    [
        {"memory": "16"},
        {"memory": "16GB"},
        {"memory": "0G"},
        {"memory": "-1G"},
        {"memory": "1G --allow /"},
        {"memory": 16},
        {"processes": -1},
        {"processes": "64"},
        {"processes": True},
        {"processes": 1.5},
        {"cpus": 2},
        "16G",
        [],
    ],
)
def test_lim_3_a_mistake_never_means_no_limit(table):
    with pytest.raises(ExclosureError, match="LIM-3"):
        parse_limits(table, "x")


def test_lim_3_empty_values_mean_no_limit():
    for table in (None, {}, {"memory": "", "processes": 0}):
        assert parse_limits(table, "x") == Limits() and not parse_limits(table, "x")
