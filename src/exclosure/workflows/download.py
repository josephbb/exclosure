"""Fetch data with a script that the user approved, and seal what it wrote."""

import shutil
from datetime import datetime
from pathlib import Path

from exclosure.core.api_key import ApiKey
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.core.manifest import IGNORED_NAMES
from exclosure.core.project import Project
from exclosure.verify.report import require_sealed_data
from exclosure.workflows.approve import require_approved, require_committed
from exclosure.workflows.clean_copy import open_clean_copy
from exclosure.workflows.data import Description, ScriptVersion, add_files
from exclosure.workflows.sandbox import agent_network, refuse_inside_session

# The folder in the clean copy that the script is told to write to.
_OUTPUT = "download"


def find_script(project: Project, name: str) -> str:
    """Return a script's path in the project, or stop if approvals do not cover it."""
    path = Path(name).resolve()
    if not path.is_relative_to(project.root / "src"):
        raise ExclosureError(
            f"{name} is not in src/, so it cannot be approved.", "Move the script to src/.", "RAW-12"
        )
    if not path.is_file():
        raise ExclosureError(f"There is no script {name}.", "Check its path.")
    return str(path.relative_to(project.root))


def download_data(project: Project, script: str, description: Description, key: ApiKey | None = None) -> Path:
    """Run an approved script in a clean copy, seal what it wrote, and return the manifest.

    A build cannot do this, because it has no network access. The script gets a folder
    that agents cannot write to, so nothing can change the files before they are sealed.
    """
    refuse_inside_session("download data")
    require_sealed_data(project, "The download did not start", "RAW-2")
    network = agent_network(project, load_machine())
    if key and not network.allows(key.site):
        raise ExclosureError(
            f"The key is for {key.site}, and the network limit does not include that site.",
            "Compare 'exclosure network' with [network] in exclosure.toml.",
            "RAW-17",
        )
    commit = require_committed(project)
    approval = require_approved(project, "RAW-12")
    version = ScriptVersion(script, commit, approval.name)
    with open_clean_copy(project, commit, approval.files) as copy:
        if not (copy.root / script).is_file():
            raise ExclosureError(
                f"Git does not track {script}, so nobody approved it.",
                "Add it to Git and commit it.",
                "RAW-12",
            )
        output = copy.root / _OUTPUT
        output.mkdir()
        exit_code = copy.run([script, "--output", _OUTPUT], [output], network, [key] if key else [])
        if exit_code != 0:
            raise ExclosureError(
                f"The script stopped with exit code {exit_code}. Nothing was sealed.",
                f"Try it first with 'exclosure run {script} --output scratch/download'.",
                "RAW-16",
            )
        files = sorted(path for path in output.iterdir() if path.name not in IGNORED_NAMES)
        if not files:
            raise ExclosureError(
                "The script ran but wrote no files.", "Make it write to the folder that --output names."
            )
        try:
            return add_files(project, files, description, script=version)
        except BaseException:
            # A download can take hours, and a mistyped passphrase should not lose it.
            print(f"\nNothing was sealed. The files are in {_keep(project, output)}/.")
            raise


def _keep(project: Project, output: Path) -> Path:
    """Move files that were not sealed to scratch/, and return their place in the project."""
    place = Path("scratch") / "unsealed-downloads" / f"{datetime.now():%Y-%m-%d-%H%M%S}"
    (project.root / place).parent.mkdir(parents=True, exist_ok=True)
    shutil.move(output, project.root / place)
    return place
