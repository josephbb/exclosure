"""Create, download and upload templates."""

import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from exclosure.adapters import git
from exclosure.adapters.languages import language_of
from exclosure.core.errors import ExclosureError
from exclosure.core.project import Project
from exclosure.core.templates import (
    MAXIMUM_BYTES,
    Template,
    is_built_in,
    parse_template,
    template_path,
)

# Where a Git repository keeps its templates.
_SHARED_FOLDER = "templates"

# How template/AGENTS.md.jinja introduces a template's own instructions. Older projects have
# another introduction, but it ends in the same way.
_INSTRUCTIONS_START = re.compile(
    r"^## This type of project\n\n(?:.*follow the sections above\.\n)?", flags=re.MULTILINE
)


def template_from_project(project: Project, name: str, description: str) -> Template:
    """Describe a project's folders, packages and limits, but none of its contents.

    The one exception is the last section of AGENTS.md, which is meant to be shared.
    """
    described = project.description().get("structure", {})
    folders = {
        str(path.relative_to(project.root)): "" for top in ("src", "tests")
        for path in sorted((project.root / top).rglob("*"))
        if path.is_dir() and not re.search(r"/[_.]", str(path.relative_to(project.root)))
    }  # fmt: skip
    # The declared folders may be anywhere in the project, and come with a description.
    folders = {**dict.fromkeys(folders, "Not described yet"), **described}
    template = Template(
        name, description, folders,
        packages=tuple(language_of(project).chosen_packages(project.root)),
        raw_data=project.raw.is_dir(), high_security=project.high_security, network=project.network,
        instructions=_own_instructions(project), language=language_of(project).name,
        agents_can_write=project.agent_writable, restructure=project.restructure,
        limits=project.limits,
    )  # fmt: skip
    return parse_template(template.to_toml().encode(), "The new template")


def _own_instructions(project: Project) -> str:
    """Return what AGENTS.md says about this type of project only."""
    path = project.root / "AGENTS.md"
    text = path.read_text() if path.is_file() else ""
    _, *section = _INSTRUCTIONS_START.split(text, maxsplit=1)
    return re.split(r"^## ", "".join(section), maxsplit=1, flags=re.MULTILINE)[0].strip()


def save_template(template: Template, replace: bool = False) -> Path:
    """Add a template to the user's own."""
    path = template_path(template.name)
    if is_built_in(template.name):
        raise ExclosureError(f"{template.name} is a built-in template.", "Choose another name.")
    if path.exists() and not replace:
        raise ExclosureError(
            f"You already have a template named {template.name}.",
            "Add --replace, or remove the old one first.",
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template.to_toml())
    return path


def remove_template(name: str) -> None:
    path = template_path(name)
    if is_built_in(name) or not path.is_file():
        raise ExclosureError(
            f"You have no template of your own named {name}.",
            "Run 'exclosure template list' to see the names.",
        )
    path.unlink()


def fetch_templates(source: str) -> list[Template]:
    """Read templates from a file, a web address or a Git repository, without saving them."""
    path = Path(source).expanduser()
    if path.is_file():
        return [parse_template(path.read_bytes(), source)]
    if urlsplit(source).path.endswith(".toml"):
        return [parse_template(_download(source), source)]
    with tempfile.TemporaryDirectory() as folder:
        copy = git.clone(source, Path(folder) / "repository")
        shared = copy / _SHARED_FOLDER
        # A link could lead to files on this computer.
        found = [] if shared.is_symlink() else sorted(shared.glob("*.toml"))
        files = [path for path in found if not path.is_symlink()]
        if not files:
            raise ExclosureError(
                f"{source} has no templates.", f"Templates must be in a folder named {_SHARED_FOLDER}."
            )
        return [parse_template(path.read_bytes(), path.name) for path in files]


def upload_template(template: Template, repository: str) -> bool:
    """Commit a template to a Git repository and push it. Return whether it changed."""
    with tempfile.TemporaryDirectory() as folder:
        copy = git.clone(repository, Path(folder) / "repository")
        shared = copy / _SHARED_FOLDER
        if shared.is_symlink():
            raise ExclosureError(f"{_SHARED_FOLDER} in {repository} is a link.", "Use an ordinary folder.")
        path = shared / f"{template.name}.toml"
        shared.mkdir(exist_ok=True)
        if path.is_file() and path.read_text() == template.to_toml():
            return False
        path.unlink(missing_ok=True)
        path.write_text(template.to_toml())
        git.commit_and_push(copy, path, f"Share the {template.name} template")
        return True


def _download(address: str) -> bytes:
    if urlsplit(address).scheme != "https":
        raise ExclosureError(f"{address} is not a secure address.", "Use one that starts with https://.")
    try:
        # The check above allows only https.
        with urlopen(address, timeout=30) as response:  # noqa: S310  # nosec B310
            if urlsplit(response.url).scheme != "https":
                raise ExclosureError(
                    f"{address} leads to an address that is not secure.", "Use another source."
                )
            return response.read(MAXIMUM_BYTES + 1)
    except OSError as error:
        raise ExclosureError(f"Could not download {address}: {error}", "Check the address.") from error
