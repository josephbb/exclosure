# Use more than one model {.human-tested}

You might want a small model on your own computer for simple changes, and a larger one for careful work. In this tutorial, you give two models short names, have one check the other's work, and find out what an agent can see of your API keys.

Before you start:

- Finish the [lessons](index.md), or at least [set up your computer](set-up-your-computer.md).
- Connect OpenCode to at least two models. They can come from the same provider.

::: {.osnote .linux}
[Linux]{.osflag .linux} A model that needs a key also needs a one-time setup first. See [Limitations](../explanation/limitations.md#advanced).
:::

## 1. See your models

```bash
exclosure agent list
```

The list shows the models that OpenCode can use. Yours has other names:

```text
You have not named any agents.

Available models:
  lab/large
  studio/small
```

The first part of each name is the provider, and the second is the model.

## 2. Give two of them names

Pick a name that says what you use the model for. Replace the last part of each command with a model from your own list:

```bash
exclosure agent add quick studio/small
```

```bash
exclosure agent add careful lab/large
```

If you mistype a model, Exclosure says so and lists the ones that you can choose. The names work in all of your projects.

## 3. Start with the quick one

```bash
exclosure new ~/Projects/models --template analysis --defaults
cd ~/Projects/models
git add .
git commit -m "Start project"
```

```bash
exclosure start quick
```

Look for **PROTECTED by Exclosure** below the box where you type. The name of the model is there too. Then paste this request:

> Write a function in src/convert.py that converts a height from inches to centimeters. Add a test for it in tests/.

When it's done, end the session.

## 4. Have the other one check it

```bash
exclosure start careful
```

A new session doesn't know what the last one said, so this model judges only the code:

> Another model wrote src/convert.py and its test. Look for mistakes, and tell me what you find. Don't change anything.

A second model can catch what the first one missed. Both can also miss the same mistake, so you still read the code yourself.

The sandbox is the same for every model. A better model isn't allowed to do more.

## 5. Look for your keys, as an agent

On a Mac, Exclosure keeps your models' API keys away from agents. Try to read your own OpenCode settings with an agent's permissions:

```bash
exclosure sandbox -- cat ~/.config/opencode/opencode.json
```

```text
opencode.json: Operation not permitted
```

The agent has its own copy of those settings, so that it can use the same models. Look at that copy:

```bash
exclosure sandbox -- sh -c 'cat $XDG_CONFIG_HOME/opencode/opencode.json'
```

If your settings hold a key, the copy has this in its place:

```text
"apiKey": "kept-by-nono"
```

The sandbox program, nono, adds the real key to a request after it leaves the agent. It adds each key only to requests for that key's own provider.

If your file is named `opencode.jsonc`, change the name in both commands.

This doesn't cover everything:

- **If you sign in instead,** such as with a ChatGPT account, the agent can read that sign-in.
- **If you give the agent a key** with `exclosure start auth login`, the agent can read that key.

In both cases, consider a key with a spending limit.

## 6. Tidy up

Names that you no longer want can go:

```bash
exclosure agent remove quick
```

This removes only the name. The model stays in OpenCode.

## What you've seen

- `exclosure agent add` gives a model a short name, and `exclosure start NAME` uses it.
- Every model works under the same limits.
- On a Mac, an agent can use your API key without being able to read it.

To limit which sites an agent can reach, see [Limit what an agent can reach](limit-an-agent.md).

When you're done, you can delete `~/Projects/models`.
