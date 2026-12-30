# Create and share a template

A template lists the folders and packages for one type of project. It can also say where agents can write, limit what they can use, and give them extra instructions. It holds no code.

## Create a template

To copy the structure of a project that you already have:

```bash
exclosure template create NAME --from ~/Projects/my-project
```

Exclosure copies the names of the folders and packages, but none of the files. It also copies the section **This type of project** from `AGENTS.md`, if there is one.

To lock settings and manuscripts in every project of this type, set `high_security = true` in the template.

To answer questions instead, leave out `--from`. To change a template later, edit the file that Exclosure names.

## Choose where agents can write

List any of `src`, `tests`, and `scratch`:

| Setting | What agents can do |
|---|---|
| `agents_can_write = ["src", "tests", "scratch"]` | Write the analysis and its tests |
| `agents_can_write = ["scratch"]` | Read and run the analysis, and keep notes and their own scripts |
| `agents_can_write = []` | Read and run the analysis, and answer in the conversation |

Without this setting, agents can write only to `scratch/`. No template can open any other folder. To change a project later, edit the same setting in its `exclosure.toml`, and what `AGENTS.md` says about it.

## Limit the network

Add the same lines as in a project's `exclosure.toml`. [Limit network access](limit-network-access.md) explains the choices:

```toml
[network]
access = "ask"
sites = ["pypi.org"]
```

## Limit memory and processes

These limits [work only on Linux](limit-memory-and-processes.md):

```toml
[limits]
memory = "16G"
processes = 500
```

## Check someone else's work

To make a template for checking other people's code, add `restructure`. It says how far agents may change the original:

| Setting | What agents may do |
|---|---|
| `restructure = "whole"` | Turn each original script into one file, and change only what stops it running |
| `restructure = "reorganize"` | Do the same first, then split and merge files |

This setting adds the steps for a check to `AGENTS.md`. To see an example, run `exclosure template show reproducibility-r`.

## Add settings to decide

Some types of project always need the same choices. To put them in each new project's `config.toml`, add them to the template, above `[network]`:

```toml
settings = """
[cleaning]
max_age = 90    # DECIDE: the oldest age to believe.
"""
```

Put each setting on one line, and mark it `DECIDE`. A build stops until the user replaces that word with a reason, so a template cannot make a scientific choice for them.

## Add instructions for agents

Every project gets the same shared instructions in `AGENTS.md`. To add some for this type of project, put them in the template, above `[network]`:

```toml
instructions = """
- Use the survey weights in every estimate.
- Report the response rate with each result.
"""
```

They go at the end of `AGENTS.md`, which tells agents to follow the shared instructions if the two disagree. They cannot change what an agent is able to do, because the sandbox decides that.

The one exception is who makes the scientific choices. The shared instructions tell agents to ask you about any that could change the conclusions. To let agents make some of these, say which, such as `- Choose the priors yourself, and list them when you finish.` The templates that come with Exclosure do not do this, so that the science stays with you.

## Make a template for R

Set `language = "r"`, and list packages from CRAN by name:

```toml
language = "r"
packages = ["brms", "ggplot2"]
```

Exclosure looks up the newest versions when you create a project, and writes them to `renv.lock`. Without `language`, a template is for Python.

## Use a template

```bash
exclosure new ~/Projects/new-project --template NAME
```

## Upload a template

You need a Git repository that you can push to. It can be empty. You can keep many templates in one repository.

```bash
exclosure template upload NAME ADDRESS
```

Exclosure adds the template to the folder `templates/` in that repository, then commits and pushes it under your name. Anyone who can read the repository can see it.

## Download templates

```bash
exclosure template download ADDRESS
```

The address can be a Git repository, a file, or a web address that ends in `.toml`. Exclosure shows each template and asks before it saves it. Check three parts before you agree:

- **Where agents can write**, because the template chooses this for the project.
- **Packages**, because creating a project from the template adds them to that project.
- **Instructions for agents**, because your agents will read them.
