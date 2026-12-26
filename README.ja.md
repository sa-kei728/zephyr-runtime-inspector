# Zephyr Runtime Inspector

[English](README.md)

> Zephyr RTOS向けに、起動時間の内訳表示、FWバージョン間の性能比較、ネットワーク経由の実行時監視を行うツールです。既存のトレース・プロファイリングツールを使い始めるための手引きも載せています。非公式・開発中です。

**現在の状況:** 開発の初期段階です。以下の機能はすべて、Zephyrのシミュレーター(`native_sim`とQEMU)で動きます。実機ではまだ動かしていません。

![ダッシュボードのOverview画面。直近1分のCPUの負荷、使用率の高いメモリ、CPUをよく使うスレッドが並ぶ](docs/images/dashboard-overview.png)

*QEMUで動かしたデモアプリの様子です。シミュレーターの値は、実機の性能を表しません。*

## クイックスタート

実機なしで、デモの様子をブラウザーで見られます。LinuxまたはWSL2と、Python 3.12以降、`~/zephyrproject`に入れた[Zephyr v4.5.1とSDK](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html)が必要です。

**端末1: Board側。** デモアプリをビルドし、QEMUで動かします。

```sh
git clone --branch v0.3.0 https://github.com/sa-kei728/zephyr-runtime-inspector.git ~/zri-quickstart
cd ~/zephyrproject && source .venv/bin/activate
west build -b qemu_x86 -d ~/zri-qemu ~/zri-quickstart/target/app
west build -d ~/zri-qemu -t run
```

**端末2: Host側。** リリースをダウンロードし、ダッシュボードを起動します。

```sh
cd ~/zri-quickstart
curl -LO https://github.com/sa-kei728/zephyr-runtime-inspector/releases/download/v0.3.0/zri-v0.3.0.zip
python3 -m zipfile -e zri-v0.3.0.zip .
cd zri-v0.3.0
python3 -m zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

<http://127.0.0.1:8243/>を開きます。WSL2の場合は、Windowsのブラウザーでも開けます。

終えるときは、端末2でCtrl+C、端末1でCtrl+Aに続けてXを押します。

## できること

| 機能 | 答えたい疑問 | 画面 | コマンド |
|---|---|---|---|
| 起動時間の内訳 | どの初期化処理のせいで起動が遅いのか | Boot | `boot` |
| FW間の比較 | 今回の更新で何が遅くなったのか | Boot | `compare` |
| スレッド監視 | デバッグプローブのない機器で、各スレッドがCPUとスタックをどれだけ使っているか | Threads | `threads` |
| Zephyr標準のメトリクス | メモリ、CPUの負荷、ネットワーク統計、自分で定義したカウンターがどう変わるか | Metrics | `metrics` |
| スケジューリング分析 | 周期処理のスレッドがなぜ遅れるのか | Trace | `trace`、`intervals` |
| 履歴 | 見ていなかった間に、メトリクスがどう変わったか | History | `serve` |

| Threads | Boot | History |
|---|---|---|
| [![Threads画面。各スレッドのCPU使用率、優先度、スタックの使用量](docs/images/dashboard-threads.png)](docs/images/dashboard-threads.png) | [![Boot画面。初期化処理ごとの時間が、かかった順に並ぶ](docs/images/dashboard-boot.png)](docs/images/dashboard-boot.png) | [![History画面。Targetの起動ごとの記録と、1つの値の推移](docs/images/dashboard-history.png)](docs/images/dashboard-history.png) |

実機ではまだ動かしていないので、実機の写真はありません。コマンドの表示例は、[Host側](docs/ja/host.md)の文書にあります。

これらの疑問の多くには、Zephyrの既存ツールで答えられます。このプロジェクトは、それらの置き換えを目指しません。目的に合うツールは、[既存ツールの手引き](docs/ja/guide/README.md)で選べます。たとえば、デバッグプローブがあってスレッドの様子を見たい場合は、[ZView](docs/ja/guide/zview.md)が向いています。

## Board側とHost側

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
  subgraph host["Host側: 自分のPC"]
    browser["ブラウザー"] -- "HTTP(同じPCの中だけ)" --> zri["python3 -m zri<br>(Python)"]
  end
  subgraph board["Board側: 自分のFW"]
    agent["ZRIのAgent<br>(Zephyrモジュール、C)"] --- app["自分のアプリ"]
  end
  zri -- "TCPポート4243" --> agent
```

