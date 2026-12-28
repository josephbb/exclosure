# Limit network access

By default, agents can reach any site. You can limit them to certain sites, or to your own computer. Limits work only on macOS.

## Choose a limit for this computer

It applies to every project, from the next session on.

To use only models that run on your computer:

```bash
exclosure network local
```

To allow only certain sites, name them all in one command. Include the site of your model's provider:

```bash
exclosure network listed api.openai.com
```

If you sign in to OpenAI with a ChatGPT account, use `chatgpt.com` and `auth.openai.com` instead. To allow every name that ends in `.example.org`, use `'*.example.org'`, with the quotation marks.

To remove the limit:

```bash
exclosure network open
```

To see the current limit, run `exclosure network`.

## Choose a limit for one project

Edit `[network]` in the project's `exclosure.toml`:

```toml
[network]
access = "listed"
sites = ["api.openai.com"]
```

A project can only tighten the computer's limit. If both list sites, agents can reach only those that both allow. A template can contain the same lines.

## Know what changes

- Exclosure tests the limit before each session, and stops if it does not work.
- Exclosure installs the project's packages before a limited session starts, because the agent may be unable to. To add one, see [Add a package](../tutorials/first-project.md#add-a-package), then start a new session.
- `exclosure run` has the same limit, because an agent may have written the code. `exclosure build` never has network access.

Data can still leave in [a few ways](../threat-model.md#limits-on-network-access), such as through a hosted model.
