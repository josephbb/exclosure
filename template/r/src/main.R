# Run the whole analysis, one stage at a time, in order.
#
# Run from the project folder:
#
#     Rscript src/main.R
#
# The settings come from config.toml and the output goes to results/, unless you give
# others with --config and --output.

# Load each file of stages here, for example: source("src/data/clean.R")

# Add each stage here, in the order in which it must run. A stage is a function that
# takes the settings and the output folder, and stops with an error if it fails.
# For example: STAGES <- list(clean = clean_data)
STAGES <- list()

read_option <- function(name, default) {
  arguments <- commandArgs(trailingOnly = TRUE)
  position <- match(name, arguments)
  if (is.na(position)) return(default)
  if (position == length(arguments)) stop(name, " needs a value")
  arguments[[position + 1]]
}

main <- function() {
  settings <- RcppTOML::parseTOML(read_option("--config", "config.toml"))
  output <- read_option("--output", "results")
  dir.create(output, recursive = TRUE, showWarnings = FALSE)
  for (name in names(STAGES)) {
    cat("==", name, "\n")
    STAGES[[name]](settings, output)
  }
}

# This is true when Rscript runs this file, and false when a test loads it.
if (sys.nframe() == 0) main()
