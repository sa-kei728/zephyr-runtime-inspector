# Host側

[English](../host.md) | [READMEに戻る](../../README.ja.md)

FWの様子を見るPCの側で行うことをまとめています。FWにはAgentが必要です。[Board側](board.md)を参照してください。

以下のコマンドは、QEMUのデモ(アドレスは`127.0.0.1`)を見る場合の例です。ボードを見る場合は、コンソールに表示されるアドレスに変えてください。

## 用意する

Python 3.12以降が必要です。追加のパッケージはいりません。入れ方は2つあります。

- **リリースを使う。** [Releases](https://github.com/sa-kei728/zephyr-runtime-inspector/releases)からzipをダウンロードして展開します。ダッシュボードの画面も入っています。コマンドは、展開したフォルダーで実行します。
- **リポジトリをcloneする。** コマンドは、`host`フォルダーで実行します。ダッシュボードを使うには、Node.js 22以降で一度だけ画面をビルドします。手順は[web/README.md](../../web/README.md)(英語)にあります。

FWとHostは、同じ版を使ってください。FWは、`v0.2.0`のようなリリースのタグか、同じcloneからビルドします。

Windowsでは、Pythonの入れ方に応じて、`py -m zri`か`python -m zri`で起動してください。

## ダッシュボード

```sh
python3 -m zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

表示されたアドレス`http://127.0.0.1:8243/`をブラウザーで開きます。画面は1秒ごとに更新されます。

アドレスを付けずに`serve`を起動し、画面で入力することもできます。履歴と、保存した起動結果の比較は、Targetがなくても使えます。別のTargetを見るには、どの画面でも、上にある**Change target**を選びます。

- 開いているすべての画面がそのTargetに変わり、前のTargetの値は消えます。メトリクスとスレッドの状態は[履歴](#履歴)に残ります。必要なトレースと起動結果は、先に保存してください。
- `--elf`は変わりません。別のビルドのFWなら、名前の代わりにアドレスが表示されます。そのときは、そのFWのファイルを付けて`serve`を起動し直してください。

| オプション | 用途 |
|---|---|
| `--elf` | 関数、ヒープ、スラブを名前で表示する。Targetで動いているFWをビルドしたときの`zephyr.elf`を指定する。`native_sim`では`zephyr.exe`を指定する。別のビルドのファイルなら、誤った名前の代わりにアドレスを表示する |
| `--zephyr` | トレースの記録に必要。FWのビルドに使った版の、Zephyrのソースを指定する。既定は`ZEPHYR_BASE` |
| `--http-port` | 画面のポートを変える |

| 画面 | 見られるもの |
|---|---|
| Overview | CPUの負荷、使用率の高いメモリ、CPUをよく使うスレッド |
| Metrics | Zephyr自身が集めている値。ヒープ、メモリスラブ、CPUの負荷、統計、ネットワーク |
| Threads | 各スレッドのCPU使用率、優先度、スタックの使用量 |
| History | メトリクスとスレッドの状態の推移。Targetの以前の起動の分も見られる |
| Boot | 初期化処理ごとの時間と、保存した起動結果より遅くなったもの |
| Trace | スレッドと割り込みの動きを記録する |

![Threads画面。各スレッドのCPU使用率、優先度、スタックの使用量](../images/dashboard-threads.png)

![Boot画面。初期化処理ごとの時間が、かかった順に並ぶ](../images/dashboard-boot.png)

- Overview、Metrics、Threadsの画面の推移は、直近の10分です。ページを再読み込みすると消えますが、History画面には残ります。
- 画面をいくつ開いても、`serve`がTargetにつなぐ接続は1本だけです。Targetが再起動すると、自動でつなぎ直します。
- 画面を開けるのは、同じPCからだけです。

### 履歴

`serve`は、後から見返せるように、メトリクスとスレッドの状態をファイルに保存します。History画面で、Targetの起動ごとの記録と、データが途切れた期間を見られます。

![History画面。Targetの起動ごとの記録と、1つの値の推移](../images/dashboard-history.png)

ファイルは`~/.local/share/zri/history.sqlite`、Windowsでは`%LOCALAPPDATA%\zri\history.sqlite`です。1 GB(デモなら約30日分)まで増え、その後は古いものから消えます。場所は`--history`、上限は`--history-limit`で変えられ、`--no-history`で止められます。

## コマンド

ブラウザーを使わずに、端末で1つずつ見ることもできます。Targetは一度に1つのHostしか扱わないので、先に`serve`を止めてください。以下の表示例は、QEMUのデモのものです。**実機の性能を表しません。**

| コマンド | 内容 |
|---|---|
| [`boot`](#起動時間) | 起動の各処理にかかった時間を表示する |
| [`compare`](#遅くなった処理) | 保存した2つの起動結果を比べ、遅くなったものを表示する |
| [`threads`](#スレッド) | 各スレッドのCPUとスタックの使用量を表示する |
| [`metrics`](#メトリクス) | Zephyr自身が集めている値を表示する |
| [`trace`、`intervals`](#スレッドが遅れる原因) | スレッドの動きを記録し、遅れた原因を表示する |
| `watch` | 1秒ごとにメッセージを表示し、接続を確認する |

コマンドの後に`--help`を付けると、オプションの一覧が表示されます。接続するコマンドはどれも、Targetから10秒間何も届かないと終了します。この長さは`--timeout`で変えられます。

### 起動時間

```sh
python3 -m zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --by-time
```

```text
firmware 0.1.0 on qemu_x86
  #  LEVEL                   TIME  FUNCTION
 14  APPLICATION        10.364 ms  tracing_init
 12  POST_KERNEL         2.645 ms  net_init
 11  POST_KERNEL         1.093 ms  e1000_probe (eth0)
 ...
  1  PRE_KERNEL_1  not measurable  statics_init
 ...
main(): 16.261 ms
ready:  16.383 ms
Counted from the start of step 9 (enable_logger), not from power-on.
```

`--by-time`を付けなければ、動いた順に並びます。時刻を信頼できない段階で動いた処理は、時間の代わりに`not measurable`(計測不可)と表示されます。

### 遅くなった処理

それぞれのFWの起動結果を保存し、2つのファイルを比べます。

```sh
# 前のFWを動かした状態で
python3 -m zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/old.json
# ビルドし直して、新しいFWを動かした後
python3 -m zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/new.json
python3 -m zri compare ~/old.json ~/new.json
```

遅くなった量の大きい順に表示されます。増加が10%と1 msの両方を超えた時間があれば、`compare`は終了コード3で終わるので、CIを失敗させられます。許容範囲は`--limit-percent`と`--limit-ms`で変えられます。

前のFWでは`zri_app_ready()`が呼ばれ、新しいFWでは保存した時点でまだ呼ばれていない場合も、終了コードは3です。`boot --save`は、アプリが利用可能になってから実行してください。

### スレッド

```sh
python3 -m zri threads 127.0.0.1
```

```text
firmware 0.1.0 on qemu_x86
    CPU  PRIORITY        STACK USED  STACK SIZE  NAME
  99.4%        15       272 (53.1%)         512  idle
   0.4%        14      1492 (72.9%)        2048  zri_agent
   0.1%        -1       988 (65.9%)        1500  rx_q[0]
   0.0%         0       524 (51.2%)        1024  main
 ...
```

表は1秒ごとに更新され、CPUを最も使ったスレッドが先頭に並びます。スタックの80%を超えて使ったスレッドには`STACK LOW`と表示されます。この値は`--stack-limit`で変えられます。

### メトリクス

```sh
python3 -m zri metrics 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

```text
            CPU LOAD  CPU
                0.5%  0

     SLAB BYTES USED          FREE       MOST USED  NAME
        1352 (33.3%)          2704            1352  tcp_conns_slab
 ...
               STATS        CHANGE  NAME
                  92           +10  demo: wakeups

             NETWORK        CHANGE  NAME
               34770         +3888  eth0: bytes_sent
 ...
```

`CHANGE`は1秒前との差です。FWが集めていない種類については、必要な設定名が表示されます。ネットワーク統計には、このツール自身の通信も含まれます。メトリクスの分は、毎秒約2キロバイトです。

### スレッドが遅れる原因

```sh
python3 -m zri trace 127.0.0.1 --save ~/trace --zephyr ~/zephyrproject/zephyr
python3 -m zri intervals ~/trace main --zephyr ~/zephyrproject/zephyr
```

```text
main: started 10 times in 1025.848 ms
Interval: shortest 101.994 ms, average 102.098 ms, longest 102.251 ms
The longest ended at 791.107 ms. The thread was ready at 791.048 ms, and waited 0.059 ms for the CPU while these ran:
     0.041 ms  interrupts
     0.009 ms  idle
```

`trace`は1秒間(`--ms`で変更可)記録し、フォルダーに保存します。その中の`trace.json`を[ui.perfetto.dev](https://ui.perfetto.dev)で開くと、すべてのスレッドと割り込みの動きを時系列で見られます。`intervals`は、スレッドが動き始める間隔と、最も長い間隔で待たされていた間に何が動いていたかを表示します。デモの`main`スレッドは、100 msごとに動きます。

記録が途中で切れる場合は、[Board側](board.md#トレースが途中で切れる場合)を参照してください。

## 自分のプログラムから使う

`serve`の実行中は、自分のプログラムからも、同じデータをJSONで受け取れます。画面がなくても使えます。

```sh
curl http://127.0.0.1:8243/api/metrics
```

`/api/target`、`/api/boot`、`/api/threads`、`/api/metrics`が、最新のデータを返します。接続先の変更、2つの起動結果の比較、トレースの記録を含むすべての要求は、[F08の仕様](../features/F08-backend.md)にあります。保存した記録は`/api/history`が返します([F10の仕様](../features/F10-history.md))。

## 何も表示されないとき

| 症状 | 確かめること |
|---|---|
| 接続を拒否される、応答がない、名前に合うアドレスがない | メッセージに、確かめることが出る。指定するアドレスは[Board側](board.md#ネットワークにつなぐ)にある |
| Targetから10秒間何も届かない | ほかのコマンドや`serve`が使っていないか。Targetは一度に1つのHostしか扱わない。または、[CPUを使い続けるスレッド](board.md#cpuを使い続けるスレッドがある場合)がないか |
| Targetのプロトコルが違うと表示される | FWとHostの版が違う。[同じ版を使う](#用意する) |
| 名前の代わりにアドレスが出て、ELFファイルの警告が出る | 動作中のFWと別のビルドのファイルを使っている。ビルドし直したら、新しいFWを書き込むか起動し、そのファイルを`--elf`に指定する |
| FWがその内容を報告しないと表示される | メッセージに必要な設定名が出る。[報告する内容を選ぶ](board.md#報告する内容を選ぶ)を参照 |
| この版に画面がないと表示される | cloneを使っている。画面をビルドするか、リリースを使う |
