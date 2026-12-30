"""The 'exclosure template' commands."""

import argparse
from pathlib import Path

from exclosure.adapters.languages import LANGUAGES
from exclosure.core.errors import ExclosureError
from exclosure.core.project import AGENT_WRITABLE, RESTRUCTURE, describe_writable, find_project
from exclosure.core.templates import (
    Template,
    all_templates,
    check_folder,
    find_template,
    is_built_in,
    parse_template,
)
from exclosure.questions import ask, ask_yes_or_no
from exclosure.workflows.sandbox import refuse_inside_session
from exclosure.workflows.templates import (
    fetch_templates,
    remove_template,
    save_template,
    template_from_project,
    upload_template,
)


def add_template_commands(commands: argparse._SubParsersAction) -> None:
    template = commands.add_parser("template", help="list, create, download or upload project templates")
    actions = template.add_subparsers(required=True, metavar="ACTION")

    actions.add_parser("list", help="show the templates").set_defaults(run=_list)

    show = actions.add_parser("show", help="show one template")
    show.add_argument("name")
    show.set_defaults(run=_show)

    create = actions.add_parser("create", help="create a template")
    create.add_argument("name")
    create.add_argument(
        "--from", type=Path, dest="project", metavar="PROJECT", help="copy a project's structure"
    )
    create.add_argument("--description", help="what the template is for")
    create.add_argument("--replace", action="store_true", help="replace your template of the same name")
    create.set_defaults(run=_create)

    download = actions.add_parser("download", help="get templates from a file, web address or Git repository")
    download.add_argument("source")
    download.add_argument("--yes", action="store_true", help="save them without asking")
    download.add_argument("--replace", action="store_true", help="replace your templates of the same name")
    download.set_defaults(run=_download)

    upload = actions.add_parser("upload", help="share a template in a Git repository")
    upload.add_argument("name")
    upload.add_argument("repository", help="address of a Git repository that you can push to")
    upload.add_argument("--yes", action="store_true", help="upload without asking")
    upload.set_defaults(run=_upload)

    remove = actions.add_parser("remove", help="remove one of your templates")
    remove.add_argument("name")
    remove.set_defaults(run=_remove)


def print_templates() -> None:
    """Print the name and description of every template, in two columns."""
    templates = all_templates()
    width = max(map(len, templates))
    for name, template in templates.items():
        print(f"{name:<{width}}  {template.description}{'' if is_built_in(name) else ' (yours)'}")


def _list(arguments: argparse.Namespace) -> int:
    print_templates()
    print("\nTo use one: exclosure new FOLDER --template NAME")
    return 0


def _show(arguments: argparse.Namespace) -> int:
    _print(find_template(arguments.name))
    return 0


def _create(arguments: argparse.Namespace) -> int:
    refuse_inside_session("create a template")
    description = arguments.description or ask("What is this template for?")
    if arguments.project:
        template = template_from_project(find_project(arguments.project), arguments.name, description)
    else:
        writable = ask(
            f"Where can agents write? Any of {', '.join(AGENT_WRITABLE)} (or 'nothing')", "scratch"
        )
        language = ask(f"Language ({' or '.join(LANGUAGES)})", "python").lower()
        packages = ask("Packages, separated by commas (or 'none')", "none")
        template = Template(
            arguments.name,
            description,
            folders=_ask_folders(),
            packages=tuple(_split(packages)) if packages != "none" else (),
            raw_data=ask_yes_or_no("Does this type of project have raw data?"),
            high_security=ask_yes_or_no("Make settings and manuscripts read-only as well?", default="no"),
            language=language,
            agents_can_write=tuple(_split(writable)) if writable != "nothing" else (),
        )
        # Answers can contain anything, so check them as strictly as a downloaded file.
        template = parse_template(template.to_toml().encode(), "The new template")
    path = save_template(template, arguments.replace)
    _print(template)
    print(f"\nSaved in {path}. You can edit that file, for example to add instructions for agents.")
    return 0


def _split(answer: str) -> list[str]:
    return [part.strip() for part in answer.split(",")]


def _ask_folders() -> dict[str, str]:
    folders: dict[str, str] = {}
    while (folder := ask("Folder, such as src/models (or 'done')", "done")) != "done":
        try:
            check_folder(folder, "The new template")
        except ExclosureError as error:
            print(error)
        else:
            folders[folder] = ask(f"What goes in {folder}?")
    return folders


def _download(arguments: argparse.Namespace) -> int:
    refuse_inside_session("download a template")
    for template in fetch_templates(arguments.source):
        _print(template)
        if arguments.yes or ask_yes_or_no(f"Save {template.name}?"):
            save_template(template, arguments.replace)
            print(f"Saved. To use it: exclosure new FOLDER --template {template.name}")
        print()
    return 0


def _upload(arguments: argparse.Namespace) -> int:
    refuse_inside_session("upload a template")
    template = find_template(arguments.name)
    _print(template)
    question = f"Upload this to {arguments.repository}? Anyone who can read that repository will see it."
    if not arguments.yes and not ask_yes_or_no(question):
        print("Nothing was uploaded.")
    elif upload_template(template, arguments.repository):
        print(f"Uploaded. Others can run: exclosure template download {arguments.repository}")
    else:
        print("The repository already has this version.")
    return 0


def _remove(arguments: argparse.Namespace) -> int:
    refuse_inside_session("remove a template")
    remove_template(arguments.name)
    print(f"Removed {arguments.name}. Projects made from it have not changed.")
    return 0


def _print(template: Template) -> None:
    print(f"{template.name}: {template.description}")
    for folder, use in template.folders.items():
        print(f"  {folder + '/':<20} {use}")
    print(f"  Language: {LANGUAGES[template.language].title}")
    print(f"  Packages: {', '.join(template.packages) or 'none'}")
    print(f"  Raw data: {'yes' if template.raw_data else 'no'}")
    if template.restructure:
        print(f"  Checks someone else's work: {RESTRUCTURE[template.restructure]}")
    if template.high_security:
        print("  High security: settings and manuscripts are read-only")
    print(f"  Agents can write to: {describe_writable(template.agents_can_write)}")
    print(f"  Agents can reach: {template.network}")
    if template.limits:
        print(f"  Agents and code can use, only on Linux: {template.limits}")
    if template.instructions:
        print("  Instructions for agents:")
        print("\n".join(f"    {line}" for line in template.instructions.splitlines()))
    if template.settings:
        print("  Settings for you to decide:")
        print("\n".join(f"    {line}" for line in template.settings.splitlines()))
