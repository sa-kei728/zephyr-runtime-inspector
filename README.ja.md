# Zephyr Runtime Inspector

[English](README.md)

> Zephyr RTOS向けに、起動時間の内訳表示、FWバージョン間の性能比較、ネットワーク経由の実行時監視を行うツールです。既存のトレース・プロファイリングツールを使い始めるための手引きも載せています。非公式・開発中です。

**現在の状況:** 計画段階です。ツール本体はまだありません。[既存ツールの手引き](docs/ja/guide/README.md)は初稿を読めます。

## できるようにすること

| 機能 | 答えたい疑問 |
|---|---|
| 起動時間の内訳 | どの初期化処理のせいで起動が遅いのか |
| FW間の比較 | 今回の更新で何が遅くなったのか |
| TCP/IP経由のスレッド監視 | デバッグプローブのない機器で、各スレッドがCPUとスタックをどれだけ使っているか |
| スケジューリング分析 | 周期処理のスレッドがなぜ遅れるのか |

まずZephyrの`native_sim`とQEMUで開発し、その後で実機に対応します。シミュレーターで測った時間は、実機の性能を表しません。

## 既存ツールとの関係

これらの疑問の多くには、Zephyrの既存ツールで答えられます。このプロジェクトは、それらの置き換えを目指しません。目的に合うツールを選んで使い始められるように、[手引き](docs/ja/guide/README.md)を用意しています。たとえば、デバッグプローブがあってスレッドの様子を見たい場合は、[ZView](docs/ja/guide/zview.md)が向いています。

## 開発

確認用のスクリプトには、Python 3.12以降が必要です。追加のパッケージはいりません。

```sh
python3 scripts/check_docs.py          # 要求、機能、テスト、リンクの整合を確認
python3 -m unittest discover tests     # テスト
```

作業を始める前に、[現在の状況](docs/STATUS.md)を読んでください。

## ドキュメント

- [現在の状況と次の作業](docs/STATUS.md)
- [要求仕様](docs/requirements.md)
- [全体仕様](docs/architecture.md)
- [機能仕様](docs/features/)
- [決定記録](docs/decisions.md)
- [既存ツールの手引き](docs/ja/guide/README.md)
- [開発ツール](docs/ja/tools.md)
- [エージェントハーネス](docs/ja/harness.md)
- [AGENTS.md](AGENTS.md): コーディングエージェントへの指示(英語)

## ライセンス

[Apache License 2.0](LICENSE)

これは非公式のプロジェクトです。Zephyr ProjectおよびThe Linux Foundationとの提携関係はなく、承認も受けていません。ZephyrはThe Linux Foundationの登録商標です。
