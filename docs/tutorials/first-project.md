# Create your first project

This tutorial takes you from an empty folder to results that you can trace to your data and to code that you approved. An agent helps, but it cannot change the data or the results. You need Git, uv, nono, and OpenCode 2. [Install Exclosure](../how-to/install.md) shows how to install them.

## 1. Install Exclosure

From the Exclosure folder, run:

```bash
./install.sh
```

This adds the `exclosure` command for your user, and adds it to your shell's PATH if needed. To update Exclosure later, run the script again.

## 2. Set up your computer

```bash
exclosure setup
```

Exclosure does the following:

- Asks for your name and creates a signing key. Choose a passphrase that you will remember. You need it each time you seal data or approve code.
- Checks that Git, uv, and nono are installed.
- Finds the newest working copy of OpenCode 2.
- Offers to give the agent a copy of your OpenCode settings, so that it can use the same models. The agent can read any API keys in that copy.

At the end, Exclosure lists each part as *ready* or *NOT READY*, with a next step for each problem. Run the command again at any time to find out what is wrong. It asks only about things that have changed.

If your API keys are in a file of `NAME=value` lines, add `--env-file PATH`.

## 3. Create a project

```bash
exclosure new ~/Projects/my-project
```

Choose a template for your type of project. To see what each one contains, run `exclosure template show NAME`. For R, choose `r-analysis`, or `tidyverse` for all of the tidyverse packages. To check a paper's code instead of your own, see [Check whether someone else's results reproduce](../how-to/check-reproducibility.md). You can also [make and share your own](../how-to/share-a-template.md).

To skip questions, put the answers in a TOML file and add `--answers FILE`. Exclosure then asks only what the file leaves open.

## 4. Seal your data

```bash
cd ~/Projects/my-project
```

```bash
exclosure data add ~/Downloads/my-data.csv
```

Exclosure copies the file into `data/raw/`, records its hash, and signs the record. Your original stays where it was.

You can also give several files, a folder, or a zip. Exclosure unzips a zip and keeps its subfolders. It asks its questions once and signs once, however many files there are. Data from another source need a separate command, so that each source has its own description.

To see what is sealed, run `exclosure data list`. To take out a file or a whole folder, run `exclosure data remove NAME`, which moves it to `scratch/removed-data/`.

## 5. Check the project

```bash
exclosure verify
```

Read the lines marked *not checked*. They say what this result does not tell you.

To see the project's folders and who can change each one, run:

```bash
exclosure show
```

## 6. Commit

Agents cannot commit, so you review and commit all work yourself.

```bash
git add . && git commit -m "Start project"
```

Push to a remote server too. The remote copy of `records/` lets you notice if someone replaces the records on your computer.

## 7. Make the choices

The science is yours to decide. Before an agent starts, settle the choices that could change your results, such as which rows to leave out and which method to use. Write each one in `config.toml`, with your reason in a comment:

```toml
[cleaning]
max_age = 90        # The codebook flags higher values as errors.
```

Agents can read this file, but they cannot change it. You do not need to think of everything, because the agent asks about important choices that are missing.

## 8. Start the agent

```bash
exclosure start
```

Tell the agent what the code should do. For example:

> Write code that removes the rows that config.toml rules out, then averages weight by age. Save a table and a figure. If anything isn't settled, ask me.

The agent can write only to `src/`, `tests/`, and `scratch/`. To allow less, see [Choose where agents can write](../how-to/share-a-template.md#choose-where-agents-can-write). In VS Code, run this command in the integrated terminal. Do not use the OpenCode extension's button, which starts OpenCode without Exclosure.

Look for **PROTECTED by Exclosure** below the box where you type. If it is not there, the session is not protected.

To see which agents are running in the project, open another terminal and run:

```bash
exclosure status
```

Exclosure recognizes OpenCode, Claude Code, and Codex. It does not find other agents.

### Edit your own files

You can edit your settings, manuscript, and code at any time, even while an agent runs. Only sealed data and their records are read-only.

An agent that you start without Exclosure can edit those files too. If that worries you, set `high_security = true` in `exclosure.toml`. Each session then makes your settings and manuscript read-only as well. To edit one, choose **Overwrite** when VS Code asks, or run `chmod u+w FILE` first.

### Limit what the agent can reach

The agent can read your data, and by default it can reach any site. To change that, see [Limit network access](../how-to/limit-network-access.md). A limit makes a leak less likely, but does not rule one out, so do not use Exclosure with data that must stay private.

### Use another model

Give the model a name first. `exclosure agent list` shows the models that you can use:

```bash
exclosure agent add NAME MODEL
```

```bash
exclosure start NAME
```

### Answer its questions

The agent stops and asks if something could change your conclusions, such as a missing choice or a problem with the data. It suggests an answer and gives its reason, but the decision is yours. It records your answers and reasons in `scratch/config.toml`. Copy the ones that you want to keep to `config.toml`.

If more than one answer is reasonable, you can say "do it both ways". The agent then reports both results, and labels them a sensitivity check.

You can also ask it to decide for you. It marks that setting `DECIDE`. Before you build, choose the value yourself, and replace the note with your reason.

The agent makes smaller choices itself, and lists them when it finishes. Check that list, and look for choices that it does not mention when you read the code.

## 9. Try the code

An agent wrote the code in `src/`, so do not run it with your own permissions. This command lets it write only to `scratch/`:

```bash
exclosure run
```

The output is in `scratch/results/`. If `scratch/config.toml` exists, the code uses the settings there. To run another script, add its path, such as `exclosure run scratch/check.py`.

### Add a package

An agent can try a package, but only you can add it to the project. In a Python project, run:

```bash
uv add NAME
```

In an R project, run:

```bash
Rscript -e 'renv::install("NAME", lock = TRUE)'
```

## 10. Build the results

Read the code in `src/`. Ask the agent to take out anything that you do not want to keep. Commit the rest, then run:

```bash
exclosure build
```

Exclosure lists what has changed since your last approval, and asks whether you approve it. It then runs the approved code in a clean copy, without network access. The results go to `results/`, and a record of what made them goes to `records/builds/`.

The build uses only `config.toml`, and stops if a choice there is still marked `DECIDE`.

## 11. Commit the results

```bash
git add . && git commit -m "Build results"
```

```bash
exclosure verify
```

From now on, `exclosure verify` fails if the results, the code, or the data change after the build.
