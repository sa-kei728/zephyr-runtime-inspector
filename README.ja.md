# Zephyr Runtime Inspector

[English](README.md)

> Zephyr RTOS向けに、起動時間の内訳表示、FWバージョン間の性能比較、ネットワーク経由の実行時監視を行うツールです。既存のトレース・プロファイリングツールを使い始めるための手引きも載せています。非公式・開発中です。

**現在の状況:** 開発の初期段階です。`native_sim`で動くアプリの起動時間の内訳をTCP経由で表示し、2つのFWの結果を比べられます。周期処理が遅れた原因も調べられます。QEMUでは、スレッドの監視もできます。Zephyr自身が集めているメトリクスは、どちらでも表示できます。これらはすべて、ブラウザーのダッシュボードでも見られます。実機ではまだ動かしていません。[既存ツールの手引き](docs/ja/guide/README.md)は初稿を読めます。

## できるようにすること

| 機能 | 答えたい疑問 |
|---|---|
| 起動時間の内訳 | どの初期化処理のせいで起動が遅いのか |
| FW間の比較 | 今回の更新で何が遅くなったのか |
| TCP/IP経由のスレッド監視 | デバッグプローブのない機器で、各スレッドがCPUとスタックをどれだけ使っているか |
| スケジューリング分析 | 周期処理のスレッドがなぜ遅れるのか |
| Zephyr標準のメトリクス | メモリ、CPUの負荷、ネットワーク統計、自分で定義したカウンターがどう変わるか |
| Webダッシュボード | これらをブラウザーでまとめて見られるか |
| 履歴 | 見ていなかった間に、メトリクスがどう変わったか |

まずZephyrの`native_sim`とQEMUで開発し、その後で実機に対応します。シミュレーターで測った時間は、実機の性能を表しません。

## 既存ツールとの関係

これらの疑問の多くには、Zephyrの既存ツールで答えられます。このプロジェクトは、それらの置き換えを目指しません。Zephyr自身が集めているメトリクスも、測り直さずに公開APIから読み取ります。目的に合うツールを選んで使い始められるように、[手引き](docs/ja/guide/README.md)を用意しています。たとえば、デバッグプローブがあってスレッドの様子を見たい場合は、[ZView](docs/ja/guide/zview.md)が向いています。

## 試してみる

