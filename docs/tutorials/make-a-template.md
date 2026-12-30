# Make your own template {.human-tested}

If you run the same kind of study again and again, each project should start from the same rules. In this tutorial, you turn your rules into a template, share it with your group, and start a project from it. You don't need a model or an account.

This example is for a group that surveys plants and writes their own code, but simply wants to use agents to write tests. They have three rules:

- People write the analysis. Agents may only write tests for it.
- A minimum number of plants is required before a site is considered sufficiently sampled.
- Reports always say how many plants are behind each number.

Before you start, finish the [lessons](index.md), or at least [set up your computer](set-up-your-computer.md).

## 1. Start from a project that you like

Create a project, and give it a folder that your studies always need:

```bash
exclosure new ~/Projects/first-survey --template analysis --defaults
mkdir -p ~/Projects/first-survey/src/sites
touch ~/Projects/first-survey/src/sites/.gitkeep
```

Turn its structure into a template:

```bash
exclosure template create plant-survey --from ~/Projects/first-survey --description "Our plant surveys"
```

Exclosure copies the names of the folders and packages, but no code or data. At the end, it says where it saved the template:

```text
Saved in ~/.config/exclosure/templates/plant-survey.toml.
```

## 2. Write down the rules

Open that file in your editor, or replace it with this version. If Exclosure named another place, use that one:

```bash
cat > ~/.config/exclosure/templates/plant-survey.toml <<'END'
name = "plant-survey"
description = "Our plant surveys"
language = "python"
raw_data = true
packages = []
high_security = false

# People write the analysis. Agents write tests for it.
agents_can_write = ["tests", "scratch"]

# Each study sets its own minimum.
settings = """
[sites]
min_plants = 10    # DECIDE: the fewest plants for a site to be sufficiently sampled.
"""

instructions = """
- Always report how many plants each number is based on.
"""

[network]
access = "open"
sites = []

[folders]
"src/data" = "Read and clean the data"
"src/figures" = "Draw the figures"
"src/sites" = "Compare the sites"
END
```

The three rules work in different ways:

| Rule | Where it is | What makes it hold |
|---|---|---|
| Who writes the analysis | `agents_can_write` | The sandbox refuses anything else |
| The minimum number of plants | `settings` | A build stops until someone decides |
| What to report | `instructions` | Nothing. Agents read it, but may not follow it |

Put a rule in the first or second place if it must hold.

Check that Exclosure can read your template:

```bash
exclosure template show plant-survey
```

## 3. Share it

Templates are shared through a Git repository. Here, a folder on your own computer stands in for one on a server:

```bash
git init --bare ~/templates.git
exclosure template upload plant-survey ~/templates.git --yes
```

Without `--yes`, Exclosure asks before it uploads. Anyone who can read the repository can now get the template.

## 4. Play a new colleague

A new colleague doesn't have the template yet, so remove yours, and answer `yes`:

```bash
exclosure template remove plant-survey
```

Now get it from the repository:

```bash
exclosure template download ~/templates.git
```

Exclosure shows the template before it saves anything. Read it, especially what agents can write to and what they're told, because someone else wrote it. Then answer `yes`.

## 5. Start a study from it

```bash
exclosure new ~/Projects/second-survey --template plant-survey --defaults
cd ~/Projects/second-survey
exclosure show
```

The list shows the first rule. Only `tests/` and `scratch/` are marked `agents`, and `src/` is marked `you`.

Try to write analysis code, and then a test, with an agent's permissions:

```bash
exclosure sandbox -- sh -c 'echo "print(1)" > src/sites/compare.py'
```

```bash
exclosure sandbox -- sh -c 'echo "# A test" > tests/test_sites.py'
```

The first is refused, and the second works.

## 6. See the other two rules

The choice is waiting in the new project's settings:

```bash
grep DECIDE config.toml
```

```text
min_plants = 10    # DECIDE: the fewest plants for a site to be sufficiently sampled.
```

The 10 is only a suggestion. Commit the project, and try to build without deciding:

```bash
git add .
git commit -m "Start project"
```

```bash
exclosure build
```

```text
[CFG-6] config.toml still has choices for you to make:
```

Your instruction is at the end of what every agent reads:

```bash
tail -n 3 AGENTS.md
```

## What you've seen

- A template carries a group's folders, packages, permissions, choices, and instructions.
- It can say that a choice must be made, but it can't make the choice for anyone.
- You see what a template allows before you save it.

A template can also set R packages, network limits, and memory limits. For these, see [Create and share a template](../how-to/share-a-template.md). To see the ones that come with Exclosure, run `exclosure template list`.

When you're done, run `exclosure template remove plant-survey`. Then you can delete `~/Projects/first-survey`, `~/Projects/second-survey`, and `~/templates.git`.
