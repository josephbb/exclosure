# Keep a copy of your records somewhere else {.human-tested}

Each time you seal data, Exclosure adds a signed record to `records/`. Each record names the one before it, so you notice if an earlier one goes missing. But if the *newest* one disappears, the rest still fit together, and nothing in the project shows that it was ever there. Only a copy in another place does.

In this tutorial, you keep that copy on GitHub. You then lose a record on purpose, find out, and get it back. At the end, you choose from other places, such as a thumb drive.

Before you start, finish the [lessons](index.md), or at least [set up your computer](set-up-your-computer.md). You also need a [GitHub](https://github.com) account, and Git must be able to [push to it](https://docs.github.com/en/get-started/git-basics/set-up-git). You don't need a model.

::: {.callout-warning title="Do these steps yourself"}
If you have an agent handle all of this, it has access to your GitHub sign-in as well as your project. It could change your records, and then overwrite the copy that is there to reveal the change. If it can also see you type your passphrase, it can sign as you.
:::

## 1. Make a project with two records

```bash
printf 'plant,height_cm\na,12.1\nb,14.8\n' > ~/first-plants.csv
printf 'plant,height_cm\nc,13.6\n' > ~/later-plants.csv
exclosure new ~/Projects/copies --template analysis --defaults
cd ~/Projects/copies
```

Seal the first file. For the source, answer `Made up for this tutorial`:

```bash
exclosure data add ~/first-plants.csv
```

```bash
git add .
git commit -m "Start project"
```

Then seal the second:

```bash
exclosure data add ~/later-plants.csv
```

```bash
git add .
git commit -m "Add a plant"
```

`records/manifests/` now holds two records, `0001.json` and `0002.json`.

## 2. Put a copy on GitHub

On GitHub, [create a repository](https://github.com/new) named `copies`. Choose **Private**, and don't add a README or any other file.

Then connect your project to it. Put your own user name in place of `YOUR-NAME`:

```bash
git remote add origin https://github.com/YOUR-NAME/copies.git
git push -u origin HEAD --tags
```

`--tags` also sends your approvals, once you have some.

GitHub now has your code, settings, records, and results. The records contain your name, and the name, source, and fingerprint of each data file. They don't contain the data, because Git leaves `data/raw/` out. Keep a separate backup of your data.

## 3. Lose the newest record

Agents that you start with Exclosure can't change your records. But other things can take a whole project back to an earlier state, such as a program that syncs your files, or an agent that you run without Exclosure. Do the same yourself:

```bash
git reset --hard HEAD~1
rm -f data/raw/later-plants.csv
exclosure verify
```

```text
No check failed.
```

The second plant is gone, and every check still passes. The project is whole, but it's an old version of itself. The check can't know that, so it says what it left out:

```text
not checked  RAW-7  Whether a copy of the manifests is kept outside the project.
```

## 4. Compare with the copy

```bash
git fetch
git diff --stat HEAD '@{u}' -- records
```

```text
 records/manifests/0002.json     | 28 ++++++++++++++++++++++++++++
```

`'@{u}'` means the copy on GitHub. It has a record that your project lacks, so something went missing here.

If nothing appears, your records and the copy are the same. Compare them before you publish, and whenever something seems wrong.

## 5. Get the record back

```bash
git merge --ff-only '@{u}'
exclosure verify
```

```text
FAILED       RAW-2  Sealed but missing: data/raw/later-plants.csv.
```

The record is back, and it knows which file belongs with it. Get that file from your backup:

```bash
cp ~/later-plants.csv data/raw/
exclosure verify
```

```text
No check failed.
```

If you had put back a different file, the check would have failed.

## 6. Protect the copy

A copy helps only if whatever changed the project can't change the copy too. Agents that you start with Exclosure don't have your GitHub sign-in. Another program on your computer might, and it could overwrite the copy with `git push --force`.

GitHub can refuse that. In your repository's settings, add a [ruleset](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository) that blocks force pushes to your main branch. This is free for public repositories. For a private one, you need a paid plan.

## Other places for a copy

GitHub is only one choice. For work that matters, use two:

| Place | Good for | Keep in mind |
|---|---|---|
| Another Git server, such as GitLab or your university's | The same steps as above, with another address | Whoever runs it can see the records |
| A thumb drive | Work that must not go online | Unplug it when you're done, because programs can change it while it's plugged in |
| A colleague | Showing later that a record existed on a certain day | Send the fingerprint, not the files |
| Your lab notebook | The same, without anyone else | Write down the fingerprint by hand, or print it |

### On a thumb drive

Copy the records, and unplug the drive. Put the path to your own drive in place of `/Volumes/MY-DRIVE`. On Linux, it's usually in `/media`:

```bash
cp -R records /Volumes/MY-DRIVE/copies-records
```

To compare them later, plug it in again:

```bash
diff -r records /Volumes/MY-DRIVE/copies-records && echo "The same."
```

When you seal more data, `diff` lists the new records. That's expected. Look for a record that is only on the drive, or one that differs.

### With a colleague, or on paper

One short line can stand for all your records, because each record contains the fingerprint of the one before it. Make a fingerprint of the newest:

```bash
shasum -a 256 records/manifests/0002.json
```

Email the line to a colleague, or copy it into your lab notebook with the date. If the same command gives the same line later, neither this record nor any earlier one has changed. A fingerprint can't bring a record back, so keep a full copy as well.

## What you've seen

- `exclosure verify` can't notice that a whole project went back in time. A copy outside the project can.
- The copy holds the records, not the data. Back up the data separately.
- Push, or copy the records again, each time you seal data or approve code.

Never put your passphrase in any of these copies. To keep that safe, see [Save your passphrase](set-up-your-computer.md#save-your-passphrase).

You can delete `~/Projects/copies`, `~/first-plants.csv`, `~/later-plants.csv`, and the repository on GitHub.
