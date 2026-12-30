# Add and remove data

Use this guide to seal more than one file, to take a file out, or to replace one with a newer version. To practice a replacement first, see [Lesson 4](../tutorials/swap-a-file.md). If only a script can get your data, see [Download data with a script](download-data.md).

## Add several files

Name each one, or give a folder:

```bash
exclosure data add ~/field/plants.csv ~/field/sites.csv
```

```bash
exclosure data add ~/field
```

You can also give a zip. Exclosure unzips it, and keeps its subfolders. Your originals stay where they were.

However many files there are, you answer the questions and sign once. If some files come from another source, add them with a separate command, so that each source has its own description.

To give the answers in the command, add `--source`, `--received`, and `--license`:

```bash
exclosure data add ~/field --source "Field survey, plot 4" --received 2026-06-30 --license CC0
```

If you seal more than 1,000 files, Exclosure warns you that [nono can't check them](sign-on-this-computer.md#if-nono-cannot-check-the-data) as well. You can continue.

## See what is sealed

```bash
exclosure data list
```

To see each file inside a folder, add `--all`.

## Take data out

Use a name from the list. This works for a file or a whole folder:

```bash
exclosure data remove NAME
```

Exclosure moves it to `scratch/removed-data/`, and signs a new record without it. Agents can read and change files there, and Git ignores that folder. If you might need the old file, keep your own copy.

## Replace a file

Exclosure doesn't overwrite a sealed file. Take the old version out first, then add the new one:

```bash
exclosure data remove plants.csv
```

```bash
exclosure data add ~/field/plants.csv
```

Exclosure doesn't ask why you replaced it, so say it when you give the source.

## Afterwards

1. Commit the new record in `records/`.
2. Build the results again. Until then, `exclosure verify` says that the sealed data have changed since the build. If the code is the same, you don't need to approve it again.
