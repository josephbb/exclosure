# Catch up {.human-tested}

Use this page to start in the middle of the [lessons](index.md), or to get back on track if something went wrong. It makes the project for you, with code that we wrote in place of an agent's. You still need to [set up your computer](set-up-your-computer.md) first.

If you already have a folder called `~/Projects/plants`, rename it or delete it.

## To start at Lesson 2 or 3

Create the project, and seal the data:

```bash
printf 'plant,height_cm\na,12.1\nb,14.8\nc,13.6\n' > ~/plants.csv
exclosure new ~/Projects/plants --template analysis --defaults
cd ~/Projects/plants
exclosure data add ~/plants.csv --source "Made up for this lesson" --received 2026-12-29 --license CC0
```

Add the code:

```bash
cat > src/main.py <<'END'
"""Average the plants' heights."""

import argparse
import csv
import tomllib
from pathlib import Path


def mean_height(settings, output):
    with open("data/raw/plants.csv") as file:
        heights = [float(row["height_cm"]) for row in csv.DictReader(file)]
    answer = f"{sum(heights) / len(heights):.1f} cm, from {len(heights)} plants"
    (output / "mean_height.txt").write_text(answer + "\n")
    print(answer)


STAGES = [mean_height]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--output", type=Path, default=Path("results"))
    arguments = parser.parse_args()
    settings = tomllib.loads(arguments.config.read_text())
    arguments.output.mkdir(parents=True, exist_ok=True)
    for stage in STAGES:
        stage(settings, arguments.output)


if __name__ == "__main__":
    main()
END
git add .
git commit -m "Average the heights"
```

Build the result. Answer `yes`, and say why the code is ready:

```bash
exclosure build
```

```bash
git add .
git commit -m "Build results"
```

You can now start [Lesson 2](break-the-protections.md) or [Lesson 3](keep-your-choices.md).

## To start at Lesson 4

Follow the steps above first. Then add the fourth plant, and your choice about it:

```bash
printf 'plant,height_cm\nd,155.0\n' > ~/more-plants.csv
exclosure data add ~/more-plants.csv --source "Made up for this lesson" --received 2026-12-29 --license CC0
```

```bash
cat > config.toml <<'END'
[cleaning]
max_height_cm = 40  # This species never grows taller than 40 cm.
END
```

Replace the code with a version that uses both:

```bash
cat > src/main.py <<'END'
"""Average the plants' heights."""

import argparse
import csv
import tomllib
from pathlib import Path


def mean_height(settings, output):
    tallest = settings["cleaning"]["max_height_cm"]
    heights = []
    for name in ["plants.csv", "more-plants.csv"]:
        with open(f"data/raw/{name}") as file:
            heights += [float(row["height_cm"]) for row in csv.DictReader(file)]
    kept = [height for height in heights if height <= tallest]
    answer = f"{sum(kept) / len(kept):.1f} cm, from {len(kept)} of {len(heights)} plants"
    (output / "mean_height.txt").write_text(answer + "\n")
    print(answer)


STAGES = [mean_height]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--output", type=Path, default=Path("results"))
    arguments = parser.parse_args()
    settings = tomllib.loads(arguments.config.read_text())
    arguments.output.mkdir(parents=True, exist_ok=True)
    for stage in STAGES:
        stage(settings, arguments.output)


if __name__ == "__main__":
    main()
END
git add .
git commit -m "Leave out plants above 40 cm"
```

Build again, and answer the questions as before:

```bash
exclosure build
```

```bash
git add .
git commit -m "Build results"
```

You can now start [Lesson 4](swap-a-file.md).

## To start at Lesson 5 or 6

Follow all the steps above first. Then swap in the corrected file:

```bash
printf 'plant,height_cm\nd,15.5\n' > ~/more-plants.csv
exclosure data remove more-plants.csv
```

```bash
exclosure data add ~/more-plants.csv --source "Corrected for this lesson" --received 2026-12-29 --license CC0
```

```bash
git add .
git commit -m "Swap in the corrected height of plant d"
```

```bash
exclosure build
```

```bash
git add .
git commit -m "Build results"
```

You can now start [Lesson 5](undo-an-agents-work.md) or [Lesson 6](share-a-project.md).
