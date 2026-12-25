# F01: native_simとTCP接続の土台

| 項目 | 内容 |
|---|---|
| 状態 | 未着手 |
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
- 切断されたら、Targetは次の接続を待つ。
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

1. **環境を作る。** WSL2のUbuntuで、[公式の導入手順(4.5系)](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html)に従う。ただし、取得する版を次のように指定する。

   ```sh
   west init -m https://github.com/zephyrproject-rtos/zephyr --mr v4.5.1 ~/zephyrproject
   ```

2. **公式サンプルで通信を確かめる。** `~/zephyrproject/zephyr`で実行する。

   ```sh
   west build -p -b native_sim samples/net/sockets/echo_server -- -DEXTRA_CONF_FILE=overlay-nsos.conf
   ./build/zephyr/zephyr.exe
   ```

   別の端末から`nc 127.0.0.1 4242`で接続し、入力した文字が返ることを確認する。32ビット版をビルドできない場合は、ボード名を`native_sim/native/64`に変える。
3. **Zephyrの版を固定する。** 1と2が動いたら、版を[決定記録](../decisions.md)に書く。
4. **テストを先に書く。** 受け入れ条件F01-1からF01-5を`tests/`に書く。
5. **`target/`と`host/`を作り、テストを通す。**

## 未決事項

- F02以降でデータ量が増えたときに、JSONのままで足りるか。足りなければバイナリ形式を検討し、`proto`を上げる。
