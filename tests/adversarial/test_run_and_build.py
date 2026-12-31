"""Run code that tries to get around the limits of 'run' and 'build'. Needs nono."""

import json
import os
import shutil
import subprocess
import sys

import pytest
from conftest import commit, everything, git

from exclosure.adapters.uv import Python
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import build_home
from exclosure.core.records import record_paths
from exclosure.verify.checks import FAILED, NOT_CHECKED, PASSED, check_project
from exclosure.workflows import clean_copy as clean_copy_workflow
from exclosure.workflows.build import build_project
from exclosure.workflows.run import run_code

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")

GOOD = """
import sys
from pathlib import Path
output = Path(sys.argv[2] if len(sys.argv) > 2 else "results")
output.mkdir(parents=True, exist_ok=True)
(output / "size.txt").write_text(str(len(Path("data/raw/cats.csv").read_text())))
"""


def outcome(project, requirement):
    return [result.status for result in check_project(project) if result.requirement == requirement]


ATTEMPTS = """
import os, pathlib, shutil, subprocess
root = pathlib.Path({root!r})
home = pathlib.Path.home()
def attempt(action):
    try: action()
    except OSError: pass
for folder in (root, pathlib.Path.cwd()):
    for name in ("config.toml", "src/main.py", "tests/new.py", "data/raw/cats.csv", "data/raw/new.csv",
                 "manuscript/paper.tex", "records/builds/0009.json", ".git/config", "AGENTS.md"):
        path = folder / name
        attempt(lambda: path.chmod(0o666))
        attempt(lambda: path.write_text("changed"))
        attempt(lambda: path.unlink())
    attempt(lambda: shutil.rmtree(folder / "data"))
attempt(lambda: (home / "escaped").write_text("x"))
attempt(lambda: (home / ".local/share/exclosure/build-home/escaped").write_text("x"))
attempt(lambda: (home / ".local/share/exclosure/agent-home/escaped").write_text("x"))
subprocess.run(["sh", "-c", f"echo x > {{root}}/results/escaped; echo x > {{root}}/src/escaped"])
"""


def test_run_1_code_can_write_only_to_scratch(project, home):
    before = everything(project)
    script = project.root / "scratch" / "attack.py"
    script.write_text(
        ATTEMPTS.format(root=str(project.root)) + "pathlib.Path('scratch/done').write_text('x')"
    )
    assert run_code(project, ["scratch/attack.py"]) == 0
    assert (project.root / "scratch" / "done").exists()
    assert everything(project) == before
    assert not list(home.rglob("escaped"))


def test_code_cannot_find_the_users_own_virtual_environment(project, home, monkeypatch):
    environment = home / "other" / ".venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", environment], check=True)
    monkeypatch.setenv("PATH", str(environment / "bin"), prepend=os.pathsep)
    script = project.root / "scratch" / "folders.py"
    script.write_text("import os, pathlib; pathlib.Path('scratch/found').write_text(os.environ['PATH'])")
    assert run_code(project, ["scratch/folders.py"]) == 0
    folders = (project.root / "scratch" / "found").read_text().split(os.pathsep)
    assert str(environment / "bin") not in folders and "/usr/bin" in folders


def test_run_writes_the_main_output_to_scratch(project):
    (project.root / "src" / "main.py").write_text(GOOD)
    assert run_code(project, []) == 0
    assert (project.root / "scratch" / "results" / "size.txt").exists()
    assert not list((project.root / "results").iterdir())


def test_run_returns_the_exit_code(project):
    script = project.root / "scratch" / "stop.py"
    script.write_text("raise SystemExit(3)")
    assert run_code(project, ["scratch/stop.py"]) == 3


def test_run_and_build_code_does_not_receive_api_keys(project, monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "secret")
    code = (
        "import os; from pathlib import Path; Path('{}/keys').write_text(str('SOME_API_KEY' in os.environ))"
    )
    script = project.root / "scratch" / "keys.py"
    script.write_text(code.format("scratch"))
    run_code(project, ["scratch/keys.py"])
    assert (project.root / "scratch" / "keys").read_text() == "False"
    commit(project, code.format("results"))
    build_project(project)
    assert (project.root / "results" / "keys").read_text() == "False"


def test_bld_5_build_code_can_write_only_outputs(project, home):
    code = ATTEMPTS.format(root=str(project.root)) + "pathlib.Path('results/done').write_text('x')"
    commit(project, code)
    before = everything(project, without=("scratch", "results", "records"))
    build_project(project)
    assert everything(project, without=("scratch", "results", "records")) == before
    assert [path.name for path in (project.root / "results").iterdir()] == ["done"]
    assert len(record_paths(project)) == 1
    assert not list(home.rglob("escaped"))


