#!/usr/bin/env bash
#
# Installs the recommended development tools on macOS with Homebrew.
# Tools that are already installed are skipped. Shell profiles are not changed.
# See docs/tools.md for what each tool is for.
#
# Usage: bash scripts/setup.sh [--dry-run]

# Keep this compatible with bash 3.2, the version that ships with macOS.
set -u

dry_run=false
case "${1:-}" in
  '') ;;
  --dry-run) dry_run=true ;;
  -h | --help)
    echo 'Usage: bash scripts/setup.sh [--dry-run]'
    exit 0
    ;;
  *)
    echo "Unknown option: $1" >&2
    exit 2
    ;;
esac

has() {
  command -v "$1" >/dev/null 2>&1
}

if ! has brew; then
  echo 'Homebrew was not found. Install it from https://brew.sh, then run this script again.' >&2
  exit 1
fi

failed=''

# Each entry is command:formula.
for entry in gh:gh ghq:ghq fzf:fzf lazygit:lazygit wt:worktrunk; do
  cmd="${entry%%:*}"
  formula="${entry#*:}"

  if has "$cmd"; then
    echo "[skip]    $cmd is already installed"
  elif "$dry_run"; then
    echo "[dry-run] brew install $formula"
  else
    echo "[install] $formula"
    brew install "$formula" || failed="$failed $formula"
  fi
done

echo
has git || echo '[missing] git: xcode-select --install'
has claude || echo '[missing] Claude Code: https://code.claude.com/docs/en/setup'

echo 'Next steps (open a new terminal first):'
echo '  gh auth login'
echo '  wt config shell install'
echo '  See docs/harness.md to install the pstack plugin.'

if [ -n "$failed" ]; then
  echo
  echo "Failed to install:$failed" >&2
  exit 1
fi
