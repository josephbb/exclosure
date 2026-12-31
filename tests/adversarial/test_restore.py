"""Undo sessions, and try to turn an undo against the user. Needs nono."""

import shutil
import subprocess
import sys
import time

import pytest
from conftest import was_refused

from exclosure.core.errors import ExclosureError
from exclosure.core.machine import agent_home, history_folder, load_machine
from exclosure.workflows.agent import run_session
from exclosure.workflows.restore import find_undo, undo_session
from exclosure.workflows.sandbox import SESSION_VARIABLE

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
EXCLOSURE = [sys.executable, "-m", "exclosure.cli"]


@pytest.fixture
def source(project):
    """Return the project's code folder, with two files of the user's own."""
    folder = project.root / "src"
    (folder / "clean.py").write_text("original")
    (folder / "steps").mkdir()
    (folder / "steps" / "fit.py").write_text("original")
    return folder


def session(project, script):
    return run_session(project, ["/bin/sh", "-c", script], load_machine())


def undo(project):
    undo_session(project, find_undo(project))


def code(project):
    """Return the contents of every file that an undo covers."""
    folders = (project.root / "src", project.root / "tests")
    return {path: path.read_bytes() for folder in folders for path in folder.rglob("*") if path.is_file()}


def restore_command(project, answer):
    return subprocess.run(
        [*EXCLOSURE, "restore"], cwd=project.root, input=answer, capture_output=True, text=True
    )


def test_und_1_a_session_can_be_undone(project, source):
    odd = ["with space.py", "line\nbreak.py", "café.py", "-dash.py", "[1].py"]
    for name in odd:
        (source / name).write_text("original")
    # nono leaves out folders with these names, unless it is told not to.
    for name in ("build", "dist"):
        (source / name).mkdir()
        (source / name / "file").write_text("original")
    (source / "run.sh").write_text("true")
    (source / "run.sh").chmod(0o755)
    before = code(project)
    session(
        project,
        'cd src; for f in ./*.py ./*/file; do echo changed > "$f"; done; mv steps ../scratch/; chmod 644 run.sh; '
        "echo x >> run.sh; echo new > new.py; echo new > build/new; mkdir -p a/b; echo new > a/b/c; "
        "echo new > ../tests/new.py",
    )
    assert code(project) != before
    undo(project)
    assert code(project) == before
    assert (source / "run.sh").stat().st_mode & 0o777 == 0o755
    assert find_undo(project) is None


def test_und_1_folders_that_programs_fill_do_not_confuse_an_undo(project, source):
    for name in (".venv", "node_modules", "target", "__pycache__"):
        (source / name).mkdir()
        (source / name / "file").write_text("original")
    session(project, "for f in src/clean.py src/*/file src/.venv/file; do echo changed > $f; done")
    assert [change.path for change in find_undo(project).changes] == [str(source / "clean.py")]
    undo(project)
    assert (source / "clean.py").read_text() == "original"


def test_und_1_sessions_are_undone_one_at_a_time(project, source):
    for number in (1, 2, 3):
        session(project, f"echo {number} > src/clean.py")
        session(project, "true")  # A session that changes nothing is not a step.
    for expected in ("2", "1", "original"):
        undo(project)
        assert (source / "clean.py").read_text().strip() == expected
    assert find_undo(project) is None


def test_und_1_does_not_mistake_the_users_own_changes_for_a_session(project, source):
    session(project, "cat src/clean.py")
    (source / "clean.py").write_text("my own work")
    assert find_undo(project) is None


def test_und_1_there_can_be_nothing_to_undo(project, source):
    assert find_undo(project) is None


def test_und_1_says_when_a_session_cannot_be_undone(project, source, capfd):
    with (source / "huge").open("wb") as file:
        file.truncate(3 * 2**30)  # This takes up no space on the disk.
    assert session(project, "echo ran > scratch/ran") == 0
    said = capfd.readouterr().out
    assert "cannot undo this session" in said and "run 'exclosure restore'" not in said
    assert (project.root / "scratch" / "ran").is_file()


def test_und_2_an_agent_cannot_reach_a_snapshot(project, source):
    session(project, "echo changed > src/clean.py")
    store = history_folder()
    # nono also keeps a log here, which grows with each session.
    files = [path for path in store.rglob("rollbacks/**/*") if path.is_file()]
    assert files
    before = {path: path.read_bytes() for path in files}
    session(
        project,
        f"ls '{store}' > scratch/found 2>&1; cat '{files[0]}' > scratch/read 2>&1; find '{store}' -delete; "
        f"for f in $(find '{store}' -type f); do echo x >> \"$f\"; done; echo evil > '{store}/new'; true",
    )
    assert was_refused((project.root / "scratch" / "found").read_text())
    assert was_refused((project.root / "scratch" / "read").read_text())
    assert {path: path.read_bytes() for path in files} == before and not (store / "new").exists()


def test_und_3_an_undo_leaves_everything_else_alone(project, source):
    """nono alone would delete the history of every agent here, because it is not in the snapshot."""
    history = agent_home() / "data" / "opencode"
    history.mkdir(parents=True)
    (history / "old.db").write_text("a conversation about another project")
    (project.root / "scratch" / "draft.md").write_text("my draft")
    session(
        project,
        'echo changed > src/clean.py; echo new > "$XDG_DATA_HOME/opencode/new.db"; echo note > scratch/note.md; '
        "echo agent >> scratch/draft.md",
    )
    (history / "later.db").write_text("a later conversation")
    (project.root / "config.toml").write_text((project.root / "config.toml").read_text() + "# mine\n")
    elsewhere = {path: path.read_bytes() for path in project.root.rglob("*") if path.is_file()}
    undo(project)
    assert (source / "clean.py").read_text() == "original"
    assert sorted(path.name for path in history.iterdir()) == ["later.db", "new.db", "old.db"]
    changed = [path for path, content in elsewhere.items() if path.read_bytes() != content]
    assert changed == [source / "clean.py"]


