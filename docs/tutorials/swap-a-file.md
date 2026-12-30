# Lesson 4: Swap a data file {.human-tested}

You can't edit sealed data, but sometimes they should change. In this lesson, a colleague sends you a corrected file. You swap it for the old one, and the project keeps a record of both. You don't need a model.

You need the project from [Lesson 3](keep-your-choices.md). If you don't have it, [catch up](catch-up.md).

```bash
cd ~/Projects/plants
```

## 1. Get the corrected file

You asked your colleague about the tall plant, and they answer: "Sorry, I left out the decimal point. Plant d is 15.5 cm." They send a new file with the same name.

Keep the old file under another name, then save the new one:

```bash
mv ~/more-plants.csv ~/more-plants-old.csv
printf 'plant,height_cm\nd,15.5\n' > ~/more-plants.csv
```

## 2. Try to add it

```bash
exclosure data add ~/more-plants.csv
```

```text
data/raw/more-plants.csv is already sealed.
  Next step: Rename the new file, or remove the old one first.
```

Exclosure never overwrites a sealed file, so you can't swap one by accident.

## 3. Swap the files

Take the old file out:

```bash
exclosure data remove more-plants.csv
```

```text
Moved 1 file(s) to scratch/removed-data/more-plants.csv.
Signed records/manifests/0003.json without them.
```

Then add the new one:

```bash
exclosure data add ~/more-plants.csv
```

Exclosure doesn't ask why you swapped the file, so say it when you give the source:

| Question | Your answer |
|---|---|
| Source | `A colleague, by email. Corrected: the decimal point was missing.` |
| Date received | Press Enter for today |
| License or terms | `CC0` |

## 4. See what the record keeps

Look for the file in the project's signed records:

```bash
grep -A 1 'more-plants.csv' records/manifests/*.json
```

It's there twice. The long codes are shortened here:

```text
records/manifests/0002.json:      "path": "data/raw/more-plants.csv",
records/manifests/0002.json-      "sha256": "8691ea5d64e7b622…",
--
records/manifests/0004.json:      "path": "data/raw/more-plants.csv",
records/manifests/0004.json-      "sha256": "9cb271f433de5bf2…",
```

Each code is a file's fingerprint, and the two files have different ones. The old record is still there, with its source and date. Each record also holds the fingerprint of the one before it, so `exclosure verify` notices if an earlier one is changed or missing.

The records don't hold the old file itself. Exclosure moved that to `scratch/removed-data/`, where agents can change it and Git doesn't save it. That is why you kept your own copy.

## 5. Build again

```bash
exclosure verify
```

```text
FAILED       VER-10 Changed since the results were built: the sealed data.
```

Your result still comes from the old file. Commit the swap, then build:

```bash
git add .
git commit -m "Swap in the corrected height of plant d"
```

```bash
exclosure build
```

This time, Exclosure doesn't ask you to approve anything. The code and settings are the ones that you approved in Lesson 3, and only the data are new. See what changed in the result:

```bash
git diff results/mean_height.txt
```

```text
-13.5 cm, from 3 of 4 plants
+14.0 cm, from 4 of 4 plants
```

Your agent may have worded this differently, but the average should go from 13.5 to 14.0 cm. Your limit of 40 cm still holds, and plant d is now below it. Commit the new result:

```bash
git add .
git commit -m "Build results"
```

## 6. Know when not to swap

Swapping data has its place, but often there are better alternatives. Below are some suggestions for when you might prefer other functionality to replacing a file.

| What happened | What to do |
|---|---|
| The source sends you a corrected file | Swap it, as you did here |
| Your own notes show that you typed a value wrong | Correct a copy, swap it, and say in the source what your notes show |
| A value looks wrong, but you don't know why | Leave the file alone, and decide in `config.toml`, as in Lesson 3 |
| Values need cleaning, such as different units or spellings | Have the code do it, so that a reader can see each step |

## What you've seen

- Exclosure never overwrites a sealed file. You take the old one out, then add the new one.
- Both steps need your passphrase, so an agent can't do them for you.
- The records keep the old file's fingerprint, source, and date, but not the file.
- After a swap, the result is out of date until you build again.

For folders and zips, see [Add and remove data](../how-to/add-and-remove-data.md).

Keep the project, because the next lesson uses it.

## Next

An agent won't always make your code better. In [Lesson 5: Undo a bad session](undo-an-agents-work.md), one makes it worse, and you take that back.
