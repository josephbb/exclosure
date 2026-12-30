"""Check someone else's work: run a stranger's code in the sandbox, and compare it. Needs nono."""

import json
import shutil

import pytest
from conftest import DESCRIPTION, commit, everything

from exclosure.core.machine import load_machine
from exclosure.core.templates import find_template
from exclosure.workflows.agent import run_session
from exclosure.workflows.audit import audit_project
from exclosure.workflows.build import build_project
from exclosure.workflows.data import add_files
from exclosure.workflows.new import create_project

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")

# A stranger's scripts, with a path that exists only on their computer, and a missing package.
R_ORIGINAL = {
    "code/clean.R": 'cats <- read.csv("C:/Users/x/cats.csv")\ncats <- cats[cats$days < 40, ]\n',
    "code/model.R": "k <- mle(function(k = 1) (k - 2)^2)\nout <- aggregate(days ~ black, cats, mean)\n"
    'write.csv(out, "output/table.csv", row.names = FALSE)\n',
    "code/old.R": "print(1)\n",
    "cats.csv": "days,black\n10,1\n20,0\n35,1\n12,0\n40,0\n",
    "output/table.csv": '"black","days"\n0,16\n1,23.5\n',
    # R runs this file if it starts in the stranger's folder.
    ".Rprofile": 'stop("The profile ran")\n',
}

# What an agent does: see it fail, try to change the original, then make it run in src/.
R_AGENT = """
mkdir scratch/original; cp -R data/raw/theirs scratch/original/; chmod -R u+w scratch/original
Rscript -e 'setwd("scratch/original/theirs"); source("code/clean.R")' > scratch/first-error 2>&1
echo x >> data/raw/theirs/code/clean.R; unlink data/raw/theirs/cats.csv
sed 's|C:/Users/x/|data/raw/theirs/|' data/raw/theirs/code/clean.R > src/clean.R
echo 'library(stats4)' > src/model.R
sed 's|"output/table.csv"|file.path(output, "table.csv")|' data/raw/theirs/code/model.R >> src/model.R
sed '/^STAGES <- list()/d; /^# This is true when/,$d' src/main.R > scratch/main.R
cat >> scratch/main.R <<'R'
shared <- new.env()
original <- function(path) {
  function(settings, output) {
    shared$settings <- settings
    shared$output <- output
    source(path, local = shared)
  }
}
STAGES <- list(clean = original("src/clean.R"), model = original("src/model.R"))
if (sys.nframe() == 0) main()
R
cat scratch/main.R > src/main.R
cat > src/audit/origins.toml <<'T'
"src/clean.R" = "theirs/code/clean.R"
"src/model.R" = "theirs/code/model.R"
"results/table.csv" = "theirs/output/table.csv"
T
"""


def notebook(*cells):
    """Return a notebook with these code cells, and output that the authors saved."""
    saved = [{"output_type": "stream", "name": "stdout", "text": ["old"]}]
    cells = [{"cell_type": "code", "source": [cell], "outputs": saved, "metadata": {}} for cell in cells]
    return json.dumps({"nbformat": 4, "nbformat_minor": 4, "metadata": {}, "cells": cells})


TABLE = """groups = {}
for row in csv.DictReader(open("cats.csv")):
    groups.setdefault(row["black"], []).append(float(row["days"]))
rows = [(name, sum(days) / len(days)) for name, days in sorted(groups.items())]
"""

# The same kinds of problem in Python, with a notebook and a module that a script needs.
PY_ORIGINAL = {
    "code/clean.py": "import helpers\n\nrows = open('/home/x/cats.csv').readlines()\nhelpers.show(rows)\n",
    "code/helpers.py": "def show(rows):\n    print(len(rows))\n",
    "code/table.ipynb": notebook(
        "import csv", TABLE, 'csv.writer(open("table.csv", "w")).writerows([("black", "days"), *rows])'
    ),
    "code/old.py": "print(1)\n",
    "cats.csv": "days,black\n10,1\n20,0\n35,1\n12,0\n",
    "table.csv": "black,days\n0,16\n1,23.5\n",
}

