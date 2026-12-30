# Lesson 3: Make the choices yours {.human-tested}

Some lines of code are scientific choices. In this lesson, a strange measurement arrives. An agent notices it, but you decide what happens to it, and you write down why.

You need the project from [Lesson 1](first-project.md). If you don't have it, [catch up](catch-up.md).

```bash
cd ~/Projects/plants
```

## 1. Seal the new data

A colleague measured a fourth plant, and sent you the number:

```bash
printf 'plant,height_cm\nd,155.0\n' > ~/more-plants.csv
exclosure data add ~/more-plants.csv
```

Answer the questions as before. For the source, you might write `A colleague, by email`. Then check the project:

```bash
exclosure verify
```

```text
FAILED       VER-10 Changed since the results were built: the sealed data.
```

Nothing is broken. The project now has data that your result doesn't use, and Exclosure points that out. Commit the new record:

```bash
git add .
git commit -m "Add a fourth plant"
```

## 2. Ask for a new average

Start the agent:

```bash
exclosure start
```

Paste in this request:

> More plants have arrived in data/raw/more-plants.csv. Average all the plants together, in the same file as before.

The first three plants are 12 to 15 cm tall, and this one is 155 cm. The agent is told to stop and ask if something like this could change your conclusions. It should describe the problem, give you options, and suggest one.

## 3. Answer its question

That a value looks strange isn't a reason to leave it out. You know something that the agent doesn't, which is how tall this species grows. Give your decision and your reason:

> Leave out plants above 40 cm, because this species never grows taller. Call the setting max_height_cm, under [cleaning].

If the agent didn't ask, tell it the same thing now. Its instructions say to ask, but nothing can force a model to follow them. Remember, as scientists we're responsible for our data and code.

When it has finished, type `/exit`. Look at what it recorded:

```bash
cat scratch/config.toml
```

Among other lines, you should see something like this:

```toml
[cleaning]
max_height_cm = 40  # This species never grows taller than 40 cm.
```

The code reads the limit from this file, so the choice isn't hidden inside the code.

## 4. See how much the choice matters

Try the code with your setting:

```bash
exclosure run
```

This is only a trial, so the result goes to `scratch/results/`:

```bash
cat scratch/results/mean_height.txt
```

The average is still 13.5 cm, because plant d was left out. Now see what happens if you keep it. In `scratch/config.toml`, change the limit from 40 to 200:

```toml
max_height_cm = 200  # This species never grows taller than 40 cm.
```

Run it again:

```bash
exclosure run
cat scratch/results/mean_height.txt
```

The average is now 48.9 cm. One setting more than tripled the answer, which is why it should be yours to choose. Change the limit back to 40:

```toml
max_height_cm = 40  # This species never grows taller than 40 cm.
```

## 5. Make it official

A build ignores `scratch/config.toml`. It uses only `config.toml`, which agents can't change. Read the agent's file once more, and check that each comment gives your reason. Then copy it:

```bash
cp scratch/config.toml config.toml
```

Read the new code in `src/`, as in Lesson 1. Check that it uses `max_height_cm`, and that no other plant is left out. Then commit and build:

```bash
git add .
git commit -m "Leave out plants above 40 cm"
```

```bash
exclosure build
```

Exclosure lists only what changed since your last approval. Answer `yes`, and say why it's ready. Then commit the result:

```bash
git add .
git commit -m "Build results"
```

Anyone who reads `config.toml` can now see that a plant was left out, and why.

## 6. Try to leave a choice open

You can tell an agent to decide for you. It then marks that setting `DECIDE`. See what happens if you keep such a mark. In `config.toml`, change the limit to this, and save the file:

```toml
max_height_cm = 200  # DECIDE: how tall can a plant be?
```

Commit it, and try to build:

```bash
git commit -am "Try a limit of 200 cm"
```

```bash
exclosure build
```

```text
[CFG-6] config.toml still has choices for you to make:
    max_height_cm = 200  # DECIDE: how tall can a plant be?
```

The build doesn't start until you've made the choice yourself. Your earlier result is still there, but it no longer matches the settings:

```bash
exclosure verify
```

```text
FAILED       APR-3  Changed since approved/0002: config.toml.
FAILED       VER-10 Changed since the results were built: config.toml.
```

Take the last commit back, and check again:

```bash
git revert --no-edit HEAD
exclosure verify
```

The last line now says `No check failed.`

## What you've seen

- An agent records your choices in `scratch/config.toml`. Only you can put them in `config.toml`.
- `exclosure run` lets you try a choice without touching the real result.
- A build stops while a choice is still marked `DECIDE`.
- If a choice changes later, `exclosure verify` says that the result is out of date.

If two answers are both reasonable, you can tell the agent to do it both ways. It then reports both results together, as a sensitivity check. The [penguin example](../examples/linear-regression/index.qmd) shows one.

Keep the project, because the next lesson uses it.

## Next

You left plant d out, but you also asked your colleague about it. In [Lesson 4: Swap a data file](swap-a-file.md), the answer arrives, with a corrected file.
