# Development Tools

[日本語](ja/tools.md)

General tools that are useful in any development environment, whatever the language or framework.

## Install

The scripts install GitHub CLI and the recommended tools, and skip anything already installed. They do not change your shell profile.

Windows (winget):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -DryRun   # preview
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

macOS (Homebrew):

```sh
bash scripts/setup.sh --dry-run   # preview
bash scripts/setup.sh
```

## Required

| Tool | Purpose | Windows | macOS |
|---|---|---|---|
| [Git](https://git-scm.com/) | Version control | `winget install --id Git.Git -e` | `xcode-select --install` |
| [GitHub CLI](https://cli.github.com/) (`gh`) | Issues, pull requests, and releases from the terminal, for you and your agent | `winget install --id GitHub.cli -e` | `brew install gh` |
| [Claude Code](https://code.claude.com/docs/en/setup) | Coding agent | See the link | See the link |

## Recommended

| Tool | Purpose | Windows | macOS |
|---|---|---|---|
| [ghq](https://github.com/x-motemen/ghq) | Clones repositories into one predictable folder layout | `winget install --id x-motemen.ghq -e` | `brew install ghq` |
| [fzf](https://github.com/junegunn/fzf) | Fuzzy finder, used here to pick a ghq repository | `winget install --id junegunn.fzf -e` | `brew install fzf` |
| [lazygit](https://github.com/jesseduffield/lazygit) | Terminal UI for reviewing diffs and staging changes | `winget install --id JesseDuffield.lazygit -e` | `brew install lazygit` |
| [Worktrunk](https://worktrunk.dev/) | Manages Git worktrees, so several agents can work in parallel | `winget install --id max-sixty.worktrunk -e` | `brew install worktrunk` |

### Notes

- **Worktrunk on Windows:** `wt` already belongs to Windows Terminal, so use `git-wt` instead.
- **Worktrunk shell integration:** run `git-wt config shell install` on Windows or `wt config shell install` on macOS. This changes your shell profile.
- **Jump to a repository with ghq and fzf:**

  ```powershell
  Set-Location (ghq list --full-path | fzf)   # PowerShell
  ```

  ```sh
  cd "$(ghq list --full-path | fzf)"          # bash, zsh
  ```

## Optional

The scripts do not install these. Choose them by preference.

| Tool | Purpose |
|---|---|
| [Neovim](https://neovim.io/) | Reading code and making small edits in the terminal |
| [Rex](https://www.superlogical.com/rex) | Terminal with built-in persistent sessions |
| [Aqua Voice](https://aquavoice.com/) | Voice input |
| [Codex CLI](https://github.com/openai/codex) | Another coding agent; it also reads `AGENTS.md` |

## Optional agent skills

| Skill | Purpose |
|---|---|
| [grilling](https://github.com/mattpocock/skills/tree/main/skills/productivity/grilling) | The agent interviews you one question at a time to work out a design |
| [yomiyasu](https://github.com/nanaism/yomiyasu) | Edits Japanese text so that it reads naturally |

For the pstack skill set, see [harness.md](harness.md).

## Source

The selection started from [this article (Japanese)](https://zenn.dev/route06/articles/ada3490bde22a4), published in December 2026. fzf was added to go with ghq.