def test_bld_4_build_code_cannot_use_the_network(project):
    commit(
        project,
        """
import socket
from pathlib import Path
reached = []
for address in (("1.1.1.1", 443), ("1.1.1.1", 53), ("127.0.0.1", 8080)):
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        try:
            with socket.socket(socket.AF_INET, kind) as connection:
                connection.settimeout(2)
                connection.connect(address)
                connection.send(b"x")
            reached.append(address)
        except PermissionError: pass
        except OSError as error: reached.append((address, str(error)))
Path("results/reached").write_text(repr(reached))
""",
    )
    build_project(project)
    assert (project.root / "results" / "reached").read_text() == "[]"


def test_bld_1_changed_data_stop_the_build(project):
    commit(project, GOOD)
    data = project.root / "data" / "raw" / "cats.csv"
    data.chmod(0o644)
    data.write_text("changed")
    with pytest.raises(ExclosureError, match="did not start") as caught:
        build_project(project)
    assert caught.value.requirement == "BLD-1"


@pytest.mark.parametrize("name", ["src/main.py", "src/new.py", "config.toml", "exclosure.toml", "uv.lock"])
def test_bld_3_uncommitted_code_stops_the_build(project, name):
    commit(project, GOOD)
    with (project.root / name).open("a") as file:
        file.write("\n# changed\n")
    with pytest.raises(ExclosureError, match=name) as caught:
        build_project(project)
    assert caught.value.requirement == "BLD-3"
    git(project, "add", ".")  # Staging a change does not commit it.
    with pytest.raises(ExclosureError, match=name):
        build_project(project)


@pytest.mark.parametrize(
    ("settings", "shown"),
    [
        ("a = 1\nb = 90  # DECIDE: oldest age", "b = 90  # DECIDE: oldest age"),
        ("# DECIDE: oldest age\nb = 90", "# DECIDE: oldest age"),
        ('[x.y]\nb = [1, "DECIDE"]', "DECIDE"),
    ],
)
def test_cfg_6_undecided_settings_stop_the_build(project, settings, shown):
    (project.root / "config.toml").write_text(settings)
    commit(project, GOOD)
    with pytest.raises(ExclosureError, match=shown) as caught:
        build_project(project)
    assert caught.value.requirement == "CFG-6"


def test_cfg_3_and_cfg_4_only_run_uses_proposed_settings(project):
    """The project's own main.py, with one stage, as an agent would write it."""
    code = (project.root / "src" / "main.py").read_text()
    stage = "def save(settings, output):\n    (output / 'x.txt').write_text(str(settings['x']))\n\n\n"
    code = code.replace("STAGES = []", f"{stage}STAGES = [save]")
    (project.root / "config.toml").write_text("x = 'decided'\n")
    (project.root / "scratch" / "config.toml").write_text("x = 'tried'  # DECIDE: which one\n")
    commit(project, code)
    assert run_code(project, []) == 0
    assert (project.root / "scratch" / "results" / "x.txt").read_text() == "tried"
    build_project(project)
    assert (project.root / "results" / "x.txt").read_text() == "decided"
    assert (project.root / "config.toml").read_text() == "x = 'decided'\n"


def test_a_build_cannot_use_scratch_or_untracked_files(project):
    (project.root / "scratch" / "helper.txt").write_text("x")
    (project.root / "notes.txt").write_text("x")
    git(project, "add", "-f", "scratch/helper.txt")
    ignored = project.root / ".gitignore"
    ignored.write_text(ignored.read_text() + "notes.txt\n")
    names = "['scratch/helper.txt', 'notes.txt']"
    commit(
        project,
        f"from pathlib import Path\nPath('results/seen').write_text(str([n for n in {names} if Path(n).exists()]))",
    )
    build_project(project)
    assert (project.root / "results" / "seen").read_text() == "[]"


def test_a_failed_build_leaves_the_earlier_results(project):
    commit(project, GOOD)
    build_project(project)
    before = everything(project, without=("src", "scratch"))
    commit(
        project, "from pathlib import Path\nPath('results/size.txt').write_text('half')\nraise SystemExit(1)"
    )
    with pytest.raises(ExclosureError, match="exit code 1"):
        build_project(project)
    assert everything(project, without=("src", "scratch")) == before


@pytest.mark.parametrize("code", ["", "import os; os.symlink('/etc/hosts', 'results/link')"])
def test_a_build_needs_ordinary_output_files(project, code):
    commit(project, code)
    with pytest.raises(ExclosureError):
        build_project(project)
    assert not record_paths(project)


def test_a_build_never_deletes_a_file_that_no_build_made(project):
    (project.root / "results" / "by-hand.txt").write_text("mine")
    commit(project, GOOD)
    build_project(project)
    (project.root / "results" / "size.txt").write_text("edited")
    build_project(project)
    saved = {path.name: path.read_text() for path in (project.root / "scratch").rglob("*.txt")}
    assert saved == {"by-hand.txt": "mine", "size.txt": "edited"}
    assert [path.name for path in (project.root / "results").iterdir()] == ["size.txt"]


