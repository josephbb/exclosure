# Set up your computer {.human-tested}

::: {.callout-warning title="Do these steps yourself"}
These steps are for a person, not an agent. You choose a passphrase here, and an agent that runs the setup could choose it or see it. It could then seal data and approve code in your name, which defeats the purpose. Never give an agent your passphrase.
:::

You do this once. You need a Mac or a Linux computer, a terminal, and a model that an agent can use, such as one from a provider or one on your own computer.

## 1. Install the programs

Exclosure uses Git, uv, nono, and OpenCode 2.

### On a Mac

With [Homebrew](https://brew.sh), run:

```bash
brew install josephbb/tap/exclosure anomalyco/tap/opencode-v2
```

This installs Exclosure and all of the programs that it uses. If you don't use Homebrew, see [Install Exclosure](../how-to/install.md#without-homebrew).

### On Linux

You need Linux 6.2 or later. To see your version, run `uname -r`. On Ubuntu or Debian, run:

```bash
sudo apt install git curl
```

On Fedora, run `sudo dnf install git curl` instead. Each of the next three commands downloads an installer and runs it:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
curl -fsSL https://nono.sh/install.sh | sh
```

```bash
curl -fsSL https://opencode.ai/v2/install | bash
```

Open a new terminal, so that it can find the new commands. We have tested Exclosure on Ubuntu 26.04, where [some protections are weaker](../how-to/install.md#on-linux).

### Set your Git identity

If this is your first time using Git, set the name and email you want recorded in commits and signed approvals. Use your own details in these commands.

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

## 2. Connect a model

Start OpenCode once, and connect it to your model:

```bash
opencode
```

To leave OpenCode, type `/exit`.

## 3. Set up Exclosure

On a Mac with Homebrew, Exclosure is already installed. Run:

```bash
exclosure setup
```

Otherwise, install Exclosure, which then starts the setup by itself:

```bash
git clone https://github.com/josephbb/exclosure.git && ./exclosure/install.sh
```

Exclosure asks for your name, and creates a key that signs your work. It also asks you to choose a passphrase for the key. You need it each time you seal data, approve code, or build results.

::: {.callout-important title="Save your passphrase now"}
Nobody can recover it for you. If you lose it, you have to seal your data and approve your code again in every project. [Save it](#save-your-passphrase) before you go on.
:::

It may also offer to give agents a copy of your OpenCode settings, so that they can use the same models. Answer `yes`.

At the end, you see a list like this one:

```text
ready      git          /opt/homebrew/bin/git
ready      uv           /opt/homebrew/bin/uv
ready      Signing key  /Users/you/.ssh/exclosure_ed25519
ready      Sandbox      nono 0.84.0
ready      Agent        OpenCode 2.6.7 (/opt/homebrew/bin/opencode)
ready      Models       12 available

This computer is ready.
```

If a line says `NOT READY`, do what the next step below it says. Then run `exclosure setup` again.

::: {.osnote .linux}
[Linux]{.osflag .linux} A model that needs a key also needs a one-time setup first. See [Limitations](../explanation/limitations.md#advanced).
:::

What the agent can see of your API keys depends on your computer. See [Connect a model](../how-to/install.md#then-connect-a-model).

## 4. Save your passphrase

Put your passphrase in at least one safe place:

- A password manager. This is the best choice for most people.
- Paper, in a locked drawer or another safe place.
- A thumb drive that you keep unplugged.

Don't save it in a project, where agents can read it. Don't type it into a chat with an agent.

The passphrase works only together with your key, which is a file on this computer. So back up the key too. Copy both of its files to a thumb drive, and put the path to your own drive in place of `/Volumes/MY-DRIVE`:

```bash
cp ~/.ssh/exclosure_ed25519 ~/.ssh/exclosure_ed25519.pub /Volumes/MY-DRIVE/
```

Keep the passphrase and the key in different places. Anyone who has both can sign as you.

If you ever lose one of them, see [Troubleshooting](../how-to/troubleshoot.md).

## Next

[Lesson 1: Get your first result](first-project.md)
