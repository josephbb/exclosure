"""The commands that create, check and fill a project."""

import argparse
from contextlib import ExitStack
from datetime import date
from pathlib import Path

from exclosure.colors import visible
from exclosure.commands.approval import ask_approval
from exclosure.commands.templates import print_templates
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine, require_key, require_machine
from exclosure.core.manifest import sealed_files
from exclosure.core.project import Project, find_project
from exclosure.core.templates import DEFAULT_TEMPLATE, find_template
from exclosure.questions import ask
from exclosure.verify.checks import check_project, failures
from exclosure.verify.rebuild import check_rebuild
from exclosure.verify.report import print_results, print_verdict
from exclosure.verify.strict import incomplete_checks
from exclosure.workflows.approve import current_approval, require_committed
from exclosure.workflows.data import Description, add_files, preview_files, remove_data
from exclosure.workflows.download import download_data, find_script
from exclosure.workflows.local_signatures import warn_if_only_one_check
from exclosure.workflows.new import create_project
from exclosure.workflows.repository import Repository, fetch_repository, is_address
from exclosure.workflows.sandbox import agent_network, inside_session, refuse_inside_session
from exclosure.workflows.show import draw_project
from exclosure.workflows.signer import require_same_signer


def add_project_commands(commands: argparse._SubParsersAction) -> None:
    new = commands.add_parser("new", help="create a project")
    new.add_argument("folder", type=Path)
    new.add_argument("--template", metavar="NAME", help="type of project (see 'exclosure template list')")
    new.add_argument("--answers", type=Path, help="TOML file of answers; you are asked only the rest")
    new.add_argument("--defaults", action="store_true", help="ask nothing and use the defaults")
    new.set_defaults(run=_new)

    data = commands.add_parser("data", help="seal, download, list or remove raw data")
    actions = data.add_subparsers(required=True, metavar="ACTION")
    add = actions.add_parser("add", help="copy data into data/raw/ and seal them")
    add.add_argument(
        "files",
        nargs="+",
        help="files, folders, zips (which are unzipped), or the address of a Git repository",
    )
    add.add_argument("--version", help="which tag, branch or full commit ID to take from the repository")
    add.add_argument("--source", help="a URL, or who sent the data")
    add.add_argument("--received", type=date.fromisoformat, metavar="YYYY-MM-DD")
    add.add_argument("--license", help="license or terms of use")
    add.set_defaults(run=_data_add)
    download = actions.add_parser("download", help="run an approved script, and seal what it downloads")
    download.add_argument("script", help="a script in src/ that writes to the folder that --output names")
    download.add_argument("--source", help="where the script gets the data, such as a website")
    download.add_argument("--license", help="license or terms of use")
    download.set_defaults(run=_data_download)
    remove = actions.add_parser("remove", help="move a sealed file or folder out of data/raw/")
    remove.add_argument("name", help="a name from 'exclosure data list'")
    remove.set_defaults(run=_data_remove)
    show = actions.add_parser("list", help="show the sealed data")
    show.add_argument("--all", action="store_true", help="show every file, not only folders")
    show.set_defaults(run=_data_list)

    show = commands.add_parser("show", help="show the project's folders and who can change them")
    show.set_defaults(run=_show)

    verify = commands.add_parser("verify", help="check the project")
    verify.add_argument("--strict", action="store_true", help="require complete checks of a published result")
    verify.add_argument("--trusted-key", type=Path, help="the signer's public key, from outside the project")
    verify.add_argument("--rebuild", action="store_true", help="run the recorded analysis and compare all outputs")
    verify.set_defaults(run=_verify)


def _new(arguments: argparse.Namespace) -> int:
    refuse_inside_session("create a project")
    author = require_machine().signer_name
    name = arguments.template
    if name is None and not arguments.defaults:
        print_templates()
        name = ask("Template", DEFAULT_TEMPLATE)
    template = find_template(name or DEFAULT_TEMPLATE)
    project = create_project(
        arguments.folder,
        arguments.answers,
        ask=not arguments.defaults,
        author=author,
        template=template,
    )
    print(f"Created {project.root}.")
    if template.restructure:
        print("Next: change to that folder and seal the original with 'exclosure data add'.")
        print("Give it the address of a Git repository, a zip, or a folder.")
    elif template.raw_data:
        print("Next: change to that folder and seal your data with 'exclosure data add FILE'.")
    else:
        print("Next: change to that folder and commit it.")
    return 0


def _show(arguments: argparse.Namespace) -> int:
    project = find_project(Path.cwd())
    print(draw_project(project))
    if not inside_session():  # A session cannot read this computer's settings.
        print(f"\nOn the network, agents can reach {agent_network(project, load_machine())}.")
    print("These limits hold for agents that you start with 'exclosure start'.")
    return 0


def _data_add(arguments: argparse.Namespace) -> int:
    refuse_inside_session("seal data")
    require_machine()
    project = find_project(Path.cwd())
    require_same_signer(project)  # Check this before asking the user any questions.
    addresses = [name for name in arguments.files if is_address(name)]
    if arguments.version and len(addresses) != 1:
        raise ExclosureError(
            "--version needs one Git repository.", "Give one address that starts with https:// or similar."
        )
    with ExitStack() as fetched:  # This keeps the repositories' files until they are sealed.
        repositories = [
            fetched.enter_context(fetch_repository(address, arguments.version)) for address in addresses
        ]
        paths = [Path(name) for name in arguments.files if name not in addresses]
        return _seal(arguments, project, paths, repositories)


