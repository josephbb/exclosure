# Lesson 5: Undo a bad session {.human-tested}

Agents sometimes make code worse. In this lesson, one session adds something useful, and the next one spoils it. You find out what each session did, and take back only the bad one. You don't need a model, because short commands stand in for the agent.

You need the project from [Lesson 4](swap-a-file.md). If you don't have it, [catch up](catch-up.md).

```bash
cd ~/Projects/plants
```

## 1. Let two sessions change the code

As in Lesson 2, `exclosure sandbox` runs a command as an agent. The first session adds a function to a new file:

```bash
exclosure sandbox -- sh -c 'echo "def tallest(heights): return max(heights)" > src/tallest.py'
```

The second one breaks that file, deletes your main script, and leaves a cheerful note:

```bash
exclosure sandbox -- sh -c 'echo "broken(" > src/tallest.py; rm src/main.py; echo "All done!" > scratch/notes.txt'
```

Try the code:

```bash
exclosure run
```

It stops with an error, because `src/main.py` is gone.

## 2. Find out what happened

List the sessions:

```bash
exclosure history
```

The newest comes first. Below these two, you also see the sessions from the earlier lessons:

```text
  1  29 Dec 2026 08:09  0 s, bash, 2 files changed
  2  29 Dec 2026 08:09  0 s, bash, 1 file changed
```

The word after the time is the program that ran. For a real agent, it is `opencode`. Look at the newest session:

```bash
exclosure history 1
```

```text
Changes in src/ and tests/:
  deleted   src/main.py
  changed   src/tallest.py
```

This doesn't mention the note in `scratch/`, because Exclosure doesn't track that folder. Now look at the session before it:

```bash
exclosure history 2
```

```text
Changes in src/ and tests/:
  added     src/tallest.py
```

So the first session was useful, and the second did the damage.

## 3. Undo the bad session

```bash
exclosure restore
```

This undoes the newest session, but first it lists what it will do:

```text
  bring back  src/main.py
  change      src/tallest.py

Undo it? (yes/no) [no]:
```

Answer `yes`. Then try the code again:

```bash
exclosure run
```

It works. The file from the first session is whole again too:

```bash
cat src/tallest.py
```

```text
def tallest(heights): return max(heights)
```

## 4. Go back one more session

Suppose that you don't want the first session's work either. Run the same command again, and answer `yes`:

```bash
exclosure restore
```

```text
  delete      src/tallest.py
```

Each time, `exclosure restore` goes back one more session.

## 5. Look out for your own changes

You might edit a file after a session ends. Let a session add a file, then add a line to it yourself:

```bash
exclosure sandbox -- sh -c 'echo "def shortest(heights): return min(heights)" > src/shortest.py'
echo "# I checked this one." >> src/shortest.py
```

Start an undo, but answer `no` this time:

```bash
exclosure restore
```

Exclosure marks the file, because an undo would also remove your line:

```text
  delete      src/shortest.py  (changed after the session)
```

An undo can't itself be undone. If you aren't sure, commit your work first.

You don't need this file or the agent's note, so delete them. Then check that the project is as you left it in Lesson 4:

```bash
rm src/shortest.py scratch/notes.txt
exclosure verify
```

The last line says `No check failed.`

## What you've seen

- `exclosure history` shows which session changed each file.
- `exclosure restore` takes back one session at a time, and asks first.
- It covers `src/` and `tests/`. Agents can't change your data, settings, or results, so there is nothing to undo there.

To keep part of a session, see [Undo what an agent changed](../how-to/undo-a-session.md).

Keep the project, because the next lesson uses it.

## Next

Your result is ready to leave your computer. In [Lesson 6: Share it](share-a-project.md), someone else checks it.
