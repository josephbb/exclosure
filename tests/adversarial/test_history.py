"""Read the history of sessions, and act as an agent that tries to hide what it did. Needs nono."""

import shutil
import subprocess
import sys
from dataclasses import replace

import pytest

from exclosure.adapters import nono_records
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import history_folder, load_machine, save_machine
from exclosure.core.network import LISTED, OPEN, Network
from exclosure.workflows.agent import run_session
from exclosure.workflows.history import _network_sites, describe_session, past_sessions
from exclosure.workflows.sandbox import SESSION_VARIABLE

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
EXCLOSURE = [sys.executable, "-m", "exclosure.cli"]


def session(project, script):
    return run_session(project, ["/bin/sh", "-c", script], load_machine())


def history(project, *arguments):
    return subprocess.run(
        [*EXCLOSURE, "history", *arguments], cwd=project.root, capture_output=True, text=True
    )


def newest(project):
    return describe_session(past_sessions(project)[0])


def test_history_leaves_out_local_sockets():
    """nono records local IPC sockets, such as nscd's, on Linux. The history shows only network sites."""
    visits = [
        nono_records.Visit("pypi.org", True, 3),
        nono_records.Visit("unix:/var/run/nscd/socket", False, 2),
        nono_records.Visit("example.com", False, 1),
    ]
    assert [visit.site for visit in _network_sites(visits)] == ["pypi.org", "example.com"]


def test_his_1_every_session_leaves_a_record(project):
    assert "No agent session" in history(project).stdout
    (project.root / "src" / "old.py").write_text("x = 1")
    session(project, "echo 1 > src/new.py; unlink src/old.py; exit 3")
    session(project, "true")
    last, first = (describe_session(record) for record in past_sessions(project))
    assert (last.record.exit_code, first.record.exit_code) == (0, 3) and last.edits == []
    root = project.root / "src"
    assert {(edit.action, edit.path) for edit in first.edits} == {
        ("added", str(root / "new.py")),
        ("deleted", str(root / "old.py")),
    }
    assert first.record.program in ("sh", "dash") and first.record.ended > first.record.started
    listed = history(project).stdout.splitlines()
    assert "0 files changed" in listed[0] and "2 files changed, ended with exit code 3" in listed[1]
    shown = history(project, "2").stdout
    assert "added     src/new.py" in shown and "deleted   src/old.py" in shown
    nothing = "none" if sys.platform == "darwin" else "not recorded. On Linux, nono does not see"
    assert f"Sites:\n  {nothing}" in shown


@pytest.mark.skipif(sys.platform != "darwin", reason="on Linux, nono does not see the sites")
@pytest.mark.parametrize("network", [Network(LISTED, ("pypi.org",)), Network(OPEN)], ids=["listed", "open"])
def test_his_1_records_the_sites(project, network):
    save_machine(replace(load_machine(), network=network))
    visit = "curl -s -m 20 -o /dev/null"
    session(project, f"{visit} https://pypi.org/simple/six/; {visit} https://example.org/; true")
    sites = {(visit.site, visit.allowed) for visit in newest(project).visits}
    refused = network.access == LISTED
    assert sites == {("pypi.org", True), ("example.org", not refused)}
    shown = history(project, "1").stdout
    assert "reached  pypi.org (1)" in shown
    assert f"{'refused' if refused else 'reached'}  example.org (1)" in shown
    assert ("1 site refused" in history(project).stdout) == refused


@pytest.mark.parametrize("writable", ["[]", '["scratch"]', '["src", "tests", "scratch"]'])
def test_his_1_does_not_depend_on_where_an_agent_can_write(project, writable):
    path = project.root / "exclosure.toml"
    lines = path.read_text().splitlines()
    lines = [f"agents_can_write = {writable}" if s.startswith("agents_can_write") else s for s in lines]
    path.write_text("\n".join(lines))
    session(project, "true")
    assert len(past_sessions(project)) == 1


def test_his_1_leaves_out_the_sessions_own_temporary_files(project):
    """For example, uv leaves one. Nobody can restore it, because the folder is gone afterward."""
    session(project, 'echo 1 > "$TMPDIR/left.lock"; echo 1 > src/new.py')
    assert [edit.path for edit in newest(project).edits] == [str(project.root / "src" / "new.py")]


def test_a_project_shows_only_its_own_sessions(project, home):
    session(project, "true")
    other = home / "elsewhere" / project.root.name
    shutil.copytree(project.root, other)
    assert "No agent session" in subprocess.run(
        [*EXCLOSURE, "history"], cwd=other, capture_output=True, text=True
    ).stdout  # fmt: skip


def test_his_2_an_agent_cannot_reach_the_records(project, monkeypatch):
    session(project, "echo 1 > src/new.py")
    store = history_folder()
    records = [path for path in store.rglob("nono/audit/*/*") if path.is_file()]
    before = {path: path.read_bytes() for path in records}
    assert before
    session(
        project,
        f"ls '{store}' > scratch/found; cat '{records[0]}' >> scratch/found; echo x >> '{records[0]}'; "
        f"find '{store}' -delete; mv '{store}' scratch/; nono audit cleanup --all; true",
    )
    assert (project.root / "scratch" / "found").read_text() == ""
    assert {path: path.read_bytes() for path in records} == before
    assert len(past_sessions(project)) == 2
    monkeypatch.setenv(SESSION_VARIABLE, "1")
    with pytest.raises(ExclosureError, match="An agent session cannot"):
        past_sessions(project)


def change_the_log(folder):
    path = folder / "audit-events.ndjson"
    path.write_text(path.read_text().replace("3", "0"))


def shorten_the_log(folder):
    path = folder / "audit-events.ndjson"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[:-1]))


def change_the_summary(folder):
    path = folder / "session.json"
    path.write_text(path.read_text().replace('"exit_code": 3', '"exit_code": 0'))


@pytest.mark.parametrize("alter", [change_the_log, shorten_the_log, change_the_summary])
def test_his_3_says_that_a_record_was_altered(project, alter):
    session(project, "exit 3")
    record = past_sessions(project)[0]
    assert nono_records.is_unchanged(record, history_folder())
    alter(history_folder() / "nono" / "audit" / record.id)
    assert not newest(project).unchanged
    for shown in (history(project).stdout, history(project, "1").stdout):
        assert "ALTERED" in shown and "exit code" not in shown


def test_refuses_a_number_that_is_not_in_the_list(project):
    for number in ("0", "2", "-1"):
        result = history(project, number)
        assert result.returncode != 0 and "Traceback" not in result.stderr


def test_a_file_name_cannot_change_what_the_terminal_shows(project):
    session(project, "printf x > \"$(printf 'src/a\\033[2K\\rsafe.py')\"")
    shown = history(project, "1").stdout
    assert "\033" not in shown and "\\x1b[2K" in shown
