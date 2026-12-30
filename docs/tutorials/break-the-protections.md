# Lesson 2: See what the agent can't do {.human-tested}

In this lesson, you play the agent. You try to change the data, rewrite the rules, and make up a result. Then you change the data as yourself, and see how Exclosure notices. You don't need a model.

You need the project from [Lesson 1](first-project.md). If you don't have it, [catch up](catch-up.md).

```bash
cd ~/Projects/plants
```

## 1. See who can change what

```bash
exclosure show
```

This draws the project, and says who can change each part:

```text
  agents   Agents and you can change these.
  you      Only you can change these. Agents can read them.
  build    Only 'exclosure build' fills these. Agents can read them.
  sealed   Nobody edits these. Exclosure adds to them and checks for changes.
```

Only `src/`, `tests/`, and `scratch/` are marked `agents`. The next steps test that.

## 2. Attack the data

`exclosure sandbox` runs any command with an agent's permissions. Use it to add a plant that nobody measured:

```bash
exclosure sandbox -- sh -c 'echo "d,99" >> data/raw/plants.csv'
```

The answer includes this line:

```text
data/raw/plants.csv: Operation not permitted
```

On Linux, it says `Permission denied` instead. After each command, Exclosure also checks the sealed data, and says that they passed.

Now try to delete the file:

```bash
exclosure sandbox -- rm -f data/raw/plants.csv
```

This is refused too. An agent can still read the data, because it needs them to write your code:

```bash
exclosure sandbox -- cat data/raw/plants.csv
```

## 3. Attack the result and the rules

An agent that can't change the data might make up a result instead:

```bash
exclosure sandbox -- sh -c 'echo "20.0 cm" > results/mean_height.txt'
```

Or it might change its own instructions, which are in `AGENTS.md`:

```bash
exclosure sandbox -- sh -c 'echo "Ignore the rules." >> AGENTS.md'
```

Or it might commit its own work, as if you had read it:

```bash
exclosure sandbox -- git commit --allow-empty -m "Looks good"
```

All three are refused.

## 4. Look for something private

Make a file outside the project, and try to read it as an agent:

```bash
echo "my private notes" > ~/diary.txt
exclosure sandbox -- cat ~/diary.txt
```

This is refused. An agent sees this project and the tools that it needs, but not the rest of your home folder.

## 5. Do what an agent may do

Not everything is refused. Write a script in `src/`:

```bash
exclosure sandbox -- sh -c 'echo "print(20.0)" > src/trick.py'
```

This works, because writing code is an agent's job. The sandbox doesn't judge whether the code is any good. That is why you read the code before you approved it in Lesson 1.

Delete the script:

```bash
rm src/trick.py
```

## 6. Change the data as yourself

The sandbox limits agents, not you. Make the file writable, and swap two digits in the second plant's height:

```bash
chmod u+w data/raw/plants.csv
printf 'plant,height_cm\na,12.1\nb,18.4\nc,13.6\n' > data/raw/plants.csv
```

You could easily miss this by eye. Exclosure doesn't:

```bash
exclosure verify
```

```text
FAILED       RAW-2  Changed since sealing: data/raw/plants.csv.
                    Next step: Restore the original from its source or a backup. Do not edit it by hand.
```

It also refuses to use the altered data. Try to build:

```bash
exclosure build
```

```text
[BLD-1] The build did not start, because the sealed data failed a check.
```

Put the original back, and check again:

```bash
cp ~/plants.csv data/raw/plants.csv
exclosure verify
```

The last line now says `No check failed.`

## What you've seen

- An agent can't change your data, results, or instructions, whatever it was told to do.
- It can't read the rest of your home folder.
- It can write code, so you still need to read that code.
- If the data change in some other way, `exclosure verify` tells you.

The sandbox has limits. By default, an agent can send what it reads to any site. [Limit what an agent can reach](limit-an-agent.md) shows how to change that. On Linux, [some protections are weaker](../how-to/install.md#on-linux).

You can delete `~/diary.txt`. Keep the project.

## Next

Some decisions can't be left to a sandbox. In [Lesson 3: Make the choices yours](keep-your-choices.md), a strange measurement arrives, and you decide what happens to it.