| | Board側 | Host側 |
|---|---|---|
| 何のことか | ボードやシミュレーターで動くFW | FWの様子を見るPC |
| 必要なもの | LinuxまたはWSL2、Zephyr v4.5.1とSDK | Python 3.12以降、ブラウザー |
| やること | 1. アプリにモジュールを加える<br>2. 報告する内容を有効にする<br>3. FWにIPアドレスを設定する<br>4. ビルドして動かす | 1. [リリース](https://github.com/sa-kei728/zephyr-runtime-inspector/releases)を展開する<br>2. `python3 -m zri serve アドレス`を実行する<br>3. 画面を開く |
| 詳しい手順 | **[Board側](docs/ja/board.md)** | **[Host側](docs/ja/host.md)** |

接続に認証と暗号化はありません。Agentは、開発用のビルドでだけ有効にし、信頼できるネットワークで使ってください。

## 対応環境

「確認済み」は、テストか人が動かして確かめたことを表します。「ビルドのみ」は、まだ誰も動かしていないことを表します。

**Board側。** Zephyr v4.5.1とSDK 1.0.1を、Ubuntu 24.04(WSL2を含む)で使います。接続はIPv4のTCPです。

| ボード | 状態 | 起動、比較 | スレッド | メトリクス | トレース |
|---|---|---|---|---|---|
| `qemu_x86` | 確認済み | 可 | 可 | 可 | 可 |
| `native_sim` | 確認済み | 可。ただし処理の時間は0 ms | 不可 | CPUの負荷は不可、ネットワークの件数は0のまま | 可 |
| `qemu_cortex_m3` | `tests/`のアプリで確認済み。デモは未確認 | 可 | 可 | 未確認 | 未確認 |
| `frdm_mcxn947/mcxn947/cpu0` | ビルドのみ | - | - | - | - |
| ほかのボード | 未確認 | - | - | - | - |

複数のCPUを使うFW(`CONFIG_SMP`)でのトレースの記録には対応していません。

**Host側。**

| 項目 | 確認済み | 未確認 |
|---|---|---|
| OS | Ubuntu 24.04(WSL2を含む)、Windows 11、Windows Server 2025 | macOS、ほかのLinux |
| Python | 3.12。追加のパッケージはいらない | 3.13以降(動く見込み) |
| ブラウザー | Chromium | Firefox、Safari |
| Node.js(画面を自分でビルドする場合だけ) | 26 | 22から25(動く見込み) |

## 開発

確認用のスクリプトには、Python 3.12以降が必要です。追加のパッケージはいりません。デモアプリを動かすテストには上記のZephyrも必要で、ない場合はスキップされます。

```sh
python3 scripts/check_docs.py          # 要求、機能、テスト、リンクの整合を確認
python3 -m unittest discover tests     # テスト
```

ダッシュボードの検査は別にあり、Node.jsが必要です。[web/README.md](web/README.md)(英語)を参照してください。GitHub Actionsでも、プルリクエストごとと`main`の更新時に、すべてを実行します。Zephyrがいらないテストは、Windowsでも実行します。

作業を始める前に、[現在の状況](docs/STATUS.md)を読んでください。

## ドキュメント

- [Board側](docs/ja/board.md)と[Host側](docs/ja/host.md): このツールの使い方
- [既存ツールの手引き](docs/ja/guide/README.md)
- [開発ツール](docs/ja/tools.md)
- [エージェントハーネス](docs/ja/harness.md)
- [AGENTS.md](AGENTS.md): コーディングエージェントへの指示(英語)

開発の文書は、[現在の状況と次の作業](docs/STATUS.md)、[要求仕様](docs/requirements.md)、[全体仕様](docs/architecture.md)、[機能仕様](docs/features/)、[決定記録](docs/decisions.md)です。

## ライセンス

[Apache License 2.0](LICENSE)

これは非公式のプロジェクトです。Zephyr ProjectおよびThe Linux Foundationとの提携関係はなく、承認も受けていません。ZephyrはThe Linux Foundationの登録商標です。
