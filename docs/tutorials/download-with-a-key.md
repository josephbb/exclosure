# Download data without sharing your key {.human-tested}

Many data sources want an API key. If an agent writes the download script, the key could end up in the script, in Git, or on somebody else's server. In this tutorial, you download real data from NASA with a script that never sees the key. You don't need an account or a model, because NASA has a public key for practice.

Before you start, finish the [lessons](index.md), or at least [set up your computer](set-up-your-computer.md). Have your passphrase ready, because Exclosure asks for it when you seal data or approve code.

## 1. Make a project for downloaded data

```bash
exclosure new ~/Projects/earth --template api-data --defaults
cd ~/Projects/earth
```

NASA's EPIC camera takes pictures of the whole Earth from a satellite. You download the list of the pictures from one day. Which day is your choice, so it goes in the settings:

```bash
cat > config.toml <<'END'
[download]
source = "NASA EPIC"   # It photographs the whole sunlit side of the Earth.
day = "2019-05-30"     # Any day works for this tutorial.
END
```

## 2. Add the agent's script

Suppose that an agent wrote this script. Paste it in:

```bash
cat > src/download/download.py <<'END'
"""Download the list of pictures that EPIC took on the day in config.toml."""

import argparse
import tomllib
import urllib.request
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, required=True)
output = parser.parse_args().output / "epic"

day = tomllib.loads(Path("config.toml").read_text())["download"]["day"]
address = f"https://api.nasa.gov/EPIC/api/natural/date/{day}"
with urllib.request.urlopen(address, timeout=60) as answer:
    pictures = answer.read()

output.mkdir(parents=True)
(output / "pictures.json").write_bytes(pictures)
print(f"Saved {len(pictures)} bytes.")
END
```

Read it as you would read an agent's code. It contacts one site, saves the answer unchanged, and doesn't mention a key.

## 3. Try it without the key

```bash
exclosure run src/download/download.py --output scratch/try
```

The last line of the error says why it failed:

```text
urllib.error.HTTPError: HTTP Error 403: Forbidden
```

NASA refuses requests that have no key. An agent gets the same answer, because it has no key either.

## 4. Tell Exclosure about the key

Keep the key in a file outside the project. NASA's practice key is the word `DEMO_KEY`:

```bash
echo DEMO_KEY > ~/practice-key.txt
```

Tell Exclosure which site may receive it, and how to get it:

```bash
exclosure key add nasa api.nasa.gov --parameter api_key --command 'cat ~/practice-key.txt'
```

```text
The command works. The key goes only to api.nasa.gov.
```

`--parameter api_key` is there because NASA wants the key in the address, as in `?api_key=KEY`. Exclosure keeps the command, but not the key. Look at what it keeps:

```bash
exclosure key list
```

```text
nasa             api.nasa.gov                 cat ~/practice-key.txt
```

You do this once for each key, not for each project.

## 5. Use the key in this project

Open `exclosure.toml` in your editor, and write the key's name under `[download]`:

```toml
[download]
key = "nasa"
```

Only the name goes in the project, so you can share this file. Commit your work:

```bash
git add .
git commit -m "Add the download"
```

## 6. Download and seal

```bash
exclosure data download src/download/download.py --source https://api.nasa.gov --license "Public domain"
```

Exclosure asks whether you approve the script, and why it's ready. Answer `yes`, and then give your reason. Then it runs the approved script in a clean copy, with the key this time:

```text
Saved 18417 bytes.
```

The sandbox program, nono, added the key to the request after it left the script. The script worked without ever having it. Exclosure then sealed the file:

```bash
exclosure data list
```

## 7. Look for the key

Try to read the key file with an agent's permissions:

```bash
exclosure sandbox -- cat ~/practice-key.txt
```

It's refused. Now search the whole project for the key, as yourself:

```bash
grep -r DEMO_KEY . || echo "The key is not here."
```

```text
The key is not here.
```

Do this search with your own keys too, before you share data. Some sources repeat your key in their answers, so it lands in the data that you seal. NASA's asteroid API is one of them.

Commit the record of the download:

```bash
git add .
git commit -m "Seal the list of pictures"
```

Git leaves out the data themselves, so keep a copy of `data/raw/` somewhere safe.

## What you've seen

- A download script doesn't need to hold a key, or even mention one.
- nono sends the key only to the site that you named, and only for a script that you approved.
- The project holds the key's name. Someone else who runs it sets up their own key with that name.

For keys in a keychain or a password manager, for headers, and for updating a download, see [Download data with a script](../how-to/download-data.md).

When you're done, run `exclosure key remove nasa`. Then you can delete `~/Projects/earth` and `~/practice-key.txt`.
