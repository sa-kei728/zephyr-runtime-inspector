# 開発ツール

[English](../tools.md)

言語やフレームワークを問わず、どの開発環境でも役立つ汎用ツールの一覧です。

## 導入

スクリプトは GitHub CLI と推奨ツールを導入します。導入済みのものは飛ばし、シェルの設定ファイルは変更しません。

Windows(winget):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -DryRun   # 内容の確認のみ
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

macOS(Homebrew):

```sh
bash scripts/setup.sh --dry-run   # 内容の確認のみ
bash scripts/setup.sh
```

## 必須

| ツール | 用途 | Windows | macOS |
|---|---|---|---|
| [Git](https://git-scm.com/) | バージョン管理 | `winget install --id Git.Git -e` | `xcode-select --install` |
| [GitHub CLI](https://cli.github.com/)(`gh`) | Issue、プルリクエスト、リリースをターミナルから操作する。エージェントも利用する | `winget install --id GitHub.cli -e` | `brew install gh` |
| [Claude Code](https://code.claude.com/docs/en/setup) | コーディングエージェント | リンク先を参照 | リンク先を参照 |

## 推奨

| ツール | 用途 | Windows | macOS |
|---|---|---|---|
| [ghq](https://github.com/x-motemen/ghq) | リポジトリを決まったフォルダ構成で clone する | `winget install --id x-motemen.ghq -e` | `brew install ghq` |
| [fzf](https://github.com/junegunn/fzf) | あいまい検索。ここでは ghq のリポジトリ選択に使う | `winget install --id junegunn.fzf -e` | `brew install fzf` |
| [lazygit](https://github.com/jesseduffield/lazygit) | 差分の確認やステージングをターミナルの画面上で行う | `winget install --id JesseDuffield.lazygit -e` | `brew install lazygit` |
| [Worktrunk](https://worktrunk.dev/) | Git worktree を管理する。複数のエージェントを並行して動かしやすくなる | `winget install --id max-sixty.worktrunk -e` | `brew install worktrunk` |

### 補足

- **Windows の Worktrunk:** `wt` は Windows Terminal が使っているため、代わりに `git-wt` を使います。
- **Worktrunk のシェル統合:** Windows では `git-wt config shell install`、macOS では `wt config shell install` を実行します。シェルの設定ファイルが変更されます。
- **ghq と fzf でリポジトリへ移動する:**

  ```powershell
  Set-Location (ghq list --full-path | fzf)   # PowerShell
  ```

  ```sh
  cd "$(ghq list --full-path | fzf)"          # bash、zsh
  ```

## 任意

スクリプトでは導入しません。好みに応じて選んでください。

| ツール | 用途 |
|---|---|
| [Neovim](https://neovim.io/) | ターミナルでコードを読んだり、小さな修正をしたりする |
| [Rex](https://www.superlogical.com/rex) | セッションを維持する機能を備えたターミナル |
| [Aqua Voice](https://aquavoice.com/ja) | 音声入力 |
| [Codex CLI](https://github.com/openai/codex) | 別のコーディングエージェント。`AGENTS.md` も読み込む |

## 任意のエージェントスキル

| スキル | 用途 |
|---|---|
| [grilling](https://github.com/mattpocock/skills/tree/main/skills/productivity/grilling) | エージェントが一問ずつ質問し、設計を具体化する |
| [yomiyasu](https://github.com/nanaism/yomiyasu) | 日本語の文章を自然で読みやすく整える |

pstack のスキル集については [harness.md](harness.md) を参照してください。

## 出典

[2026年12月公開のこの記事](https://zenn.dev/route06/articles/ada3490bde22a4)を出発点に選びました。fzf は ghq と組み合わせるために追加したものです。
