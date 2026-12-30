# Limit what an agent can reach {.human-tested}

The sandbox keeps an agent away from your files, but by default it can still visit any site and use all of your computer's memory. In this tutorial, you tighten both, one step at a time, and test each limit yourself. You don't need a model, because short commands stand in for the agent.

- **Steps 1 to 6** tighten the network. They work on macOS and Linux. The output is the same on both, except for step 6, which notes its Linux message.
- **Step 7** limits memory, which works only on Linux.

::: {.osnote .linux}
[Linux]{.osflag .linux} A network limit needs a one-time setup first. See [Limitations](../explanation/limitations.md#advanced).
:::

Before you start, finish the [lessons](index.md), or at least [set up your computer](set-up-your-computer.md).

## 1. Make a project

```bash
exclosure new ~/Projects/reach --template analysis --defaults
cd ~/Projects/reach
git add .
git commit -m "Start project"
```

## 2. See what is open now

```bash
exclosure network
```

```text
In every project, agents can reach any site.
```

If it says something else, you already have a limit. Write it down, so that you can set it again at the end.

Visit a site with an agent's permissions:

```bash
exclosure sandbox -- curl -sS -o /dev/null -w 'answer: %{http_code}\n' https://example.com
```

```text
answer: 200
```

The number 200 means that the site answered. An agent that can do this can also send what it reads to a site.

## 3. Have it ask you first

Let agents reach `example.org` freely, and have them ask about any other site:

```bash
exclosure network ask example.org
```

With a real agent, you name the site of your model's provider here. Otherwise, you get a question for the agent's own model.

Now visit the other site again:

```bash
exclosure sandbox -- curl -sS -o /dev/null -w 'answer: %{http_code}\n' https://example.com
```

This time, the sandbox program, nono, stops and asks:

```text
[nono] A connection through the nono proxy needs approval:
[nono]   Host:     example.com
[nono]   Port:     443
[nono]   Protocol: tcp
[nono]
[nono]   1) Allow once
[nono]   2) Always allow (this session)
[nono]   3) Deny once
[nono]   4) Always deny (this session)
```

Wait a second, because nono ignores keys that come too early. Then type `3` and press Enter:

```text
[nono] Access denied.
curl: (7) CONNECT tunnel failed, response 403
```

Run the same command once more, and answer `1`. The site answers with 200 again.

## 4. Allow only a list

Questions are useful while you watch. If you leave an agent alone, allow only the sites that it needs:

```bash
exclosure network listed example.org
```

Try the site on the list, and then the other one:

```bash
exclosure sandbox -- curl -sS -o /dev/null -w 'answer: %{http_code}\n' https://example.org
```

```bash
exclosure sandbox -- curl -sS -o /dev/null -w 'answer: %{http_code}\n' https://example.com
```

The first one answers. The second is refused without a question.

## 5. See where a session went

nono records each site. Look at the newest session:

```bash
exclosure history 1
```

```text
Sites:
  refused  example.com (1)
```

On macOS, this also works without a limit. On Linux, a session with open access can connect directly unless nono holds a model key. The history leaves out direct connections. It never shows what the agent sent.

## 6. Close the network, then open it again

Block outside sites. If you use a model on this computer, check the [Linux settings for local models](../explanation/limitations.md#advanced) first.

```bash
exclosure network local
```

```bash
exclosure sandbox -- curl -sS -o /dev/null -w 'answer: %{http_code}\n' https://example.org
```

```text
curl: (7) Failed to connect to example.org:443 after 2 ms: Could not connect to server
```

On Linux, the message is `curl: (6) Could not resolve host: example.org` instead, because an isolated session cannot look up outside names.

These commands set the limit for all of your projects. Remove it, or set the one that you wrote down in step 2:

```bash
exclosure network open
```

To limit only one project, change `[network]` in its `exclosure.toml` instead. A project can only tighten the computer's limit, not loosen it.

## 7. Limit memory on Linux

A mistake in an agent's code can fill the memory, which on a shared server stops everyone's work. First, use about 1 GB without a limit:

```bash
exclosure sandbox -- python3 -c 'print(len(b"x" * 1_000_000_000), "bytes")'
```

```text
1000000000 bytes
```

Open `exclosure.toml` in your editor, and change the two lines under `[limits]`:

```toml
[limits]
memory = "200M"
processes = 50
```

Run the same command again. This time, nothing is printed, because Linux stopped it. Look at its exit code right afterward:

```bash
exclosure sandbox -- python3 -c 'print(len(b"x" * 1_000_000_000), "bytes")'
echo $?
```

```text
137
```

The number 137 means that the program was stopped from outside. If you see it in your own projects, the code probably used too much memory. Something small still works:

```bash
exclosure sandbox -- python3 -c 'print("still fine")'
```

An agent can't raise its own limit, because it can't change `exclosure.toml`. For real work, choose larger numbers, such as `"16G"` and `500`.

## What you've seen

- `exclosure network` has four choices, from loose to tight: `open`, `ask`, `listed`, and `local`.
- `exclosure history` shows which sites an agent reached or was refused.
- `[limits]` in `exclosure.toml` stops code that uses too much memory, on Linux.

A limit makes a leak less likely, but doesn't rule one out. For example, a model that runs elsewhere receives everything that its agent reads. For more, see [Limit network access](../how-to/limit-network-access.md) and [Limit memory and processes](../how-to/limit-memory-and-processes.md).

When you're done, you can delete `~/Projects/reach`.
