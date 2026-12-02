# Homebrew Formula template for PANZERLEADER/homebrew-tap
# After publishing v0.9.0 to GitHub Releases / PyPI:
#   1. Replace <SHA256_OF_SDIST_TAR_GZ> with the sdist SHA-256 from PyPI or SHA256SUMS.txt.
#   2. Copy this file to Formula/git-contribution-analyzer.rb in PANZERLEADER/homebrew-tap.
#   3. Users install with: brew install PANZERLEADER/tap/git-contribution-analyzer

class GitContributionAnalyzer < Formula
  include Language::Python::Virtualenv

  desc "Local-first deterministic Git evidence engine, Wrapped cards & read-only MCP server"
  homepage "https://github.com/PANZERLEADER/git-contribution-analyzer"
  url "https://files.pythonhosted.org/packages/source/g/git-contribution-analyzer/git_contribution_analyzer-0.9.0.tar.gz"
  sha256 "0f65d780d50f8043e3a19cde8fd8334098d1f6a9f4c63f2db871a55555a78d42"
  license "Apache-2.0"

  depends_on "python@3.12"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "0.9.0", shell_output("#{bin}/gca --version")
  end
end
