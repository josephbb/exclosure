"""New projects keep trials out of an ordinary Git commit."""

import subprocess

from conftest import git


def test_git_add_leaves_scratch_out_of_the_project(project):
    for name in [
        "scratch/config.toml", "scratch/results/table.csv", "scratch/notes.md",
        "scratch/replaced-results/old/value", "scratch/removed-data/raw.csv",
        "scratch/download/preview", "results/table.csv",
    ]:
        path = project.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test")
    git(project, "add", ".")
    files = subprocess.check_output(["git", "ls-files"], cwd=project.root, text=True).splitlines()
    assert "results/table.csv" in files and "config.toml" in files
    assert not any(name.startswith("scratch/") for name in files)
    git(project, "add", "-f", "scratch/notes.md")
    git(project, "ls-files", "--error-unmatch", "scratch/notes.md")
