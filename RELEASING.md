# Publish a release

Daily work and its history stay in a private repository. GitHub gets one commit for each release, and serves the website at [exclosure.dev](https://exclosure.dev). [Decision 16](docs/decisions/0016-publish-releases-without-the-history.md) gives the reasons.

## Set up once

1. Create an empty public repository on GitHub, without a README or a license.
2. Connect this copy to it:

   ```bash
   git remote add github https://github.com/josephbb/exclosure.git
   ```

3. Choose the email address that releases show. GitHub lists a private one in **Settings**, under **Emails**.

   ```bash
   git config release.email ADDRESS
   ```

4. If your usual copy of Quarto cannot build the website, name one that can. For example, RStudio has its own:

   ```bash
   git config release.quarto /Applications/RStudio.app/Contents/Resources/app/quarto/bin/quarto
   ```

## Publish

1. Change the version in `pyproject.toml` and `src/exclosure/__init__.py`.
2. Run `uv lock`, and commit all three files.
3. Run the script with the same version:

   ```bash
   ./release.sh 0.1.0
   ```

The script builds the website and tests the code in a clean copy. It stops if a file contains your private server's name, your home folder, or the email address that you commit with. Then it lists what will become public, and publishes only if you type `yes`.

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

Do not merge a pull request on GitHub, because the next release would undo it. Copy its commits here instead, where `12` is its number:

```bash
git fetch github pull/12/head
```

```bash
git cherry-pick github/main..FETCH_HEAD
```

The author keeps the credit in the private history. A release shows only your name, so thank them in the pull request before you close it.
