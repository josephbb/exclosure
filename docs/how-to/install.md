# Install Exclosure

Exclosure runs on macOS. You need a terminal, and access to a model that OpenCode can use.

## 1. Install the programs that Exclosure uses

| Program | Purpose | Other ways to install it |
|---|---|---|
| Git | Keeps the project's history | [git-scm.com](https://git-scm.com/downloads) |
| uv | Installs Exclosure, Python, and each project's packages | [uv's instructions](https://docs.astral.sh/uv/getting-started/installation/) |
| nono 0.68 or later | Runs agents and code in a sandbox | [nono's instructions](https://nono.sh/docs/cli/getting_started/installation) |
| OpenCode 2 | Runs the agent | [OpenCode's instructions](https://opencode.ai/docs/) |
| R, only for R projects | Runs the analysis | [cran.r-project.org](https://cran.r-project.org) |

With [Homebrew](https://brew.sh), run:

```bash
brew install git uv nono
```

```bash
brew install anomalyco/tap/opencode-v2
```

The OpenCode desktop app also works. Before you continue, start OpenCode once and connect it to a model.

On a Mac, install R from CRAN, even if you have another copy. It can use packages that are ready to run, while a copy from Nix must build each one. If there are several copies, Exclosure uses the one from CRAN.

Exclosure has been tested only on macOS, with nono 0.68.0 and 0.84.0. `exclosure start` tests the sandbox before each session, and stops if a protection does not work.

## 2. Install Exclosure

Download Exclosure:

```bash
git clone https://github.com/josephbb/exclosure.git
```

```bash
cd exclosure
```

Then install it, and set up your computer:

```bash
./install.sh
```

```bash
exclosure setup
```

To update Exclosure later, run `git pull`, then `./install.sh` again. To remove it, run `uv tool uninstall exclosure`.

## Next step

[Create your first project](../tutorials/first-project.md).
