# F01: native_simとTCP接続の土台

| 項目 | 内容 |
|---|---|
| 状態 | 完了 |
| 対応する要求 | REQ-001, REQ-002, REQ-003, REQ-032, REQ-033 |
| テスト | `tests/test_f01_host.py`, `tests/test_f01_target.py` |

## 目的

native_simで動くZephyrアプリとHostをTCPでつなぎ、後の機能が使う土台を作ります。

## 仕様

- Targetは、ビルド設定で指定したポート(既定は4243)で接続を待つ。同時に処理する接続は1つで、次の接続は順番が来るまで待たせる。
- メッセージは1行に1つのJSON(UTF-8、改行区切り)とする。中身を目で確認でき、土台の検証に向くため。トレースの中身だけは、CTFのバイナリのまま続けて送る([F05](F05-scheduling.md))。
- 接続直後に、Targetが次の`hello`を送る。

  ```json
  {"type": "hello", "proto": 7, "fw": "0.1.0", "board": "native_sim", "zephyr": "4.5.1", "trace_buffer": null, "build": "24f544cc8e0c8f11fec2f0be214f471bcadd6535"}
  ```

- 続けて、一定間隔で`beat`を送る。`seq`は接続ごとに1から始まり、1ずつ増える。間隔は前の`beat`を送ってから数えるので、設定値より少し長くなる。

  ```json
  {"type": "beat", "seq": 1, "uptime_ms": 1000}
  ```

