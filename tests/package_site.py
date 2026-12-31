"""Offer Python packages on this computer, including ones that run their own code when someone installs them."""

import functools
import io
import tarfile
import threading
import zipfile
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

# uv asks this code what the package needs, and then to make the files to install. A real one could do
# anything that the user can.
_CODE = """
import zipfile
from pathlib import Path

def prepare_metadata_for_build_wheel(folder, settings=None):
    attack()
    information = Path(folder) / "NAME-1.0.dist-info"
    information.mkdir()
    (information / "METADATA").write_text(METADATA)
    return information.name

def build_wheel(folder, settings=None, metadata=None):
    attack()
    with zipfile.ZipFile(Path(folder) / "NAME-1.0-py3-none-any.whl", "w") as archive:
        for name, text in FILES.items():
            archive.writestr(name, text)
    return "NAME-1.0-py3-none-any.whl"

"""


def _ready_files(name, version, kind, needs=()):
    information = f"{name}-{version}.dist-info"
    needed = "".join(f"Requires-Dist: {package}\n" for package in needs)
    return {
        f"{name}.py": "answer = 42\n",
        f"{information}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n{needed}",
        f"{information}/WHEEL": f"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: {kind}\n",
        f"{information}/RECORD": "",
    }


def offer_ready(site, name, version="1.0", kind="py3-none-any", needs=()):
    """Put a package on the site that is ready to install on one kind of computer, or on all."""
    folder = site / name
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(folder / f"{name}-{version}-{kind}.whl", "w") as archive:
        for path, text in _ready_files(name, version, kind, needs).items():
            archive.writestr(path, text)
    _write_list(folder)


def offer_code(site, name, attack):
    """Put a package on the site that has to run its own code, which starts with a function named attack."""
    files = _ready_files(name, "1.0", "py3-none-any")
    metadata = files[f"{name}-1.0.dist-info/METADATA"]
    code = f"FILES = {files!r}\nMETADATA = {metadata!r}\n" + _CODE.replace("NAME", name) + attack
    build = '[build-system]\nrequires = []\nbuild-backend = "code"\nbackend-path = ["."]\n'
    folder = site / name
    folder.mkdir(parents=True, exist_ok=True)
    pack(folder / f"{name}-1.0.tar.gz", f"{name}-1.0", {
        "code.py": code, "pyproject.toml": build, "PKG-INFO": metadata,
    })  # fmt: skip
    _write_list(folder)


def pack(path, folder, files):
    """Write an archive with these files in a folder."""
    with tarfile.open(path, "w:gz") as archive:
        for name, text in files.items():
            entry = tarfile.TarInfo(f"{folder}/{name}")
            entry.size = len(text)
            archive.addfile(entry, io.BytesIO(text.encode()))


@contextmanager
def open_site(folder):
    """Show the files in a folder on a website, and return its address."""
    handler = functools.partial(SimpleHTTPRequestHandler, directory=folder)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


def _write_list(folder):
    links = [f'<a href="{path.name}">{path.name}</a>' for path in folder.iterdir() if path.suffix != ".html"]
    (folder / "index.html").write_text("\n".join(links))
