# 既存のZephyrツールの手引き

[English](../../guide/README.md)

Zephyrには、動作中のシステムを調べるツールがいくつもあり、必要な環境はそれぞれ違います。まず、知りたいことから選んでください。

> この手引きのコマンドは、Zephyr v4.5.1と各ツールの公式文書に基づいています。2026-12-26に、WSL2の`native_sim`とQEMUで実行して確かめました。実機が必要な手順はまだ実行しておらず、該当する箇所は各ページに書いています。

## ツールを選ぶ

| 知りたいこと | ツール | 必要なもの |
|---|---|---|
| スレッドのスタックが足りなくなりそうか | [Thread Analyzer](thread-analyzer.md) | コンソール。`native_sim`では使えない |
| スレッド、ヒープ、ミューテックスの今の様子 | [ZView](zview.md) | デバッグプローブ、またはQEMU |
| 各スレッドがいつ動き、何を待っていたか | [トレース](tracing.md) | `native_sim`、または機器からトレースを取り出す手段 |
| ドライバーが初期化される順番 | `west build -t initlevels` | ビルド済みのアプリだけ |

手元に機器がなければ、[トレース](tracing.md)から始めるのがおすすめです。`native_sim`を使えば、PCだけで試せます。

## 2つの調べ方

- **サンプリング**は、一定間隔でその時点の状態を見ます。結果が読みやすく、スタックやCPUを使いすぎているスレッドを探すのに向いています。見ていない間に起きたことは分かりません。Thread AnalyzerとZViewはこの方式です。
- **トレース**は、起きたことを時刻付きですべて記録します。遅れた理由まで調べられますが、データ量が多く、機器の負荷も増えます。

まずサンプリングで怪しいスレッドを見つけ、次にトレースで理由を調べる、という順番が基本です。

## その他のツール

次のツールは、まだ手引きを用意していません。

| ツール | 特徴 |
|---|---|
| [SEGGER SystemView](https://www.segger.com/products/development-tools/systemview/) | SEGGER RTTを使う時系列表示ツール。Zephyrでは`rtt-tracing`スニペットで使える |
| [Percepio View、Tracealyzer](https://docs.zephyrproject.org/4.5.0/services/tracing/index.html) | 時系列表示ツール。Viewは無償で、一定量を記録して後から見る。Tracealyzerは有償で、連続した記録にも対応 |
| [zTracer](https://github.com/qualcomm-zephyr/zephyr-tracer) | UART経由のCTFトレースを使うプロファイラー。導入時にZephyr本体へパッチを当てる |