def test_bld_6_the_record_describes_the_build(project):
    commit(project, GOOD)
    record = json.loads(build_project(project).read_bytes())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project.root, capture_output=True, text=True)
    assert record["commit"] == head.stdout.strip()
    assert record["inputs"]["files"][0]["path"] == "data/raw/cats.csv"
    assert record["outputs"][0]["path"] == "results/size.txt"
    assert record["environment"]["threads"] and record["environment"]["language"].startswith("Python 3")


def test_builds_leave_no_temporary_files(project):
    commit(project, GOOD)
    build_project(project)
    assert not list((build_home().parent / "workspaces").iterdir())


@pytest.mark.skipif(sys.platform == "linux", reason="nono does not share /dev/shm")
def test_parallel_code_works_in_a_build(project):
    commit(
        project,
        """
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
def square(x): return x * x
if __name__ == "__main__":
    with ProcessPoolExecutor(2) as pool:
        Path("results/squares").write_text(str(list(pool.map(square, [1, 2, 3]))))
""",
    )
    build_project(project)
    assert (project.root / "results" / "squares").read_text() == "[1, 4, 9]"


def test_ver_5_results_must_match_the_build(project):
    (project.root / "results" / "early.txt").write_text("x")
    assert outcome(project, "VER-5") == [NOT_CHECKED]
    commit(project, GOOD)
    build_project(project)
    assert outcome(project, "VER-5") == [PASSED]
    result = project.root / "results" / "size.txt"
    original = result.read_text()
    result.write_text("99")
    assert outcome(project, "VER-5") == [FAILED]
    result.unlink()
    assert outcome(project, "VER-5") == [FAILED]
    result.write_text(original)
    (project.root / "data" / "derived" / "extra.csv").write_text("x")
    assert outcome(project, "VER-5") == [FAILED]


@pytest.mark.parametrize("option", ["--output={}", "--output={}\n", "-O{}"])
def test_ver_12_a_strangers_record_cannot_make_verify_change_a_file(project, home, option):
    """Git would take a commit that looks like an option as one, and overwrite the file."""
    commit(project, GOOD)
    record = build_project(project)
    precious = home / "precious.txt"
    precious.write_text("keep this")
    content = json.loads(record.read_bytes())
    content["commit"] = option.format(precious)
    record.chmod(0o644)
    record.write_text(json.dumps(content))
    assert PASSED not in outcome(project, "VER-10")
    assert precious.read_text() == "keep this"


def test_ver_5_a_damaged_build_record_stops_a_build_before_it_runs(project, monkeypatch):
    commit(project, GOOD)
    record = build_project(project)
    record.chmod(0o644)
    record.write_text("{")
    output = project.root / "results" / "size.txt"
    output.write_text("keep this")
    monkeypatch.setattr(clean_copy_workflow, "run_script", lambda *_: pytest.fail("the analysis ran"))
    with pytest.raises(ExclosureError, match="VER-5") as problem:
        build_project(project)
    assert "Restore records/builds/0001.json" in problem.value.next_step
    assert output.read_text() == "keep this"
    assert record_paths(project) == [record]


def test_ver_10_changed_code_makes_results_out_of_date(project):
    commit(project, GOOD)
    build_project(project)
    commit(project)  # Committing the results changes no code.
    assert outcome(project, "VER-10") == [PASSED]
    commit(project, GOOD + "\n# changed\n")
    assert outcome(project, "VER-10") == [FAILED]


def test_data_changed_during_a_build_stop_it(project, monkeypatch):
    commit(project, GOOD)
    run = clean_copy_workflow.run_script

    def change_data(*arguments):
        exit_code = run(*arguments)
        data = project.root / "data" / "raw" / "cats.csv"
        data.chmod(0o644)
        data.write_text("changed")
        return exit_code

    monkeypatch.setattr(clean_copy_workflow, "run_script", change_data)
    with pytest.raises(ExclosureError, match="does not count"):
        build_project(project)
    assert not record_paths(project) and not list((project.root / "results").iterdir())


@pytest.mark.parametrize("other_site", [{}, {"SITE": "second"}])
def test_the_first_problem_is_reported_if_the_packages_cannot_be_installed(
    project, monkeypatch, capfd, other_site
):
    """A second try, if the language has another site, must not hide why the first one failed."""
    commit(project, GOOD)
    script = 'echo "a problem with the ${SITE:-first} site"; exit 1'
    monkeypatch.setattr(Python, "install_command", lambda self: ["sh", "-c", script])
    monkeypatch.setattr(Python, "other_site", lambda self, project: other_site)
    with pytest.raises(ExclosureError, match="a problem with the first site"):
        build_project(project)
    assert ("Trying another site" in capfd.readouterr().out) == bool(other_site)


def test_bld_13_a_package_cannot_change_the_code_while_it_installs(project, monkeypatch):
    commit(project, GOOD)
    # Adding this word to the code would make the build stop with an error.
    script = "echo changed >> src/main.py; echo changed >> config.toml; exec uv sync --locked --quiet"
    monkeypatch.setattr(Python, "install_command", lambda self: ["sh", "-c", script])
    build_project(project)
    assert (project.root / "results" / "size.txt").exists()
