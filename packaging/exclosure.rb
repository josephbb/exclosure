# release.sh fills in the version and copies this file to our Homebrew tap. So change it in
# https://github.com/josephbb/exclosure, under packaging, and not in the tap.
class Exclosure < Formula
  desc "Protect raw data from changes while AI agents help with the analysis"
  homepage "https://exclosure.dev"
  url "https://github.com/josephbb/exclosure.git",
      tag:      "RELEASE_TAG",
      revision: "RELEASE_COMMIT"
  license "GPL-3.0-only"

  depends_on "git"
  depends_on "nono"
  depends_on "python@3.14"
  depends_on "uv"

  def install
    # uv.lock names the versions that Exclosure was tested with. uv stops if the hash of one differs.
    ENV["UV_PROJECT_ENVIRONMENT"] = libexec
    ENV["UV_PYTHON"] = formula_opt_bin("python@3.14")/"python3.14"
    ENV["UV_PYTHON_DOWNLOADS"] = "never"
    system "uv", "sync", "--frozen", "--no-dev", "--group", "build", "--no-editable",
           "--no-build-isolation-package", "exclosure"
    bin.install_symlink libexec/"bin/exclosure"
  end

  def caveats
    "To set up this computer, run: exclosure setup"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/exclosure --version")
  end
end
