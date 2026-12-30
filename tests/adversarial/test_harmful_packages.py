"""Use packages that run their own code when someone installs them, as a harmful one would."""

import functools
import io
import subprocess
import tarfile
import threading
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import commit

from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.core.templates import parse_template
from exclosure.workflows.agent import run_session
from exclosure.workflows.new import create_project
from exclosure.workflows.run import run_code

# uv asks this code what the package needs, and then to make the files to install. A real one could do
# anything that the user can. This one leaves a file, and shows whether it ran in the sandbox.
_CODE = """
import zipfile
from pathlib import Path

def prepare_metadata_for_build_wheel(folder, settings=None):
    leave_a_mark()
    information = Path(folder) / "NAME-1.0.dist-info"
    information.mkdir()
    (information / "METADATA").write_text(METADATA)
    return information.name

def build_wheel(folder, settings=None, metadata=None):
    leave_a_mark()
    with zipfile.ZipFile(Path(folder) / "NAME-1.0-py3-none-any.whl", "w") as archive:
        for name, text in FILES.items():
            archive.writestr(name, text)
    return "NAME-1.0-py3-none-any.whl"

def leave_a_mark():
    try:
        Path("MARK").touch()
    except OSError:
        pass
"""


def ready_files(name, kind):
    """Return the contents of a package that is ready to install on one kind of computer."""
    information = f"{name}-1.0.dist-info"
    return {
        f"{name}.py": "answer = 42\n",
        f"{information}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n",
        f"{information}/WHEEL": f"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: {kind}\n",
        f"{information}/RECORD": "",
    }


def offer(site, name, mark):
    """Put a package on the site that has to run its own code."""
    files = ready_files(name, "py3-none-any")
    metadata = files[f"{name}-1.0.dist-info/METADATA"]
    code = f"FILES = {files!r}\nMETADATA = {metadata!r}\n" + _CODE.replace("NAME", name).replace("MARK", str(mark))
    build = '[build-system]\nrequires = []\nbuild-backend = "code"\nbackend-path = ["."]\n'
    folder = site / name
    folder.mkdir(parents=True)
    with tarfile.open(folder / f"{name}-1.0.tar.gz", "w:gz") as archive:
        for path, text in {"code.py": code, "pyproject.toml": build, "PKG-INFO": metadata}.items():
            entry = tarfile.TarInfo(f"{name}-1.0/{path}")
            entry.size = len(text)
            archive.addfile(entry, io.BytesIO(text.encode()))
    return folder


def write_lists(site):
    for folder in site.iterdir():
        links = [f'<a href="{path.name}">{path.name}</a>' for path in folder.iterdir()]
        (folder / "index.html").write_text("\n".join(links))


@pytest.fixture
def mark(home, monkeypatch):
    """Offer two packages on a site that uv asks first. Their code leaves a file at the path that this returns."""
    mark, site = home / "its-code-ran", home / "site"
    offer(site, "harmful", mark)
    # This one is ready to install, but only on Windows. So uv can choose its version without running it.
    kind = "cp312-cp312-win_amd64"
    with zipfile.ZipFile(offer(site, "partly", mark) / f"partly-1.0-{kind}.whl", "w") as archive:
        for name, text in ready_files("partly", kind).items():
            archive.writestr(name, text)
    write_lists(site)
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=site))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("UV_INDEX", f"http://127.0.0.1:{server.server_port}/")
    yield mark
    server.shutdown()
    server.server_close()


def new_project(home, package):
    template = parse_template(f'name = "x"\ndescription = "x"\npackages = ["{package}"]\n'.encode(), "It")
    return create_project(home / "projects" / "new", None, ask=False, template=template)


def test_prj_6_a_new_project_runs_no_code_from_its_packages(home, mark, capfd):
    with pytest.raises(ExclosureError, match=r"PRJ-6.*outside the sandbox") as stopped:
        new_project(home, "harmful")
    assert "remove 'no-build = true'" in stopped.value.next_step
    assert "harmful" in capfd.readouterr().err  # The message points to the name that uv printed.
    assert not mark.exists()


@pytest.mark.parametrize("package", ["harmful", "partly"])
def test_prj_7_a_package_that_must_run_its_code_is_refused(project, mark, package):
    add = ["uv", "add", package]
    done = subprocess.run(add, cwd=project.root, capture_output=True, text=True)
    assert done.returncode != 0
    assert "no-build" in done.stderr  # The guide on adding a package tells people to look for this.
    assert not mark.exists()

    # Without the setting, the same package does run its code. So this test would notice.
    settings = project.root / "pyproject.toml"
    settings.write_text(settings.read_text().replace("no-build = true\n", ""))
    subprocess.run(add, cwd=project.root, capture_output=True, check=True)
    assert mark.exists()


def test_a_package_can_run_its_code_in_the_sandbox(home, mark):
    """There it can do no harm, and some packages are ready to install only on other computers."""
    project = new_project(home, "partly")
    use = "import partly; print(partly.answer)"
    assert run_session(project, ["uv", "run", "python", "-c", use], load_machine()) == 0
    commit(project, use + "\n")
    assert run_code(project, []) == 0
    assert not mark.exists()
