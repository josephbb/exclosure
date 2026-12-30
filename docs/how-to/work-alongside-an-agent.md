# Work alongside an agent

Use this guide if you edit the project yourself while an agent works, or if you want to change what agents are told.

## Start from VS Code

1. Open the project's folder in [VS Code](https://code.visualstudio.com).
2. In the [integrated terminal](https://code.visualstudio.com/docs/terminal/basics), run `exclosure start`.

### Use the OpenCode extension

The [OpenCode extension](https://marketplace.visualstudio.com/items?itemName=sst-dev.opencode) for VS Code can tell the agent which file or lines you mean, so that you don't have to type them.

::: {.callout-warning title="Don't start the agent with the extension"}
Its OpenCode button starts OpenCode without Exclosure, so nothing protects your data. So does the shortcut **Command+Shift+Escape**, or **Control+Shift+Escape** on Linux.
:::

Start the agent yourself instead. The extension finds it by the name of its terminal:

1. In VS Code, open a new terminal.
2. Open the Command Palette, and choose **Terminal: Rename**. Name the terminal `opencode`.
3. In that terminal, run `exclosure start`.
4. Look for **PROTECTED by Exclosure** below the box where you type.

To point the agent to some code, select the lines in the editor. Then press **Command+Option+K**, or **Control+Alt+K** on Linux. The extension adds the file and the line numbers to your message.

## Check that a session is protected

Look for **PROTECTED by Exclosure** below the box where you type. To check every agent in the project, open another terminal and run:

```bash
exclosure status
```

This finds OpenCode, Claude Code, and Codex, but no other agents.

Never type your passphrase in an agent's window, because an agent can show anything there. Exclosure asks for it only when you seal data, approve code, or build.

## Edit your own files

You can edit your settings, manuscript, and code at any time, even while an agent runs. Only sealed data and their records are read-only.

An agent that you start without Exclosure can edit those files too. If that worries you, make your settings and manuscript read-only during sessions as well:

1. In `exclosure.toml`, set `high_security = true`.
2. Start a new session.

To edit one of these files later, choose **Overwrite** when VS Code asks, or run `chmod u+w FILE` first.

## Change the agent's instructions

`AGENTS.md` tells agents how to work in your project. You can edit it, but agents can't. After any change, no session starts until you sign the new version:

```bash
exclosure sign
```

Exclosure shows what changed since your last commit, and asks whether agents should follow it. If you didn't make the change, answer `no`, and find out what did.

For a project that you cloned, see [Sign a project on this computer](sign-on-this-computer.md).

## Keep trials out of a commit

New projects ignore `scratch/` in Git. Copy a setting you accept into `config.toml`. Review the staged files with `git diff --cached --stat` before committing. To share a specific note deliberately, use `git add -f -- scratch/notes.md`.

For an existing project, add `/scratch/` to the top-level `.gitignore`. Run `git ls-files -- scratch` to find files Git already tracks. Review that list before running `git rm -r --cached -- scratch` to stop tracking them. Commit the change. Your local copies stay in place. Earlier commits still contain those files.