- `fw`には、アプリの`VERSION`ファイルの値を使う。`zephyr`は、ビルドに使ったZephyrの版(F03で追加し、`proto`を3に上げた)。`trace_buffer`は[F05](F05-scheduling.md)で加えた。`build`は、リンカーが付けるビルドID(20バイトを16進数にしたもの)で、[F11](F11-target-choice.md)で加えた。`proto`の現在の値は7で、同じくF11で決めた。
- Hostは`python3 -m zri watch アドレス`で起動する(F02でコマンドを分け、`proto`を2に上げた)。`proto`が未対応の値なら、その旨を表示して終了する。形式の正しくないメッセージもエラーにする。
- Hostは、10秒たっても接続できないとき、または接続した後に10秒間何も届かないとき、理由と、次に確かめること([F11](F11-target-choice.md#接続できない理由の案内))を表示して1で終了する。長さは`--timeout`で変えられる([D-022](../decisions.md))。`beat`の間隔が10秒以上のFWでは、間隔より長くする必要がある。
- Targetがほかの接続を処理している間、待たされているHostには何も届かない。そのため、このHostも同じ時間で終了する。
- 認証と暗号化は行わない。ポートに届く相手は、誰でもデータを読み、記録を始められる。開発用のビルドを、信頼できるネットワークで使う([D-023](../decisions.md))。
- HostはLinuxとWindowsで動く。WindowsでのCtrl+Cは、Pythonに処理させず、すぐに終了させる([D-025](../decisions.md))。
- 出力先の文字コードで表せない文字は、`\xe9`のような形で表示する。
- 切断されたら、Targetは次の接続を待つ。前の接続の後始末が終わる前に次の接続が来ても、拒否せずに待たせる。
- TargetのAgentは`CONFIG_ZRI_AGENT`で無効にできる。
- Agentは`transport.h`の関数だけで通信する。別の通信方式は、この関数を実装したファイルに差し替えて使う。

### メッセージの一覧

`proto` 7で使うすべてのメッセージ。1つの接続の中で、上から順に届く。

| 種類 | 向き | いつ | 続くもの | 送らない場合 | 決めた文書 |
|---|---|---|---|---|---|
| `hello` | Target → Host | 接続の直後に1回 | - | - | この文書 |
| `boot` | Target → Host | `hello`の直後に1回 | `init`が`records`件 | `CONFIG_ZRI_BOOT`が無効 | [F02](F02-boot-time.md) |
| `threads` | Target → Host | 最初の`beat`の前と、`beat`のたび | `thread`が`records`件 | `CONFIG_ZRI_THREADS`が無効 | [F04](F04-thread-monitor.md) |
| `metrics` | Target → Host | `threads`と同じ | `metric`が`records`件 | `CONFIG_ZRI_METRICS`が無効 | [F07](F07-standard-metrics.md) |
| `beat` | Target → Host | 一定の間隔 | - | トレースの記録中 | この文書 |
| `trace 時間` | Host → Target | Hostが記録を頼むとき | - | - | [F05](F05-scheduling.md) |
| `trace` | Target → Host | 記録が終わったとき | CTFのデータが`bytes`バイト | `CONFIG_ZRI_TRACE`が無効 | [F05](F05-scheduling.md) |

### Agentの状態

| 状態 | Hostがつなぐ | 記録の依頼が届く | 時間が来る | Hostが切れる |
|---|---|---|---|---|
| 接続待ち | `hello`から順に送り、依頼待ちへ | - | - | - |
| 送信中 | 待たせる | 送り終えてから読む | - | 接続待ちへ |
| 依頼待ち | 待たせる | 正しければ記録中へ。正しくなければ無視する | 間隔が過ぎたら`beat`などを送り、また依頼待ちへ | 接続待ちへ |
| 記録中 | 待たせる | 記録を続け、終わった後に次の記録をする | `trace`を送る。次の依頼があれば記録中へ、なければ`beat`などを送って依頼待ちへ | 記録をやめて接続待ちへ。次の依頼を受け取った後は、記録の時間が終わったときに気づく |

ポートで待ち受けられないときは、ログに理由を出してAgentだけが終わる。アプリは動き続ける。

## 受け入れ条件

| 番号 | 条件 | 要求 |
|---|---|---|
| F01-1 | Hostを起動すると`hello`を受信し、FWのバージョンとボード名を表示する | REQ-001 |
| F01-2 | `beat`を10回続けて受信し、`seq`に欠けがない | REQ-001 |
| F01-3 | Hostを終了して再び起動すると、もう一度接続できる | REQ-001 |
| F01-4 | `proto`が未対応なら、Hostがエラーを表示して0以外で終了する | REQ-033 |
| F01-5 | Agentを無効にしてビルドすると、Agentのシンボルが実行ファイルに含まれない | REQ-003 |
| F01-6 | Targetが黙ったまま、または接続に応答しないままなら、Hostが理由を表示して0以外で終了する | REQ-032 |
| F01-7 | `transport_tcp.c`だけをUARTで通信するファイルに差し替えてビルドしても、起動の記録、メトリクス、`beat`、トレースを、同じメッセージで受け取れる | REQ-002 |

## 作業手順

1. **環境を作る。** WSL2のUbuntu 24.04で実行する。[公式の導入手順(4.5系)](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html)に、版の指定を加えたもの。2026-12-25にこの手順の内容で環境を作り、手順2まで動くことを確認した。Zephyr本体とSDKで約22GBを使う。

   パッケージを入れる。パスワードの入力が必要なので、自分の端末で実行する。

   ```sh
   sudo apt update
   sudo apt install --no-install-recommends git cmake ninja-build gperf \
     ccache dfu-util device-tree-compiler wget python3-dev python3-venv python3-tk \
     xz-utils file make gcc gcc-multilib g++-multilib libsdl2-dev libmagic1
   ```

   Zephyr本体とSDKを`~/zephyrproject`に入れる。ダウンロード量が多く、時間がかかる。

   ```sh
   python3 -m venv ~/zephyrproject/.venv
   source ~/zephyrproject/.venv/bin/activate
   pip install west
   west init -m https://github.com/zephyrproject-rtos/zephyr --mr v4.5.1 ~/zephyrproject
   cd ~/zephyrproject
   west update
   west packages pip --install
   west zephyr-export
   cd zephyr
   west sdk install
   ```

   新しい端末を開くたびに、`source ~/zephyrproject/.venv/bin/activate`を実行する。
2. **公式サンプルで通信を確かめる。** `~/zephyrproject/zephyr`で実行する。

   ```sh
   west build -p -b native_sim samples/net/sockets/echo_server -- -DEXTRA_CONF_FILE=overlay-nsos.conf
   ./build/zephyr/zephyr.exe
   ```

   別の端末から`nc 127.0.0.1 4242`で接続し、入力した文字が返ることを確認する。32ビット版をビルドできない場合は、ボード名を`native_sim/native/64`に変える。

   **確認結果(2026-12-25):** 32ビット版で、送った文字が返ることを確認した。ただし、切断直後に待たず再接続すると、まれに拒否される(`Cannot accept more connections`)。このサンプルは同時接続数が1で、空きがないと接続を閉じるため。間隔を変えた50回の接続では、待ち時間なしの10回のうち1回で起き、10ミリ秒以上空けた40回では起きなかった。
3. **Zephyrの版を固定する。** v4.5.1に固定した([D-009](../decisions.md))。
4. **テストを先に書く。** 受け入れ条件F01-1からF01-5を`tests/`に書く。2026-12-25に完了。
5. **`target/`と`host/`を作り、テストを通す。** 2026-12-25に完了。

## 未決事項

- ケーブルが抜けたり、Hostの電源が落ちたりしたとき、Targetが次の接続を受け付けるまでの時間は確かめていない。実機を使うF06で確かめる。
- 動かして確かめたのは、`native_sim`(32ビット版)と、Zephyr自身のTCPスタックを使うQEMU(F04)だけ。実機ではF06で確かめる。
