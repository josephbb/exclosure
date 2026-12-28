"""Run the whole analysis, one stage at a time, in order.

Run from the project folder:

    uv run python src/main.py

The settings come from config.toml and the output goes to results/, unless you give
others.
"""

import argparse
import tomllib
from pathlib import Path

# Add each stage here, in the order in which it must run. A stage is a function that
# takes the settings and the output folder, and raises an error if it fails.
STAGES = []


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the whole analysis.")
    parser.add_argument("--config", type=Path, default=Path("config.toml"), help="which settings to use")
    parser.add_argument("--output", type=Path, default=Path("results"), help="where to write")
    arguments = parser.parse_args()
    settings = tomllib.loads(arguments.config.read_text())
    arguments.output.mkdir(parents=True, exist_ok=True)
    for stage in STAGES:
        print(f"== {stage.__name__}", flush=True)
        stage(settings, arguments.output)


if __name__ == "__main__":
    main()