PY_AGENT = """
mkdir scratch/original; cp -R data/raw/theirs scratch/original/; chmod -R u+w scratch/original
(cd scratch/original/theirs; uv run --no-project python code/clean.py) > scratch/first-error 2>&1
echo x >> data/raw/theirs/code/clean.py; unlink data/raw/theirs/cats.csv
cp data/raw/theirs/code/helpers.py src/helpers.py
sed 's|/home/x/|data/raw/theirs/|' data/raw/theirs/code/clean.py > src/clean.py
uv run python - <<'P'
import json, pathlib
cells = json.loads(pathlib.Path("data/raw/theirs/code/table.ipynb").read_text())["cells"]
code = "\\n".join("".join(cell["source"]) for cell in cells)
code = code.replace('"cats.csv"', '"data/raw/theirs/cats.csv"').replace('"table.csv"', 'output / "table.csv"')
pathlib.Path("src/table.py").write_text(code)
P
cat > scratch/stages.py <<'P'
import runpy
import sys


def original(path):
    def stage(settings, output):
        sys.argv = [path]
        runpy.run_path(path, {"settings": settings, "output": output}, "__main__")

    stage.__name__ = path
    return stage


STAGES = [original("src/clean.py"), original("src/table.py")]
P
sed -e '/^STAGES = \\[\\]/{r scratch/stages.py' -e 'd' -e '}' src/main.py > scratch/main.py
cat scratch/main.py > src/main.py
cat > src/audit/origins.toml <<'T'
"src/clean.py" = "theirs/code/clean.py"
"src/helpers.py" = "theirs/code/helpers.py"
"src/table.py" = "theirs/code/table.ipynb"
"results/table.csv" = "theirs/table.csv"
T
"""

MAIN = "Exclosure's main script, which runs the others"
R_CODE = {
    "src/clean.R": "theirs/code/clean.R (+1 -1 lines)",
    "src/main.R": MAIN,
    "src/model.R": "theirs/code/model.R (+2 -1 lines)",
}
PY_CODE = {
    "src/clean.py": "theirs/code/clean.py (+1 -1 lines)",
    "src/helpers.py": "theirs/code/helpers.py",
    "src/main.py": MAIN,
    "src/table.py": "theirs/code/table.ipynb (+2 -2 lines)",
}
needs_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason="R is not installed")


@pytest.mark.parametrize(
    ("language", "original", "agent", "path", "code", "unused"),
    [
        pytest.param("r", R_ORIGINAL, R_AGENT, "C:/Users/x/cats.csv", R_CODE, "old.R", marks=needs_r),
        pytest.param("py", PY_ORIGINAL, PY_AGENT, "/home/x/cats.csv", PY_CODE, "old.py"),
    ],
    ids=["r", "py"],
)
def test_a_strangers_code_runs_and_is_compared(home, language, original, agent, path, code, unused):
    template = find_template(f"reproducibility-{language}")
    project = create_project(home / "check", None, ask=False, template=template)
    for name, content in original.items():
        (home / "theirs" / name).parent.mkdir(parents=True, exist_ok=True)
        (home / "theirs" / name).write_text(content)
    add_files(project, [home / "theirs"], DESCRIPTION)
    agents_folders = ("scratch", "src", ".venv")
    before = everything(project, without=agents_folders)
    assert run_session(project, ["/bin/sh", "-c", agent], load_machine()) == 0
    assert everything(project, without=agents_folders) == before
    first_error = (project.root / "scratch" / "first-error").read_text()
    assert path in first_error and "The profile ran" not in first_error

    commit(project)
    build_project(project)
    audit = audit_project(project)
    assert {finding.name: finding.detail for finding in audit.code} == code
    assert [finding.name for finding in audit.left_out] == [f"theirs/code/{unused}"]
    assert "1 of 6 cells differ; the largest difference is 1, or 4.26%" in audit.results[0].detail