LinuxまたはWSL2と、`~/zephyrproject`に入れた[Zephyr v4.5.1](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html)が必要です。環境の作り方は[F01の手順1](docs/features/F01-connection.md#作業手順)にあります。

```sh
# 端末1: デモアプリをビルドして動かす
cd ~/zephyrproject && source .venv/bin/activate
west build -b native_sim -d ~/zri-demo <リポジトリ>/target/app
~/zri-demo/zephyr/zephyr.exe

# 端末2: 起動の様子を表示する
cd <リポジトリ>/host
python3 -m zri boot 127.0.0.1 --elf ~/zri-demo/zephyr/zephyr.exe
```

初期化処理ごとの時間と結果が一覧で表示されます。`--by-time`を付けると、時間のかかった順に並びます。`native_sim`では通常の処理をしても時間が進まないため、このデモではすべて0 msになります。時刻を信頼できない段階で動いた処理は、時間の代わりに`not measurable`(計測不可)と表示されます。

更新で何が遅くなったかを調べるには、それぞれのFWの起動結果を保存し、2つのファイルを比べます。

```sh
# 前のFWを動かした状態で
python3 -m zri boot 127.0.0.1 --elf ~/zri-demo/zephyr/zephyr.exe --save ~/old.json
# ビルドし直して、新しいFWを動かした後
python3 -m zri boot 127.0.0.1 --elf ~/zri-demo/zephyr/zephyr.exe --save ~/new.json
python3 -m zri compare ~/old.json ~/new.json
```

遅くなった量の大きい順に表示されます。増加が10%と1 msの両方を超えた時間があれば、`compare`は終了コード3で終わるので、CIを失敗させられます。許容範囲は`--limit-percent`と`--limit-ms`で変えられます。前のFWでは`zri_app_ready()`が呼ばれ、新しいFWでは保存した時点でまだ呼ばれていない場合も、終了コードは3です。`boot --save`は、アプリが利用可能になってから実行してください。

スレッドの様子を見るには、デモアプリをQEMUで動かします。`native_sim`では、スタックの使用量に意味がないためです。どちらもポート4243を使うので、先に`native_sim`のデモを止めてください。

```sh
# 端末1: デモアプリをビルドしてQEMUで動かす(Ctrl+Aに続けてXで終了)
west build -b qemu_x86 -d ~/zri-qemu <リポジトリ>/target/app
west build -d ~/zri-qemu -t run

# 端末2: 各スレッドのCPUとスタックの使用量を表示する
python3 -m zri threads 127.0.0.1
```

表は1秒ごとに更新され、CPUを最も使ったスレッドが先頭に並びます。スタックの80%を超えて使ったスレッドには`STACK LOW`と表示されます。この値は`--stack-limit`で変えられます。自分のFWでは、`CONFIG_ZRI_THREADS=y`で有効にします。CPUを使い続けるスレッドがある場合は、`CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE=y`と`CONFIG_ZRI_AGENT_PRIORITY`でAgentの優先度も上げてください。上げないとAgentが動けず、何も表示されません。

Zephyr自身が集めているメトリクスを見るには、`metrics`を使います。どちらのデモでも使えます。ただし`native_sim`では、CPUの負荷は表示できず、ネットワークの件数は0のままです。

```sh
python3 -m zri metrics 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

ヒープとメモリスラブの使用量、CPUの負荷、ネットワーク統計、アプリやドライバーがZephyrの[統計モジュール](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/include/zephyr/stats/stats.h)に登録した値を表示します。`CHANGE`は1秒前との差です。`--elf`を付けると、ヒープとスラブが名前で表示されます。`native_sim`では、代わりに`zephyr.exe`を指定します。

自分のFWでは、`CONFIG_ZRI_METRICS=y`を設定し、Zephyrに集めさせたいものを有効にします。デモの[prj.conf](target/app/prj.conf)では、すべて有効にしています。FWが集めていない種類については、必要な設定名が表示されます。ネットワーク統計には、このツール自身の通信も含まれます。メトリクスの分は、毎秒約2キロバイトです。

周期処理のスレッドがなぜ遅れるのかを調べるには、FWの動きを記録します。どちらのデモでも使えます。

```sh
python3 -m zri trace 127.0.0.1 --save ~/trace --zephyr ~/zephyrproject/zephyr
python3 -m zri intervals ~/trace main --zephyr ~/zephyrproject/zephyr
```

`trace`は1秒間(`--ms`で変更可)記録し、フォルダに保存します。その中の`trace.json`を[ui.perfetto.dev](https://ui.perfetto.dev)で開くと、すべてのスレッドと割り込みの動きを時系列で見られます。`intervals`は、スレッドが動き始める間隔の最小、平均、最大と、最も長い間隔で待たされていた間に何が動いていたかを表示します。デモの`main`スレッドは、100 msごとに動きます。

自分のFWでは、`CONFIG_TRACING=y`、`CONFIG_TRACING_CTF=y`、`CONFIG_TRACING_SYNC=y`、`CONFIG_ZRI_TRACE=y`を設定します。`--zephyr`には、FWのビルドに使った版のZephyrを指定してください。記録は終わるまでRAMに置くので、記録できる長さは`CONFIG_ZRI_TRACE_BUFFER_SIZE`で決まります。すぐに満杯になる場合は、`CONFIG_TRACING_SYSCALL=n`などで不要なイベントを減らしてください。UARTに出すログは、1文字ごとにこのイベントを2件生みます。記録中は、各スレッドがスタックを余分に使います(QEMUでは最大172バイト)。余裕があるかを`threads`で確かめてください。

Targetの様子をブラウザーで見るには、`serve`を使います。[Releases](https://github.com/sa-kei728/zephyr-runtime-inspector/releases)のzipには画面が入っていて、Pythonだけで動きます。リポジトリをcloneして使う場合は、Node.js 22以降で一度だけ画面をビルドしてください。手順は[web/README.md](web/README.md)(英語)にあります。

```sh
python3 -m zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

表示されたアドレス`http://127.0.0.1:8243/`をブラウザーで開きます。画面は1秒ごとに更新されます。CPUの負荷、メモリ、統計、スレッドと、それぞれの値の直近10分の推移を見られます。起動結果の保存、動作中のFWとの比較、トレースの記録もできます。この10分の推移は、ページを再読み込みすると消えます。画面をいくつ開いても、`serve`がTargetにつなぐ接続は1本だけです。Targetが再起動すると、自動でつなぎ直します。

`serve`は、後から見返せるように、メトリクスとスレッドの状態をファイルにも保存します。Historyの画面で、Targetの起動ごとの記録と、データが途切れた期間を見られます。ファイルは`~/.local/share/zri/history.sqlite`、Windowsでは`%LOCALAPPDATA%\zri\history.sqlite`です。1 GB(デモなら約30日分)まで増え、その後は古いものから消えます。場所は`--history`、上限は`--history-limit`で変えられ、`--no-history`で止められます。

自分のプログラムからも、同じデータをJSONで受け取れます。画面をビルドしていなくても使えます。

```sh
curl http://127.0.0.1:8243/api/metrics
```

`/api/target`、`/api/boot`、`/api/threads`、`/api/metrics`が、最新のデータを返します。2つの起動結果の比較やトレースの記録を含むすべての要求は、[F08の仕様](docs/features/F08-backend.md)にあります。保存した記録は`/api/history`が返します([F10の仕様](docs/features/F10-history.md))。`serve`には、同じPCからしかつなげません。Targetは一度に1つのHostしか扱わないので、ほかのコマンドを使う前に`serve`を止めてください。

`python3 -m zri watch 127.0.0.1`を実行すると、1秒ごとにメッセージが表示され、接続を確認できます。接続するコマンドはどれも、Targetから10秒間何も届かないと終了します。この長さは`--timeout`で変えられます。

接続に認証と暗号化はありません。ポートに届く相手は、誰でもデータを読み、記録を始められます。Agentは、開発用のビルドでだけ有効にし、信頼できるネットワークで使ってください。

`python3 -m zri`のコマンドは、Python 3.12以降を入れたWindowsでも動きます。Pythonの入れ方に応じて、`py -m zri`か`python -m zri`で起動してください。FWのビルドには、LinuxかWSL2が必要です。

`zephyr.exe`は、名前は`.exe`ですがLinuxの実行ファイル(ELF形式)です。Zephyrは`native_sim`のビルド結果にこの名前を付けます。同じ場所にできる`zephyr.elf`は途中で作られるファイルで、実行できません。

## 開発

確認用のスクリプトには、Python 3.12以降が必要です。追加のパッケージはいりません。デモアプリを動かすテストには上記のZephyr環境も必要で、ない場合はスキップされます。

```sh
python3 scripts/check_docs.py          # 要求、機能、テスト、リンクの整合を確認
python3 -m unittest discover tests     # テスト
```

ダッシュボードの検査は別にあり、Node.jsが必要です。[web/README.md](web/README.md)(英語)を参照してください。

GitHub Actionsでも、プルリクエストごとと`main`の更新時に、すべてを実行します。Zephyrがいらないテストは、Windowsでも実行します。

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
