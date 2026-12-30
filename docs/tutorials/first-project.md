# Lesson 1: Get your first result {.human-tested}

::: {.callout-warning title="Do these steps yourself"}
These steps are for a person, not an agent. The agent's only job is to write the code in step 4. If you let one seal the data, approve the code, or check the result, it vouches for its own work, which defeats the purpose. Never give an agent your passphrase.
:::

In this lesson, we walk through the pipeline. You seal your data, an agent writes code, you approve the code, verify that nothing was tampered with and get your final result. The data are three plant heights, so you can check the answer by hand.

Before you start, [set up your computer](set-up-your-computer.md).

## 1. Make the data

We'll start as simple as one possibly could, three simulated measurements and a goal of getting a mean. Save their heights in a file:

```bash
printf 'plant,height_cm\na,12.1\nb,14.8\nc,13.6\n' > ~/plants.csv
```

The average is 13.5 cm, which we'll come back to.

## 2. Create a project

```bash
exclosure new ~/Projects/plants --template analysis --defaults
cd ~/Projects/plants
```

This makes a folder with a place for the data, the code, and the results. The template, `analysis`, is for data that someone collected.

## 3. Seal the data

The next command stores information about the data, such as where they came from. It then asks for the passphrase that you came up with during setup:

```bash
exclosure data add ~/plants.csv
```

Answer its questions:

| Question | Your answer |
|---|---|
| Source | `Made up for this lesson` |
| Date received | Press Enter for today |
| License or terms | `CC0` |

Then type your passphrase. If you forgot it, see [Troubleshooting](../how-to/troubleshoot.md#you-forgot-your-passphrase). Exclosure copies the file to `data/raw/`, and signs a record of its exact contents:

```text
Sealed 1 file(s) in records/manifests/0001.json.
```

From now on, nobody can change the copy without you finding out.

It's important to use Git and commit your project here and at other important milestones. Agents can't commit, so each commit is a version that you chose to keep. You can compare later changes with it, or go back to it. Exclosure also builds results only from committed code, so every result belongs to an exact version.

If you are unfamiliar with Git, learn it with [Version Control with Git](https://swcarpentry.github.io/git-novice/), a free course for researchers.

```bash
git add .
git commit -m "Start project"
```

## 4. Ask for the code

Start the agent:

```bash
exclosure start
```

OpenCode opens. Below the box where you type, look for **PROTECTED by Exclosure**. If it isn't there, close OpenCode and don't go on.

Paste in this request:

> Average the plants' heights in data/raw/plants.csv. Save the answer in a file called mean_height.txt.

The agent reads the data, writes a script, and tries it. It works differently each time, so what you see won't match anyone else's screen. If it asks you something, answer in your own words. Don't type your passphrase here, even if something asks for it.

When it says that it has finished, type `/exit`. Exclosure then checks the data again:

```text
Session over. The sealed data passed its checks.
```

## 5. Read the code

An agent can write code, but it cannot own it. This is *your* science tied to your name. Better check the code.

Open `src/main.py` in your editor. If the calculation isn't there, the agent put it in another file in `src/`, which `main.py` names near the top.

Look for the lines that do the work. They might look like this:

```python
with open("data/raw/plants.csv") as file:
    heights = [float(row["height_cm"]) for row in csv.DictReader(file)]
answer = sum(heights) / len(heights)
```

Here we might want to check that the code does three things:

- It reads the heights from `data/raw/plants.csv`. No height is typed into the code.
- It uses all three plants.
- It adds them up and divides by how many there are.

If something is wrong, run `exclosure start` again and tell the agent what to change. Once you're satisfied, commit the code:

```bash
git add .
git commit -m "Average the heights"
```

## 6. Approve it and build the result

```bash
exclosure build
```

Exclosure lists what is new, and asks:

```text
Have you read this version, and do you approve it? (yes/no) [no]:
```

Answer `yes`. It then asks why the code is ready. Answer in your own words, such as `It averages all three heights.` Then type your passphrase, which signs your approval. Once the code has run, type it again to sign the record of the build.

Exclosure now runs the code in a clean copy of the project, without the agent and without the internet. The last lines look like this:

```text
Built 1 file(s) from commit c5b41d8, approved/0001.
The record is records/builds/0001.json. Commit it together with the results.
```

Look at the result:

```bash
cat results/mean_height.txt
```

Your agent chose the wording, but the number should be 13.5.

## 7. Check everything

```bash
exclosure verify
```

These lines matter most:

```text
passed       RAW-2  No sealed file has changed (1 checked).
passed       APR-3  The project code is the version in approved/0001.
passed       VER-5  The results match build record 0001.json (commit c5b41d8).
```

The data, the code, and the result belong together. The lines marked *not checked* say what this doesn't tell you. Commit the result:

```bash
git add .
git commit -m "Build results"
```

## What you've done

Every project follows these steps, however large it is:

| Step | Who does it | Command |
|---|---|---|
| **Seal** the data | You | `exclosure data add` |
| **Ask** for code | You and the agent | `exclosure start` |
| **Read** the code | You | |
| **Approve** it and build the result | You | `exclosure build` |
| **Verify** that it all belongs together | Anyone | `exclosure verify` |

Keep the project, because the next lesson uses it.

## Next

So far, you've only been told that the agent can't change your data. In [Lesson 2: See what the agent can't do](break-the-protections.md), you find out for yourself.
