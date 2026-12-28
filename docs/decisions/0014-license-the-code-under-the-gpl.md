# 14. License the code under the GPL

**Status:** Accepted

## Context

Exclosure will be public, and other people need a license to use it. We want scientists to use it freely, and we do not want anyone to turn it into a closed product.

A license that allows only non-commercial use would not be open source. It would also conflict with a package that Exclosure needs: Copier uses `jinja2-ansible-filters`, which has the GPL 3 license. MIT and Apache 2.0 fit that package, but they allow closed versions.

Exclosure copies starter files into each new project. If those files had the GPL too, scientists could wonder whether their own analyses must have it.

## Decision

- The code has the GPL 3 license.
- The starter files have CC0, which sets no conditions.
- The documents, including the standard, have CC BY 4.0.

## Consequences

- Anyone can use Exclosure, including companies. Anyone who shares a changed version must share its source.
- A project made with Exclosure can have any license.
- Other tools can follow the standard, and their authors only need to give credit.
- Someone could run a changed version as an online service without sharing the source. Exclosure runs on the user's own computer, so this matters little now.
- Code copied from another project must have a license that fits the GPL 3.
