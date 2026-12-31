# Install Exclosure

Exclosure runs on macOS and Linux. We have tested it only on macOS and Ubuntu 26.04. [Some protections are weaker on Linux](#on-linux). You need a terminal, and access to a model that OpenCode can use.

## 1. Install the programs that Exclosure uses

| Program | Purpose | Its own instructions |
|---|---|---|
| Git | Keeps the project's history | [git-scm.com](https://git-scm.com/downloads) |
| uv | Installs Exclosure, Python, and each project's packages | [uv's instructions](https://docs.astral.sh/uv/getting-started/installation/) |
| nono 0.84 or later | Runs agents and code in a sandbox | [nono's instructions](https://nono.sh/docs/cli/getting_started/installation) |
| OpenCode 2 | Runs the agent | [OpenCode's instructions](https://opencode.ai/docs/) |
| R, only for R projects | Runs the analysis | [cran.r-project.org](https://cran.r-project.org) |

Install them [with Homebrew](#with-homebrew), which installs Exclosure too, or [without it](#without-homebrew). Exclosure works the same either way. For a Linux distribution that this page does not mention, such as Arch or NixOS, see each program's own instructions.

### With Homebrew

On a Mac with [Homebrew](https://brew.sh), run:

```bash
brew install josephbb/tap/exclosure anomalyco/tap/opencode-v2
```

This installs Exclosure, Git, uv, nono, and OpenCode. Homebrew keeps its own copies of Git, uv, and nono, even if you have others. To use yours instead, install Exclosure [from its source](#from-its-source).

### Without Homebrew

On Linux, or on a Mac without Homebrew, each program has its own installer. Skip any program that you already have. The last three commands download a script and run it. To read a script first, open its address in a browser.

1. Install Git. On a Mac, it comes with Apple's command line tools:

   ```bash
   xcode-select --install
   ```

   On Ubuntu or Debian, install curl with it:

   ```bash
   sudo apt install git curl
   ```

   On Fedora:

   ```bash
   sudo dnf install git curl
   ```

2. Install uv:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

3. Install nono:

   ```bash
   curl -fsSL https://nono.sh/install.sh | sh
   ```

4. Install OpenCode:

   ```bash
   curl -fsSL https://opencode.ai/v2/install | bash
   ```

5. Open a new terminal, so that it can find the new commands.

If this is your first time using Git, [set your Git identity](../tutorials/set-up-your-computer.md#set-your-git-identity) for commits and signed approvals.

### On Linux

You need Linux 6.2 or later, because on an older one an agent could empty your sealed files. Ubuntu 24.04, Debian 13, and current versions of Fedora are new enough. To see your version, run:

```bash
uname -r
```

Once nono is installed, check that its sandbox works on your computer:

```bash
nono setup --check-only
```

These parts differ from a Mac:

| Part | On Linux |
|---|---|
| Network access | `exclosure network` can limit this. The analysis in a build runs without network access after package installation. [[Linux]{.osflag .linux} A network limit needs a one-time setup first. See [Limitations](../explanation/limitations.md#advanced).]{.osnote .linux} |
| Your models' keys | nono hides them from the agent, as on a Mac. [[Linux]{.osflag .linux} This needs the same one-time setup first. See [Limitations](../explanation/limitations.md#advanced).]{.osnote .linux} |
| File permissions | An agent can change who may open your files, even outside the project. It cannot read or change them itself, but on a shared computer other people could then read them. |
| Session history | It lists the files that changed. With a network limit, it also lists the sites. |
| Output by name | A command that runs directly in the terminal cannot open `/dev/stdout` or `/dev/stderr`. Use `>&1` or `>&2` instead. |
| Several processes | Python code can use several processes at once, as PyMC does. [[Linux]{.osflag .linux} This needs the same one-time setup first. See [Limitations](../explanation/limitations.md#using-several-processes-on-linux).]{.osnote .linux} |
| Memory and processes | You can [limit them](limit-memory-and-processes.md), which works only on Linux. |

Without the one-time setup, Exclosure leaves out each model that needs a key. If you cannot do the setup, sign in for the agent instead. Create a project first. Then run this in the project's folder:

```bash
exclosure start auth login
```

The agent can read the key or the sign-in that you give it this way.

### Then connect a model

Start OpenCode once, and connect it to a model. If you prefer the OpenCode desktop app, you can use it instead of the command.

When you run `exclosure setup`, it offers to give agents a copy of your OpenCode settings, so that they can use the same models. The copy leaves out your models' API keys. What an agent can see of a key depends on how you connect:

- **A key in your own OpenCode settings:** nono adds the key to the agent's requests. The agent can use it, but not read it. On Linux, this needs a [one-time setup](#on-linux).
- **A sign-in,** such as a ChatGPT account: the agent can read it.
- **A key that you give the agent** with `exclosure start auth login`: the agent can read it.

If your keys are in a file of `NAME=value` lines, run `exclosure setup --env-file PATH`. Exclosure doesn't use keys from your shell's variables, because agents can read those.

### For R projects

On Ubuntu or Debian, run `sudo apt install r-base r-base-dev`. Exclosure uses packages that are ready to run where it can, and builds the others.

On Ubuntu 24.04, installing the R package `fs` can fail because `libuv.so.1` or `uv.h` is missing. Install [Ubuntu's libuv development package](https://packages.ubuntu.com/noble/libuv1-dev) and retry the build. It provides the header for source packages and installs the runtime library for binary packages.

```bash
sudo apt install libuv1-dev
```

On a Mac, install R from CRAN, even if you have another copy. It can use packages that are ready to run, while a copy from Nix must build each one. If there are several copies, Exclosure uses the one from CRAN.

If the packages cannot be installed from the usual copy of CRAN, Exclosure tries CRAN's main site once. It does this only for a project whose `renv.lock` names no other site.

### Tested versions

Exclosure has been tested only on macOS and Ubuntu 26.04, with nono 0.84.0, and OpenCode 2.5.1 and 2.6.7. `exclosure start` tests the sandbox before each session, and stops if a protection does not work.

## 2. Install and set up Exclosure

### With Homebrew {#set-up-with-homebrew}

Exclosure is already installed. Set up your computer:

```bash
exclosure setup
```

### From its source

```bash
git clone https://github.com/josephbb/exclosure.git && ./exclosure/install.sh
```

This downloads Exclosure and installs it. It names any program that is still missing, with the command that installs it. The first time, it then sets up your computer.

You can delete the `exclosure` folder afterward.

### Choose a passphrase

The setup asks you to choose a passphrase. [Save it somewhere safe](../tutorials/set-up-your-computer.md#save-your-passphrase), because nobody can recover it for you.

Both ways install the same versions of other packages that Exclosure was tested with, and stop if one was changed since.

## Update Exclosure

If Homebrew installed Exclosure, run:

```bash
brew update && brew upgrade josephbb/tap/exclosure
```

Otherwise, run:

```bash
exclosure update
```

This installs the newest release, but only if it is signed with a key that your version already knows. Someone who takes over our GitHub account can't make such a signature. Homebrew doesn't check it.

Then read what to do after the update in the [release notes](https://github.com/josephbb/exclosure/blob/main/CHANGELOG.md). A project from an earlier version may need [new signatures](sign-on-this-computer.md).

Version 0.1.5 and earlier don't have `exclosure update`. To update one of them, install the newest version [from its source](#from-its-source).

## Remove Exclosure

1. End every agent session.

2. If Homebrew installed Exclosure, run:

   ```bash
   brew uninstall exclosure
   ```

   Otherwise, run:

   ```bash
   uv tool uninstall exclosure
   ```

Your projects, your settings, and your signing key stay, so you can install Exclosure again later. OpenCode stays too, because it is a separate program.

### Delete its files too

If you were only trying Exclosure, or won't use it again, you can also delete what it keeps outside your projects.

::: {.callout-warning title="You can't undo these steps"}
The commands delete the files at once, without asking. Copy them exactly.
:::

1. Delete the agents' files, the downloaded packages, and the history of past sessions. This also deletes any sign-in or key that you gave an agent.

   ```bash
   rm -rf ~/.local/share/exclosure
   ```

   For the projects that you keep, `exclosure history` and `exclosure restore` can't bring back earlier sessions after this.

2. Delete your settings, and the key that nono uses to check your projects:

   ```bash
   rm -rf ~/.config/exclosure
   ```

   If you install Exclosure again, run `exclosure setup`. Then [sign each project](sign-on-this-computer.md) again.

3. Delete the projects that you made only to try it. Each one is an ordinary folder, so you can move it to the trash. First check that it doesn't hold the only copy of your data.

4. If you did the [one-time setup on Linux](../explanation/limitations.md#advanced), and use nono for nothing else, undo it:

   ```bash
   sudo apparmor_parser -R /etc/apparmor.d/nono
   sudo rm /etc/apparmor.d/nono
   ```

**Keep your signing key** if you have a project that you want to keep. Without it, you can't seal more data or approve new code there as the same person. Other people can still check the project. If you never used the key for anything that you want to keep, delete `exclosure_ed25519` and `exclosure_ed25519.pub` from `~/.ssh`, and your backup of them.

## Next step

[Lesson 1: Get your first result](../tutorials/first-project.md).
