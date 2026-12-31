# Limit network access

By default, agents can reach any site. You can have the sandbox program, nono, ask you about each new site. You can also limit agents to certain sites, or to your own computer.

::: {.osnote .linux}
[Linux]{.osflag .linux} A network limit needs a one-time setup first. See [Limitations](../explanation/limitations.md#advanced).
:::

| Choice | What agents can reach |
|---|---|
| `open` | Any site |
| `ask` | The sites that you list, and any other site that you agree to |
| `listed` | Only the sites that you list |
| `local` | No outside sites |

On macOS, an agent can also reach servers on this computer with every choice. On Linux, a session with a limit has its own `localhost`. This also applies to `open` while nono holds a model key. For a model running on the same computer, see [how to connect a local model on Linux](../explanation/limitations.md#advanced).

## Choose a limit for this computer

It applies to every project, from the next session on.

To have nono ask you, name the sites that need no question. Include the site of your model's provider:

```bash
exclosure network ask api.openai.com
```

To allow only certain sites, name them all in one command:

```bash
exclosure network listed api.openai.com
```

If you sign in to OpenAI with a ChatGPT account, use `chatgpt.com` and `auth.openai.com` instead. To allow every name that ends in `.example.org`, use `'*.example.org'`, with the quotation marks.

To block outside sites, run this command.

```bash
exclosure network local
```

To remove the limit:

```bash
exclosure network open
```

To see the current limit, run `exclosure network`.

## Answer a question about a site

With `ask`, a question like this one covers the agent's window when it tries to reach a new site:

```text
[nono] A connection through the nono proxy needs approval:
[nono]   Host:     pypi.org
[nono]   Port:     443
[nono]   Protocol: tcp
[nono]
[nono]   1) Allow once
[nono]   2) Always allow (this session)
[nono]   3) Deny once
[nono]   4) Always deny (this session)
```

1. Read the name after `Host`. If you agree, the agent can send anything to that site.
2. Wait a second, because nono ignores keys that come too early.
3. Type a number, then press Enter.

If you press only Enter, or don't answer within two minutes, nono refuses.

An answer lasts for one session at most. To allow a site in every session, add it to the list. The code that you try with `exclosure run` can cause the same question.

## Choose a limit for one project

Edit `[network]` in the project's `exclosure.toml`:

```toml
[network]
access = "listed"
sites = ["api.openai.com"]
```

A project can only tighten the computer's limit. From the loosest to the tightest, the choices are `open`, `ask`, `listed`, and `local`. If the computer and the project both list sites, only those that are on both lists count. A template can contain the same lines.

## If a program cannot connect

Programs that ignore the usual proxy settings can fail to connect through nono. Examples include SSH and many database clients. On macOS this applies even with `open`. On Linux it applies under a limit or while nono holds a model key.

1. Read the code that needs the connection. Outside the sandbox, it can do anything that you can.
2. Run it yourself, in an ordinary terminal.
3. Add what it fetched with `exclosure data add`.

## Know what changes

- Exclosure tests the limit before each session, and stops if it does not work.
- Exclosure installs the project's packages before a limited session starts, because the agent may be unable to. To add one, see [Add a package](add-a-package.md).
- While `exclosure package add` chooses versions, and while `exclosure run` and `exclosure build` install packages, uv or R can reach any site. After that, `exclosure run` has the same limit as an agent, because an agent may have written the code. The analysis in a build has no network access.
- OpenCode looks up new models only with `open`.

A limit does not stop every way out. For example, a hosted model receives what its agent reads. To see which sites an agent reached, see [See what past sessions did](see-past-sessions.md).
