# F01: native_simとTCP接続の土台

| 項目 | 内容 |
|---|---|
| 状態 | 作業中 |
| 対応する要求 | REQ-001, REQ-002, REQ-003 |
| テスト | なし |

## 目的

native_simで動くZephyrアプリとHostをTCPでつなぎ、後の機能が使う土台を作ります。

## 仕様(案)

- Targetは、ビルド設定で指定したポートで接続を待つ。同時に受け付ける接続は1つ。
- メッセージは1行に1つのJSON(UTF-8、改行区切り)とする。中身を目で確認でき、土台の検証に向くため。
- 接続直後に、Targetが次の`hello`を送る。

  ```json
  {"type": "hello", "proto": 1, "fw": "0.1.0", "board": "native_sim"}
  ```

- 続けて、一定間隔で`beat`を送る。`seq`は1ずつ増える。

  ```json
  {"type": "beat", "seq": 1, "uptime_ms": 1000}
  ```

- Hostは`proto`が未対応の値なら、その旨を表示して終了する。
- 切断されたら、Targetは次の接続を待つ。前の接続の後始末が終わる前に次の接続が来ても、拒否せずに待たせる。
- TargetのAgentは`CONFIG_`の設定1つで無効にできる。

## 受け入れ条件

| 番号 | 条件 |
|---|---|
| F01-1 | Hostを起動すると`hello`を受信し、FWのバージョンとボード名を表示する |
| F01-2 | `beat`を10回続けて受信し、`seq`に欠けがない |
| F01-3 | Hostを終了して再び起動すると、もう一度接続できる |
| F01-4 | `proto`が未対応なら、Hostがエラーを表示して0以外で終了する |
| F01-5 | Agentを無効にしてビルドすると、Agentのシンボルが実行ファイルに含まれない |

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
4. **テストを先に書く。** 受け入れ条件F01-1からF01-5を`tests/`に書く。
5. **`target/`と`host/`を作り、テストを通す。**

## 未決事項

- F02以降でデータ量が増えたときに、JSONのままで足りるか。足りなければバイナリ形式を検討し、`proto`を上げる。
