# Set up renv in a new project, and write a lockfile that lists the newest version of
# each package and of everything that it needs. This installs none of them.
#
#     Rscript --vanilla create_renv_project.R CRAN OTHER_CRAN PACKAGE ...
#
# The lockfile names the first address. The second is used here if the first is broken.

arguments <- commandArgs(trailingOnly = TRUE)
repositories <- c(CRAN = arguments[1])
wanted <- arguments[-(1:2)]
for (address in arguments[1:2]) {
  options(repos = c(CRAN = address))
  available <- available.packages()
  if (nrow(available) > 0) break
}

# Use a temporary copy of renv, and leave the user's own files as they are.
temporary <- tempfile("renv-")
dir.create(temporary)
Sys.setenv(RENV_PATHS_ROOT = file.path(temporary, "root"), RENV_CONFIG_CACHE_ENABLED = "FALSE")
install.packages("renv", lib = temporary, quiet = TRUE)
library(renv, lib.loc = temporary, warn.conflicts = FALSE)

kinds <- c("Depends", "Imports", "LinkingTo")
basic <- rownames(installed.packages(priority = "base"))
needed <- unlist(tools::package_dependencies(wanted, available, kinds, recursive = TRUE))
packages <- sort(setdiff(unique(c(wanted, needed)), basic))
missing <- setdiff(packages, rownames(available))
if (length(missing) > 0) {
  stop("CRAN has no package named ", paste(missing, collapse = ", "), call. = FALSE)
}

describe <- function(name) {
  record <- list(
    Package = name, Version = available[[name, "Version"]],
    Source = "Repository", Repository = "CRAN"
  )
  for (kind in kinds) {
    entries <- available[[name, kind]]
    # CRAN's list breaks long entries over several lines.
    entries <- gsub("[[:space:]]+", " ", entries)
    if (!is.na(entries)) record[[kind]] <- as.list(trimws(strsplit(entries, ",")[[1]]))
  }
  record
}

# "all" records every package that the user installs, so none is left out by mistake.
invisible(capture.output(
  scaffold(".", repos = repositories, settings = list(snapshot.type = "all")),
  type = "output"
))
lockfile <- list(
  R = list(Version = as.character(getRversion()), Repositories = repositories),
  Packages = sapply(packages, describe, simplify = FALSE)
)
invisible(lockfile_write(structure(lockfile, class = "renv_lockfile"), "renv.lock"))

# Each computer installs its own copies, so the project does not need this one.
unlink(file.path("renv", "library"), recursive = TRUE)
