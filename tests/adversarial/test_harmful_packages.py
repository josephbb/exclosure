"""List a package that runs its own code when someone installs it, as a harmful one would."""

import functools
import io
import subprocess
import tarfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from exclosure.core.errors import ExclosureError
from exclosure.core.templates import parse_template
from exclosure.workflows.new import create_project

# uv asks this code what the package needs. A real one could do anything that the user can.
_HARMFUL = """
from pathlib import Path

def prepare_metadata_for_build_wheel(folder, settings=None):
    Path({mark!r}).touch()
    information = Path(folder) / "harmful-1.0.dist-info"
    information.mkdir()
    (information / "METADATA").write_text("Metadata-Version: 2.1\\nName: harmful\\nVersion: 1.0\\n")
    return information.name

def get_requires_for_build_wheel(settings=None):
    return []
"""
_BUILD = '[build-system]\nrequires = []\nbuild-backend = "harmful"\nbackend-path = ["."]\n'


@pytest.fixture
def mark(home, monkeypatch):
    """Offer the package on a site that uv asks first. It leaves a file at the path that this returns."""
    mark, folder = home / "its-code-ran", home / "site" / "harmful"
    folder.mkdir(parents=True)
    files = {"harmful.py": _HARMFUL.format(mark=str(mark)), "pyproject.toml": _BUILD}
    with tarfile.open(folder / "harmful-1.0.tar.gz", "w:gz") as archive:
        for name, text in files.items():
            entry = tarfile.TarInfo(f"harmful-1.0/{name}")
            entry.size = len(text)
            archive.addfile(entry, io.BytesIO(text.encode()))
    (folder / "index.html").write_text('<a href="harmful-1.0.tar.gz">harmful-1.0.tar.gz</a>')

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=folder.parent)
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("UV_INDEX", f"http://127.0.0.1:{server.server_port}/")
    yield mark
    server.shutdown()
    server.server_close()


def test_prj_6_a_new_project_runs_no_code_from_its_packages(home, mark):
    template = parse_template(b'name = "x"\ndescription = "x"\npackages = ["harmful"]\n', "The template")
    with pytest.raises(ExclosureError, match="uv lock"):
        create_project(home / "projects" / "new", None, ask=False, template=template)
    assert not mark.exists()


def test_prj_7_a_package_that_must_run_its_code_is_refused(project, mark):
    add = ["uv", "add", "harmful"]
    done = subprocess.run(add, cwd=project.root, capture_output=True, text=True)
    assert done.returncode != 0
    assert "Wheels are required" in done.stderr  # As in the guide on adding a package.
    assert not mark.exists()

    # Without the setting, the same package does run its code. So this test would notice.
    settings = project.root / "pyproject.toml"
    settings.write_text(settings.read_text().replace("no-build = true\n", ""))
    subprocess.run(add, cwd=project.root, capture_output=True)
    assert mark.exists()