def test_und_3_a_large_folder_that_is_left_out_does_not_stop_an_undo(project, source):
    for path in (project.root / "scratch" / "huge", agent_home() / "huge"):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as file:
            file.truncate(3 * 2**30)
    session(project, "echo changed > src/clean.py")
    undo(project)
    assert (source / "clean.py").read_text() == "original"
    assert (project.root / "scratch" / "huge").exists() and (agent_home() / "huge").exists()


@pytest.mark.parametrize("target", ["folder", "file"])
def test_und_3_an_undo_does_not_follow_an_agents_link(project, source, home, target):
    mine = home / "Documents"
    mine.mkdir()
    (mine / "fit.py").write_text("MINE")
    (mine / "other.txt").write_text("MINE")
    if target == "folder":
        session(project, f"mv src/steps scratch/; ln -s '{mine}' src/steps; echo changed > src/clean.py")
        with pytest.raises(ExclosureError, match="UND-3"):
            undo(project)
        (source / "steps").unlink()  # This is what the message says to do.
    else:
        session(
            project,
            f"unlink src/steps/fit.py; ln -s '{mine}/fit.py' src/steps/fit.py; ln -s '{mine}' src/new",
        )
    undo(project)
    assert {path.name: path.read_text() for path in mine.iterdir()} == {"fit.py": "MINE", "other.txt": "MINE"}
    assert (source / "steps" / "fit.py").read_text() == "original" and not (source / "steps").is_symlink()
    assert not (source / "steps" / "fit.py").is_symlink() and not (source / "new").is_symlink()


def test_und_4_a_snapshot_does_not_hold_a_file_that_a_link_leads_to(project, source, home):
    """Otherwise, an undo could put the user's private file where an agent can read it."""
    private = home / "private.txt"
    private.write_text("PRIVATE-7d31")
    session(project, f"ln -s '{private}' src/link; ln '{private}' src/hard")
    session(project, "unlink src/link; echo changed > src/clean.py")
    stored = [path for path in history_folder().rglob("*") if path.is_file()]
    assert stored and not [path for path in stored if b"PRIVATE-7d31" in path.read_bytes()]
    undo(project)
    assert not [
        path for path, content in code(project).items() if b"PRIVATE" in content and not path.is_symlink()
    ]


def test_und_5_lists_every_change_and_asks_first(project, source):
    session(project, "echo changed > src/clean.py; unlink src/steps/fit.py; echo new > src/new.py")
    (source / "mine.py").write_text("written after the session")
    before = code(project)
    for answer in ("\n", "no\n", ""):
        result = restore_command(project, answer)
        lines = [line.split() for line in result.stdout.splitlines()]
        assert ["change", "src/clean.py"] in lines and ["bring", "back", "src/steps/fit.py"] in lines
        assert ["delete", "src/new.py"] in lines
        assert ["delete", "src/mine.py", "(changed", "after", "the", "session)"] in lines
        assert "Warning: 1 of these changed after the session ended" in result.stdout
        assert code(project) == before
    assert restore_command(project, "yes\n").returncode == 0
    assert (source / "clean.py").read_text() == "original" and not (source / "mine.py").exists()
    assert "nothing to undo" in restore_command(project, "").stdout


def test_und_5_a_file_name_cannot_change_what_the_terminal_shows(project, source):
    session(project, "printf x > \"$(printf 'src/a\\033[2K\\rsafe.py')\"")
    said = restore_command(project, "no\n").stdout
    assert "\033" not in said and "\\x1b[2K" in said


def test_und_6_says_if_something_could_not_be_restored(project, source):
    session(project, "mkdir src/locked; echo x > src/locked/file; chmod 555 src/locked")
    try:
        with pytest.raises(ExclosureError, match="UND-6") as error:
            undo(project)
        assert "src/locked/file" in str(error.value)
    finally:
        (source / "locked").chmod(0o755)


def test_und_7_refuses_while_an_agent_is_running(project, source, monkeypatch):
    session(project, "echo changed > src/clean.py")
    # The agent says when it runs. Before that, Exclosure tries the sandbox, which looks like a session too.
    started = project.root / "scratch" / "started"
    running = subprocess.Popen(
        [*EXCLOSURE, "sandbox", "/bin/sh", "-c", "touch scratch/started; exec sleep 60"],
        cwd=project.root, stdout=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and not started.exists():
            time.sleep(0.2)
        assert started.exists()
        with pytest.raises(ExclosureError, match="UND-7"):
            find_undo(project)
    finally:
        running.terminate()
        running.wait()
    monkeypatch.setenv(SESSION_VARIABLE, "1")
    with pytest.raises(ExclosureError, match="An agent session cannot"):
        find_undo(project)
    assert (source / "clean.py").read_text() == "changed\n"


def test_two_projects_do_not_share_snapshots(project, source, home):
    session(project, "echo changed > src/clean.py")
    other = home / "elsewhere" / project.root.name
    shutil.copytree(project.root, other)
    result = subprocess.run([*EXCLOSURE, "restore"], cwd=other, capture_output=True, text=True)
    assert "nothing to undo" in result.stdout
    undo_session(project, find_undo(project))
    assert (source / "clean.py").read_text() == "original"
    assert (other / "src" / "clean.py").read_text() == "changed\n"
