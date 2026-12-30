# Sign a project on this computer

Before an agent starts, nono checks two signatures: one on `AGENTS.md`, and one on your sealed data. It uses a key that Exclosure keeps on your computer. Use this guide if a session does not start because one of them is missing or does not match.

This is normal in the following cases:

- You cloned the project, or you use a new computer.
- Someone else changed `AGENTS.md`, or sealed new data.
- You changed `AGENTS.md` yourself.
- The project is from an earlier version of Exclosure.

In any other case, find out what changed the file before you sign.

## Sign

1. Check the data:

   ```bash
   exclosure verify
   ```

2. Sign:

   ```bash
   exclosure sign
   ```

3. Read what changed in `AGENTS.md` since your last commit. To have agents follow it, answer `yes`.

Exclosure signs the data without a question, but only if they match the manifest that was signed when they were sealed.

## Update an earlier project

An earlier project also needs two lines in `.gitignore`:

```text
AGENTS.md.bundle
data/.nono-trust.bundle
```

These files are your signatures, and other people cannot use them.

## If nono cannot check the data

nono can check at most 1,000 files. If you seal more, Exclosure prints a warning:

```text
Warning: nono cannot check this project's sealed data: it can sign at most 1,000 files, and there are 2,412.
Only Exclosure's own check protects them. Agents still cannot change them.
```

You can continue. Exclosure still checks every file against the signed manifest before and after each session, and the sandbox still stops agents from changing them. What you lose is the second check, which would catch a mistake in the first. Do not combine raw files to get below the limit, because the raw data should stay as you received them.
