# Undo what an agent changed

Use this guide if an agent's session left your code worse than it was. `exclosure restore` returns `src/` and `tests/` to how they were before the session started.

## Undo the last session

1. End the session, if it is still running.
2. In the project's folder, run:

   ```bash
   exclosure restore
   ```

3. Read the list of files. It says what will happen to each one:

   | Word | What happens to the file |
   |---|---|
   | `change` | It gets its earlier contents back |
   | `bring back` | It was deleted, and returns |
   | `delete` | It is new, and goes away |

4. Look for `(changed after the session)`. You may have made those changes yourself, and the undo removes them too. To keep one, copy the file to a place outside `src/` and `tests/` first.
5. To go ahead, answer `yes`.

To go back one more session, run the command again. To find the session that changed a file, see [See what past sessions did](see-past-sessions.md).

An undo cannot itself be undone. If you are not sure, commit your work first.

## Undo only part of a session

`exclosure restore` undoes a whole session. To return one file to your last commit instead, use Git:

```bash
git restore src/FILE
```

## What it does not cover

- **`scratch/`.** Notes, trial output, and proposed settings stay as they are.
- **Your settings, data, and manuscript.** Agents cannot change these.
- **Folders that programs fill,** such as `.venv` and `node_modules`, and Git's own files.
- **Old sessions.** The sandbox program, nono, keeps the files of the last 100 sessions, for all your projects together.
- **Large folders.** If `src/` and `tests/` hold more than 2 GB, the session starts with a warning that it cannot be undone.
- **A session that was cut off,** for example because the computer lost power. Closing the window is fine.
- **A project that you moved or renamed** since the session.

## If the undo stops at a link

An agent may have replaced one of your folders with a link to another place. nono refuses to follow it, so nothing there changes. Delete the link that the message names, then run `exclosure restore` again.
