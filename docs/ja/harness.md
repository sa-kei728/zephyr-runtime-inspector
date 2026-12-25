# エージェントハーネス

[English](../harness.md)

このリポジトリは、pstack の日本語版である [pstack-jp](https://github.com/sa-kei728/pstack-jp) を、Claude Code のプラグインとして宣言しています。pstack は、AI を使った開発のためのスキル60個とサブエージェント2個をまとめたものです。スキル名とコマンドは英語、指示の内容は日本語です。pstack のファイルはリポジトリに含めていません。

pstack のコマンドを覚えたり入力したりする必要はありません。普段の言葉で頼めば、合うスキルがあるときに Claude Code が選びます。詳しくは[使い方](#使い方)を参照してください。

## 導入

Claude Code 2.1.324 以降が必要です。`claude --version` で確認し、`claude update` で更新できます。

`.claude/settings.json` は使用するプラグインを宣言するだけで、ダウンロードはしません。clone するたびに1回、リポジトリのルートで実行してください。

```sh
claude plugin marketplace add sa-kei728/pstack-jp@749a6f2844726431f293a8abccbc5d7fb69c29c5 --scope project
claude plugin install pstack@pstack-jp --scope project
```

その後、Claude Code を再起動します。`claude plugin list` で `pstack@pstack-jp` が有効と表示されれば完了です。

自分のユーザー設定に、固定なしの `pstack-jp` をすでに追加している場合は、取得元が異なるため1つ目のコマンドが失敗します。その場合は飛ばして、2つ目だけを実行してください。使われるのは、固定した版ではなくユーザー設定の版です。

## 使い方

いつもどおり、やりたいことを言葉で伝えてください。どの pstack スキルが合うか、先に確認するかどうかは、プロジェクトのスキル [`pstack-auto`](../../.claude/skills/pstack-auto/SKILL.md) が Claude Code に指示します。

**確認なしで使うもの**：どのスキルを使うかを、Claude が1行で知らせます。

| 頼み方の例 | スキル |
|---|---|
| 「ログインはどういう仕組み?」「このコードはどこに置くべき?」 | `how` |
| 「なぜこの書き方になっているの?」 | `why` |
| 「ここを変えたら何が壊れる?」 | `blast-radius` |
| 「速くなった?」(Claude が測った数値を報告するとき) | `benchmark-checklist` |
| 「合計がおかしい。テストで再現して直して」 | `tdd` |

**先に提案するもの**：複数のサブエージェントを動かし、トークンを多く使うため、Claude が提案して返事を待ちます。

| 頼み方の例 | スキル |
|---|---|
| 「この機能を追加して。画面とテストも」 | `poteto-mode` |
| 「コードを書く前に、型とモジュールの分け方を考えて」 | `architect` |
| 「マージ前にしっかりレビューして」 | `interrogate` |
| 「何案か作って、一番いいものを選んで」 | `arena` |
| 「この50個のパッケージに同じ修正をして」 | `swarm` |
| 「全部 TypeScript に移行して」 | `figure-it-out` |

- 「はい」と答えるとスキルを使って始めます。「いいえ」と答えると、スキルなしで作業します。
- 確認は不要だと伝えた場合や、これから席を離れると伝えた場合は、返事を待たずに始めます。例：「朝までに終わらせておいて。もう寝ます」
- 小さな修正や、設定値を1つ調べるような簡単な確認では、pstack を使いません。
- これはモデルへの指示であり、必ず守られる仕組みではありません。見落としたり、別のスキルを選んだりすることもあります。「`interrogate` を使って」のように、自分でスキルを指定することもできます。
- 自動で使うものと提案するものを変えるには、`.claude/skills/pstack-auto/SKILL.md` の2つの表の間で行を移します。
- `.claude/settings.json` で、Claude が pstack のファイルを確認なしで読めるようにしています。この設定は、Claude Code でフォルダーを信頼した後に有効になります。

コマンドを入力して使うこともできます。

| コマンド | 用途 |
|---|---|
| `/pstack:poteto-help` | 作業に合うスキルを尋ねる |
| `/pstack:poteto-mode` | 複雑な作業を pstack の一連の手順で進める |
| `/pstack:setup-pstack` | 役割ごとに使うモデルを選ぶ |

- pstack は1つの作業で複数のサブエージェントを動かすことがあり、素のエージェントよりトークンを多く使います。
- `setup-pstack` の設定は `~/.claude/rules/pstack-models.md` に書き込まれます。これは個人用の設定で、自分のすべてのプロジェクトに適用され、リポジトリでは共有されません。
- 一部のスキルは Cursor の機能を前提としており、Claude Code では完全には動きません。

## 更新

指示の内容が確認なしに変わらないよう、pstack は特定のコミットに固定しています。現在の固定先は `749a6f2` で、pstack 0.15.51 をもとにしています。

1. [pstack-jp](https://github.com/sa-kei728/pstack-jp/commits/main) で変更内容を確認し、使用するコミットを決めます。
2. 40文字の完全な SHA を指定して実行します。1つ目のコマンドで `.claude/settings.json` の固定先も更新されます。

   ```sh
   claude plugin marketplace add sa-kei728/pstack-jp@<commit-sha> --scope project
   claude plugin update pstack@pstack-jp --scope project
   ```

3. この文書と英語版の SHA と pstack のバージョンを更新し、コミットします。

Claude Code が保持するマーケットプレイスのコピーは、ユーザーごとに1つです。同じ PC の複数のリポジトリで異なるコミットに固定している場合、以後の導入と更新には最後に追加したものが使われます。

## 取り外し

```sh
claude plugin uninstall pstack@pstack-jp --scope project
claude plugin marketplace remove pstack-jp --scope project
```

`.claude/skills/pstack-auto/` と、`.claude/settings.json` の `permissions` にある `pstack-jp` の項目を削除します。`.claude/settings.json` に `pstack-jp` の記述が残っていないことを確認します。その後、この文書と英語版、それらへのリンクを削除してください。

## pstack-jp を使う理由

元の pstack は、[cursor/plugins](https://github.com/cursor/plugins) で英語版が公開されています。[backnotprop/pstack](https://github.com/backnotprop/pstack) はそのミラーで、より多くのエージェントで動くように手を加えたものです。pstack-jp は、このミラーを日本語にしています。pstack-jp はミラーの更新を毎週取り込みますが、上記のとおり固定しているため、固定先を更新するまでこのリポジトリには反映されません。

英語版を使う場合は、[取り外し](#取り外し)の手順を `.claude/settings.json` の確認まで行い、同じ方法で `cursor/plugins` を追加して `pstack@cursor-plugins` を導入してください。`pstack-auto` は pstack-jp のファイルを読むため、スキルの自動選択は pstack-jp でだけ動きます。どちらも名前が `pstack` なので、両方を同時に有効にしないでください。

pstack は MIT License で公開されています。
