<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/site/logo-dark.svg">
    <img alt="Exclosure" src="docs/site/logo-light.svg" width="360">
  </picture>
</h1>

[![Tests](https://github.com/josephbb/exclosure/actions/workflows/tests.yml/badge.svg?branch=next)](https://github.com/josephbb/exclosure/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/josephbb/exclosure)](https://github.com/josephbb/exclosure/releases)
[![Learn: lessons](https://img.shields.io/badge/learn-lessons-brightgreen.svg)](https://exclosure.dev/tutorials/)
[![License: GPL 3](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/19091/badge)](https://www.bestpractices.dev/projects/19091)
[![Documentation: exclosure.dev](https://img.shields.io/badge/docs-exclosure.dev-blue.svg)](https://exclosure.dev)

> [!WARNING]
> **Exclosure is experimental. Do not use it with sensitive data.**
>
> Exclosure has undergone limited testing on a few computers. It derives much of its protection from [nono](https://github.com/nolabs-ai/nono), but may still have gaps. Agents can read what is in your project, and hosted models will send that data to their provider, where it may be stored or processed.
>
> Until version 1.0, commands and project files may still change. The [release notes](CHANGELOG.md) say what to do when you update.

Exclosure lets AI agents help with an analysis while protecting the raw data from changes. It seals data with signed hashes, runs agents in a sandbox, and checks that nothing has changed.

## Install

On a Mac with [Homebrew](https://brew.sh), run:

```bash
brew install josephbb/tap/exclosure anomalyco/tap/opencode-v2
```

This also installs Git, uv, and nono. Start OpenCode once and connect it to a model. Then set up your computer:

```bash
exclosure setup
```

On Linux, you need version 6.2 or later, which `uname -r` shows. On Ubuntu or Debian, run:

```bash
sudo apt install git curl
```

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
curl -fsSL https://nono.sh/install.sh | sh
```

```bash
curl -fsSL https://opencode.ai/v2/install | bash
```

On Fedora, start with `sudo dnf install git curl` instead. The last three commands each download an installer and run it. Then open a new terminal. We have tested Exclosure on Ubuntu 26.04, where [some protections are weaker](docs/how-to/install.md#on-linux).

Start OpenCode once and connect it to a model. Then install Exclosure, which also sets up your computer:

```bash
git clone https://github.com/josephbb/exclosure.git && ./exclosure/install.sh
```

For a Mac without Homebrew, for R, and for updates, see [Install Exclosure](docs/how-to/install.md).

## Quick start

Do these steps yourself, except for the agent's work in step 3. If an agent seals the data or approves the code, it vouches for its own work.

1. Create a project, and answer the questions:

   ```bash
   exclosure new ~/Projects/my-analysis
   ```

   ```bash
   cd ~/Projects/my-analysis
   ```

2. Seal your raw data, and commit the project. Put the path of your own file or folder in place of `PATH`:

   ```bash
   exclosure data add PATH
   ```

   ```bash
   git add . && git commit -m "Start project"
   ```

   From now on, nobody can change the sealed data without you finding out.

3. Start an agent, and ask it for the analysis. When it has finished, type `/exit`:

   ```bash
   exclosure start
   ```

4. Read the code in `src/`. Once you're satisfied with it, commit it:

   ```bash
   git add . && git commit -m "Add the analysis"
   ```

5. Approve the code and build the results. Exclosure runs the code in a clean copy of the project, without the agent and without the internet:

   ```bash
   exclosure build
   ```

6. Check that the data, the code, and the results in `results/` belong together. Then commit them:

   ```bash
   exclosure verify
   ```

   ```bash
   git add . && git commit -m "Build results"
   ```

To try this first with three made-up measurements, follow [Lesson 1](docs/tutorials/first-project.md). It explains each step.

## Use

| Command | What it does |
|---|---|
| `exclosure update` | Install the newest release, once its signature is checked |
| `exclosure new FOLDER` | Create a project from a template |
| `exclosure package add NAME` | Add a package to the project, without running its code on your computer |
| `exclosure data add PATH` | Seal raw data: files, folders, zips, or a Git repository |
| `exclosure data download SCRIPT` | Run an approved script that fetches data, and seal what it downloads |
| `exclosure show` | Draw the project's folders, colored by who can change them |
| `exclosure start` | Start a protected agent session |
| `exclosure restore` | Undo what the last agent session changed in the code |
| `exclosure history` | Show what earlier agent sessions changed, and which sites they reached |
| `exclosure sign` | Sign `AGENTS.md` and the sealed data on this computer, so that agents can start |
| `exclosure status` | Show which running agents are protected |
| `exclosure key` | Set up API keys for downloads, which agents and scripts never see |
| `exclosure network` | Show or limit what agents can reach on the network, or have nono ask you |
| `exclosure run` | Try the code, which can write only to `scratch/` |
| `exclosure approve` | Sign the committed code, once you have read it |
| `exclosure build` | Produce the results from approved code, and record how |
| `exclosure verify` | Check the data, the code, and the results |
| `exclosure audit` | Compare the project with someone else's original |
| `exclosure template` | Create, download, and upload templates |

## Read more

These pages are also at [exclosure.dev](https://exclosure.dev).

- **Tutorials:** [Learn Exclosure](docs/tutorials/index.md), in six lessons
- **How-to guides:** [Install Exclosure](docs/how-to/install.md), [Troubleshooting](docs/how-to/troubleshoot.md), [Work alongside an agent](docs/how-to/work-alongside-an-agent.md), [Sign a project on this computer](docs/how-to/sign-on-this-computer.md), [See what past sessions did](docs/how-to/see-past-sessions.md), [Undo what an agent changed](docs/how-to/undo-a-session.md), [Add and remove data](docs/how-to/add-and-remove-data.md), [Download data with a script](docs/how-to/download-data.md), [Add a package](docs/how-to/add-a-package.md), [Create and share a template](docs/how-to/share-a-template.md), [Limit network access](docs/how-to/limit-network-access.md), [Limit memory and processes](docs/how-to/limit-memory-and-processes.md), and [Check whether someone else's results reproduce](docs/how-to/check-reproducibility.md)
- **Reference:** [Commands](docs/reference/commands.md)
- **Explanation:** [Design decisions](docs/decisions/)

## Status

This is an experimental version, tested on macOS and Ubuntu 26.04 with nono 0.84.0 and OpenCode 2.5.1 and 2.6.7. It protects sealed data from changes by agents and builds results from approved code. It can run the code again to check that the results repeat. It does not yet compare results before and after a change, or check a manuscript's numbers. It can build Python projects that use uv and R projects that use renv.

[Network limits](docs/how-to/limit-network-access.md) work on macOS and on Linux after the one-time setup. [Memory and process limits](docs/how-to/limit-memory-and-processes.md) work only on Linux.

## Get help and take part

- **Report a problem or suggest an improvement:** open an [issue](https://github.com/josephbb/exclosure/issues).
- **Report a security problem:** use the [private form](SECURITY.md).
- **Contribute:** see [how to change Exclosure and run its tests](CONTRIBUTING.md). Unreleased work is on the [`next` branch](https://github.com/josephbb/exclosure/tree/next).
- **See what is new:** read the [release notes](CHANGELOG.md).

## License

Copyright (C) 2026 Joe Bak-Coleman.

| Part | License | What it means |
|---|---|---|
| Code | [GPL 3](LICENSE) | You can use, change, and share it. If you share a changed version, you must share its source under the same license. |
| Starter files, in `template/` and `src/exclosure/templates/` | [CC0 1.0](template/LICENSE) | No conditions. Exclosure copies them into your projects, and your analysis stays yours. |
| Documents, in `docs/` | [CC BY 4.0](docs/LICENSE) | You can share and adapt them if you give credit. |

The fonts in `docs/site/fonts/` have their own open licenses, which are in the same folder. Exclosure comes with no warranty.
