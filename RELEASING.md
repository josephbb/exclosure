# Publish a release

The main copy is [on GitHub](https://github.com/josephbb/exclosure), which also serves the website at [exclosure.dev](https://exclosure.dev). Daily work goes to the `next` branch. The `main` branch holds only released versions, because people install Exclosure from it. [Decision 48](docs/decisions/0048-work-in-public-on-github.md) gives the reasons.

## Set up once

1. Connect this copy to GitHub:

   ```bash
   git remote add github https://github.com/josephbb/exclosure.git
   ```

2. Install [GitHub's command-line tool](https://cli.github.com/), and sign in:

   ```bash
   gh auth login
   ```

3. Choose the email address that your commits and releases show. GitHub lists a private one in **Settings**, under **Emails**.

   ```bash
   git config release.email ADDRESS
   git config user.email ADDRESS
   ```

4. Have Git run `check.sh` before each push. It looks for mistakes, security problems, and private details.

   ```bash
   git config core.hooksPath hooks
   ```

5. If your usual copy of Quarto cannot build the website, name one that can. For example, RStudio has its own:

   ```bash
   git config release.quarto /Applications/RStudio.app/Contents/Resources/app/quarto/bin/quarto
   ```

6. In the repository's **Settings** on GitHub, turn on **Private vulnerability reporting**. The form that [SECURITY.md](SECURITY.md) links to needs it.

7. Make a key that signs releases, and choose a passphrase for it. Don't use the key that signs your projects. If you lose this key or its passphrase, nobody can use `exclosure update` anymore, so back up both.

   ```bash
   ssh-keygen -t ed25519 -C "Exclosure releases" -f ~/.ssh/exclosure_release
   ```

   ```bash
   git config release.key ~/.ssh/exclosure_release
   ```

   Then add its public half to the code, and commit it:

   ```bash
   mkdir -p src/exclosure/release_keys && cp ~/.ssh/exclosure_release.pub src/exclosure/release_keys/
   ```

8. Make the [Homebrew tap](https://docs.brew.sh/Taps), an empty public repository whose name starts with `homebrew-`. `release.sh` fills it.

   ```bash
   gh repo create josephbb/homebrew-tap --public --description "Install Exclosure with Homebrew"
   ```

   ```bash
   git config release.tap https://github.com/josephbb/homebrew-tap.git
   ```

## Share daily work

Commit to `next`, and push it:

```bash
git push github next
```

Each commit becomes public at once. If a commit fixes a security problem, don't push it. Publish the release with the fix first, which pushes the commit too.

## Publish a version

1. In `CHANGELOG.md`, change the heading **Next version** to the version and its date, such as `## 0.2.0 (January 15, 2027)`. Add the section if there is none. Say what changed for users, and what they have to do. If the version fixes a security problem, say so first.
2. Change the version in `pyproject.toml`, `src/exclosure/__init__.py`, and `CITATION.cff`. In `CITATION.cff`, change the date too.
3. Run `uv lock --upgrade`, and commit these changes. This takes newer versions of the packages that Exclosure uses, except those from the last week.
4. Run the script with the same version:

   ```bash
   ./release.sh 0.2.0
   ```

The script looks for mistakes and private details, builds the website, and tests the code in a clean copy. This takes about 5 minutes on a fast computer. Then it shows what will become public, and publishes only if you type `yes`. It asks for the passphrase of the release key after that. At the end, it updates the Homebrew tap.

To let people try a version early, add `rc1` to its number, such as `0.2.0rc1`. It uses the notes for `0.2.0`. GitHub marks it as a pre-release, and the website, `main`, and the Homebrew tap stay as they are.

## Change the release key

People's copies accept only the keys that came with their version. So the new key has to reach them first.

1. Make the new key, and copy its public half to `src/exclosure/release_keys`, next to the old one.
2. Publish a version, still signed with the old key.
3. Run `git config release.key PATH` with the new key. Sign the versions after that with it.
4. Delete the old public key once most people have updated. Anyone who skipped the version from step 2 then has to install Exclosure by hand.

## Fix a vulnerability in a package

People get the exact packages that `uv.lock` names, so a fix reaches them only with a new version of Exclosure. GitHub looks for known vulnerabilities every day, and sends an email if it finds one.

1. Run `uv lock --upgrade-package NAME`, with the name of the package.
2. Run `uv audit`. If it still finds the problem, the fix may be less than a week old. Add an exception below `exclude-newer` in `pyproject.toml`, and repeat step 1:

   ```toml
   exclude-newer-package = { NAME = false }
   ```

3. Publish a version. Remove the exception in the next one.

## Connect the domain, after the first release

1. In your own GitHub **Settings**, under **Pages**, add `exclosure.dev`. Copy the TXT record that GitHub shows to your DNS provider, then select **Verify**. This stops other people from publishing a site at the address.
2. In the repository's **Settings**, under **Pages**, choose the `gh-pages` branch and the `/ (root)` folder, if GitHub has not done so already. Check that the custom domain is `exclosure.dev`.
3. Add these DNS records. On Cloudflare, set each one to **DNS only**, so that GitHub can issue the certificate.

   | Type | Name | Content |
   |---|---|---|
   | A | `@` | `185.199.108.153` |
   | A | `@` | `185.199.109.153` |
   | A | `@` | `185.199.110.153` |
   | A | `@` | `185.199.111.153` |
   | CNAME | `www` | `josephbb.github.io` |

4. When GitHub offers **Enforce HTTPS**, turn it on. This can take a day. Until then, browsers refuse to open the site, because `.dev` addresses need HTTPS.

## Accept a contribution

Merge the pull request on GitHub, into `next`. The author keeps the credit. Then update this copy:

```bash
git pull github next
```

If the pull request is for `main`, change its branch on GitHub first.