def _seal(
    arguments: argparse.Namespace, project: Project, paths: list[Path], repositories: list[Repository]
) -> int:
    folders = [*paths, *(repository.folder for repository in repositories)]
    files = preview_files(project, folders)
    print("To seal together:")
    _print_groups([(str(file.target.relative_to(project.raw)), file.size) for file in files])
    for path in paths:
        if (path / ".git").exists():
            print(f"Not sealed: the Git history in {path}. To record its version, give its address instead.")
    for repository in repositories:
        print(f"{repository.address}, commit {repository.commit}")
        print("".join(f"  Note: {visible(note)}\n" for note in repository.notes), end="")
    # The address says where the files came from, if there is nothing else.
    known = repositories[0].address if len(folders) == len(repositories) == 1 else None
    description = Description(
        source=arguments.source or known or ask("Source (a URL, or who sent it)"),
        received=(arguments.received or _ask_date()).isoformat(),
        license=arguments.license or ask("License or terms ('unknown' if you cannot tell)"),
    )
    manifest = add_files(project, folders, description, repositories)
    _print_sealed(project, len(files), manifest)
    return 0


def _print_sealed(project: Project, count: int, manifest: Path) -> None:
    print(f"Sealed {count:,} file(s) in {manifest.relative_to(project.root)}.")
    print("Next: commit records/ and push it, so that a copy exists outside this computer (RAW-7).")
    warn_if_only_one_check(project)


def _data_download(arguments: argparse.Namespace) -> int:
    refuse_inside_session("download data")
    project = find_project(Path.cwd())
    script = find_script(project, arguments.script)
    key = require_key(project.download_key) if project.download_key else None
    require_committed(project)
    if current_approval(project) is None and not ask_approval(project):
        return 1
    # Ask first, because the download may take hours.
    description = Description(
        source=arguments.source or ask("Source (such as the website's address)"),
        received=date.today().isoformat(),
        license=arguments.license or ask("License or terms ('unknown' if you cannot tell)"),
    )
    earlier = {entry["path"] for entry in sealed_files(project)}
    manifest = download_data(project, script, description, key)
    new = [entry for entry in sealed_files(project) if entry["path"] not in earlier]
    print("\nSealed together:")
    _print_groups([(entry["path"].removeprefix("data/raw/"), entry["bytes"]) for entry in new])
    _print_sealed(project, len(new), manifest)
    return 0


def _data_remove(arguments: argparse.Namespace) -> int:
    refuse_inside_session("remove data")
    project = find_project(Path.cwd())
    destination, count, manifest = remove_data(project, arguments.name)
    print(f"Moved {count:,} file(s) to {destination.relative_to(project.root)}.")
    print(f"Signed {manifest.relative_to(project.root)} without them.")
    return 0


def _data_list(arguments: argparse.Namespace) -> int:
    entries = sealed_files(find_project(Path.cwd()))
    # Files that arrived together have the same description, so show it once.
    batches: dict[tuple, list[tuple[str, int]]] = {}
    for entry in entries:
        origin = entry.get("archive", {}).get("name", "")
        if "repository" in entry:
            origin = f"commit {entry['repository'].get('commit')}"
        if "script" in entry:
            origin = f"{entry['script'].get('path')}, {entry['script'].get('approval')}"
        # Someone else may have written these, so show any hidden characters.
        described = (entry.get("source"), entry.get("received"), entry.get("license"), origin)
        key = tuple(visible(str(text)) for text in described)
        batches.setdefault(key, []).append((entry["path"].removeprefix("data/raw/"), entry["bytes"]))
    for (source, received, terms, origin), files in batches.items():
        if arguments.all:
            print("\n".join(f"{visible(name)}  {size:,} bytes" for name, size in files))
        else:
            _print_groups(files)
        print(f"  Source: {source}{f' (from {origin})' if origin else ''}")
        print(f"  Received: {received}. License or terms: {terms}")
    if not entries:
        print("No data has been sealed yet.")
    return 0


def _print_groups(files: list[tuple[str, int]]) -> None:
    """Print each file, but only a total for each folder, which may hold thousands."""
    groups: dict[str, list[int]] = {}
    for name, size in files:
        top, slash, _ = name.partition("/")
        groups.setdefault(top + slash, []).append(size)
    for name, sizes in groups.items():
        count = f"{len(sizes):,} files, " if name.endswith("/") else ""
        print(f"{visible(name)}  {count}{sum(sizes):,} bytes")


def _verify(arguments: argparse.Namespace) -> int:
    project = find_project(Path.cwd())
    if arguments.rebuild:
        results = check_rebuild(project, arguments.trusted_key)
    else:
        results = check_project(project, arguments.trusted_key)
    print_results(results)
    if arguments.strict:
        missing = incomplete_checks(results)
        if missing:
            print(f"FAILED       VER-11  Incomplete verification: {', '.join(missing)}.")
            print("                     Next step: supply a trusted key, full Git history, approval tags "
                  "and the current build and records.")
            return 1
    print_verdict(results)
    return 1 if failures(results) else 0


def _ask_date() -> date:
    while True:
        try:
            return date.fromisoformat(ask("Date received", date.today().isoformat()))
        except ValueError:
            print("Write the date as YYYY-MM-DD.")
