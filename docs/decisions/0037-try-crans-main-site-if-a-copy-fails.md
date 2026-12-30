# 37. Try CRAN's main site if a copy fails

**Status:** Accepted

## Context

Exclosure installs R packages from `cloud.r-project.org`, which leads to a copy of CRAN nearby, or on Linux from [Posit's copy](0031-use-ready-made-r-packages-on-linux.md). In December 2026, the first one lost its list of packages for macOS for at least 19 hours. The packages were still there, and so was the list on CRAN's main site. New projects and builds that needed a package failed all the same.

## Decision

If the packages cannot be installed, Exclosure tries once more with CRAN's main site, `cran.r-project.org`. Creating a project uses the main site if the usual copy has no list of packages.

Exclosure does not check the usual copy first. That would add a download to every build, and it would miss other problems.

It tries again only if `renv.lock` names the usual copy and no other site. CRAN could have a different package with the same name as one from a private site.

`renv.lock` still names the usual copy, so a project does not depend on which site worked on one day.

## Consequences

- A broken copy makes an installation slower, but does not stop it. During the failure above, the first try took 32 seconds and the second 5.
- An installation that fails for another reason, such as a wrong version, now fails twice. Exclosure reports the first problem.
- If network access is limited, the installer can also reach `cran.r-project.org`. Agents cannot, unless the user allows it.
- On Linux, the main site has no ready-made packages, so R builds each one.
- Python projects have no second site.
