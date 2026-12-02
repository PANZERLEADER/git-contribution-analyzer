# Homebrew Formula template for PANZERLEADER/homebrew-tap
# After publishing v0.9.1 to GitHub Releases / PyPI:
#   1. Copy this file to Formula/git-contribution-analyzer.rb in PANZERLEADER/homebrew-tap.
#   2. Users install with: brew install PANZERLEADER/tap/git-contribution-analyzer

class GitContributionAnalyzer < Formula
  include Language::Python::Virtualenv

  desc "Local-first deterministic Git evidence engine, Wrapped cards & read-only MCP server"
  homepage "https://github.com/PANZERLEADER/git-contribution-analyzer"
  url "https://files.pythonhosted.org/packages/source/g/git-contribution-analyzer/git_contribution_analyzer-0.9.1.tar.gz"
  sha256 "cfefd57fd888d31cf75def02f9325f12dda15d3af8b62e57b72950d779ce5339"
  license "Apache-2.0"

  depends_on "python@3.12"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "0.9.1", shell_output("#{bin}/gca --version")
  end
end
