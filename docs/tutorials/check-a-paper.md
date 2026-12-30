# Check someone else's results {.human-tested}

Code that comes with a paper often doesn't run on another computer. An agent can fix it, but then you need to know exactly what it changed. In this tutorial, you check a small made-up paper with two typical problems, and see every change to its code. You don't need a model, because you paste in what the agent would write.

Before you start, finish the [lessons](index.md), or at least [set up your computer](set-up-your-computer.md). Have your passphrase ready, because Exclosure asks for it when you seal data or approve code.

## 1. Make the paper

Real papers come from an archive or a Git repository. This one has a script, its data, and the result that the authors reported:

```bash
mkdir -p ~/paper/code ~/paper/data ~/paper/output
printf 'plant,light,height_cm\na,sun,12.1\nb,sun,14.8\nc,shade,9.5\nd,shade,8.7\n' > ~/paper/data/plants.csv
printf 'light,mean_height_cm\nshade,9.1\nsun,13.54\n' > ~/paper/output/means.csv
cat > ~/paper/code/means.py <<'END'
import csv

rows = list(csv.DictReader(open("/Users/smith/Desktop/plants.csv")))
groups = {}
for row in rows:
    groups.setdefault(row["light"], []).append(float(row["height_cm"]))

with open("/Users/smith/Desktop/means.csv", "w") as file:
    file.write("light,mean_height_cm\n")
    for light in sorted(groups):
        file.write(f"{light},{round(sum(groups[light]) / len(groups[light]), 2)}\n")
END
```

## 2. Seal the original

Create a project for checking Python code, and seal the whole paper:

```bash
exclosure new ~/Projects/check --template reproducibility-py --defaults
cd ~/Projects/check
exclosure data add ~/paper --source "Made up for this tutorial" --received 2026-12-29 --license CC0
```

Now nobody can change the original, so you always have something to compare with.

## 3. Run it as you received it

You don't know what a stranger's code does, so run it with an agent's permissions:

```bash
exclosure sandbox -- python3 data/raw/paper/code/means.py
```

```text
FileNotFoundError: [Errno 2] No such file or directory: '/Users/smith/Desktop/plants.csv'
```

The script looks for a folder that exists only on the author's computer.

## 4. Add the agent's version

Suppose that an agent fixed the script. It changed the two paths, and nothing else:

```bash
cat > src/means.py <<'END'
import csv

rows = list(csv.DictReader(open("data/raw/paper/data/plants.csv")))
groups = {}
for row in rows:
    groups.setdefault(row["light"], []).append(float(row["height_cm"]))

with open(OUTPUT / "means.csv", "w") as file:
    file.write("light,mean_height_cm\n")
    for light in sorted(groups):
        file.write(f"{light},{round(sum(groups[light]) / len(groups[light]), 2)}\n")
END
```

Exclosure starts `src/main.py`, so the agent has that file run the script:

```bash
cat > src/main.py <<'END'
"""Run the authors' script, and tell it where to write."""

import argparse
import runpy
from pathlib import Path


def means(output):
    runpy.run_path("src/means.py", init_globals={"OUTPUT": output})


STAGES = [means]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("results"))
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    for stage in STAGES:
        stage(arguments.output)


if __name__ == "__main__":
    main()
END
```

The agent also says where each file came from:

```bash
cat > src/audit/origins.toml <<'END'
"src/means.py" = "paper/code/means.py"
"results/means.csv" = "paper/output/means.csv"
END
```

## 5. See what changed

```bash
exclosure audit
```

```text
The original: 3 sealed files, all as you received them.

Files in src/
  src/main.py   no stated original  Exclosure's main script, which runs the others
  src/means.py  changed             paper/code/means.py (+2 -2 lines)
```

Exclosure doesn't take the agent's word for this. It compared the files with the sealed originals itself. `(+2 -2 lines)` means that two lines were replaced.

Look at the changes in one file, line by line:

```bash
exclosure audit src/means.py
```

```text
-rows = list(csv.DictReader(open("/Users/smith/Desktop/plants.csv")))
+rows = list(csv.DictReader(open("data/raw/paper/data/plants.csv")))
...
-with open("/Users/smith/Desktop/means.csv", "w") as file:
+with open(OUTPUT / "means.csv", "w") as file:
```

Lines that start with `-` are the authors', and lines that start with `+` are the agent's. Only the two paths changed, and not the calculation.

## 6. Compare the results

Commit the agent's work, and build. Answer `yes`, and then say why the code is ready:

```bash
git add .
git commit -m "Make the authors' script run"
```

```bash
exclosure build
```

Then run the audit again:

```bash
exclosure audit
```

```text
Results
  results/means.csv  different  paper/output/means.csv: 1 of 6 cells differ; the largest difference is 0.09, or 0.66%
```

The code runs, but one of the two averages doesn't match. Compare them yourself:

```bash
diff data/raw/paper/output/means.csv results/means.csv
```

```text
< sun,13.54
---
> sun,13.45
```

The authors probably swapped two digits. Exclosure reports the difference, but it doesn't decide what it means. That is up to you, and perhaps a question for the authors.

## 7. Catch a change that nobody mentioned

An agent might be tempted to make the numbers match. Suppose that it adds a file, and doesn't say so:

```bash
echo 'print("sun,13.54")' > src/adjust.py
exclosure audit
```

```text
Files in src/
  src/adjust.py  no stated original
```

An agent can leave a file out of its list, but it can't hide the file from the audit.

## What you've seen

- The original stays sealed, so every change to it can be shown.
- `exclosure audit` checks the agent's own account against the sealed files.
- It says which results differ, and by how much. You decide whether they are close enough.

With a real paper, an agent also keeps a list of every problem that it met. For that, and for code in R, see [Check whether someone else's results reproduce](../how-to/check-reproducibility.md).

When you're done, you can delete `~/Projects/check` and `~/paper`.
