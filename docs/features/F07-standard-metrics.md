# F07: Zephyr標準のメトリクス

| 項目 | 内容 |
|---|---|
| 状態 | 未着手 |
| 対応する要求 | REQ-015, REQ-016, REQ-017 |
| テスト | - |

## 目的

Zephyrが標準で集めているメトリクスを、ほかの計測結果と同じ接続で確認できるようにします。計測は作り直さず、Zephyrの公開APIを読んで送るだけにします([D-030](../decisions.md))。

以下は実装前の案です。最初に試作で確かめ、違っていれば直します。

## 仕様

### 対象

| 種類(`source`) | 分かること | 使う公開API | FWに必要な設定 |
|---|---|---|---|
| `heap` | ヒープごとの使用量、空き、最大使用量 | `sys_heap_array_get`、`sys_heap_runtime_stats_get` | `CONFIG_SYS_HEAP_RUNTIME_STATS`、`CONFIG_SYS_HEAP_ARRAY_SIZE`を1以上 |
| `slab` | メモリスラブごとの使用量、空き、最大使用量 | `k_obj_type_walk_unlocked`、`k_mem_slab_runtime_stats_get` | `CONFIG_OBJ_CORE_MEM_SLAB`。最大使用量には`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION` |
| `cpu` | CPUごとの負荷 | `k_thread_runtime_stats_cpu_get` | `CONFIG_SCHED_THREAD_USAGE_ALL` |
| `stats` | アプリやドライバーがSTATSに登録した値 | `stats_group_walk`、`stats_walk` | `CONFIG_STATS`。値の名前には`CONFIG_STATS_NAMES` |
| `net` | インターフェースごとの送受信量、エラー、IP、ICMP、TCP、UDPの件数 | `net_mgmt(NET_REQUEST_STATS_GET_ALL)` | `CONFIG_NET_STATISTICS_USER_API`、`CONFIG_NET_STATISTICS_PER_INTERFACE` |

### Target

- `CONFIG_ZRI_METRICS`で有効にする。その下に種類ごとの設定を置き、上の設定がそろっている種類だけを選べるようにする。Zephyr側の設定は、利用者が選ぶ。
- 読んだ値をそのまま送る。差分、割合、単位の変換はHostで行う。
- 値を0に戻すAPIは呼ばない。アプリも同じ値を使っている可能性があるため。
- Hostが接続している間だけ読む。
- 件数の上限を設け、超えた分は件数だけを数える。

### メッセージ

`proto`を6に上げる。Agentは、`threads`と同じ時期に、その後に続けて次を送る。`CONFIG_ZRI_METRICS`が無効なら送らない。

```json
{"type": "metrics", "sources": ["heap", "cpu", "stats"], "records": 3, "lost": 0}
{"type": "metric", "source": "heap", "id": 1218700, "name": null, "values": {"free": 3816, "allocated": 200, "max": 512}}
{"type": "metric", "source": "cpu", "id": 0, "name": null, "values": {"total": 200944347, "busy": 623925}}
{"type": "metric", "source": "stats", "id": 1220044, "name": "sensor", "values": {"reads": 42, "errors": 0}}
```

- `sources`は、FWで有効な種類。ここにない種類は「取得していない」、あるのに`metric`がない種類は「対象が1つもない」と区別する(REQ-017)。
- 測っていない値は`null`にする。たとえば、`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION`が無効なときのスラブの最大使用量は、ZephyrのAPIでは0になるが、`null`として送る。
- 1件に入れる値の数に上限を設け、超える分は同じ`source`と`id`の`metric`に分ける。
- 名前に使えない文字の扱いは、`thread`([F04](F04-thread-monitor.md))と同じ。

### Host

- `python3 -m zri metrics アドレス [--count N] [--elf ファイル]`で、種類ごとの表を表示する。
- ヒープとスラブには名前がない。`--elf`があれば、アドレスから変数名を調べて表示する。なければアドレスを表示する。
- CPUの負荷は、F04と同じく、続けて受け取った2回の差から求める。
- STATSとネットワークの値には、前回からの増分も表示する。STATSには増え続ける値とそうでない値があり、Zephyrは区別の情報を持たないので、1秒あたりの速さには直さない。
- 取得していない種類には、有効にするための設定名を表示する。

## 分かっていること(Zephyr v4.5.1のソースで確認)

- 5種類とも公開APIで読める。ビルドと実行はまだ確かめていない。
- `sys_heap_array_get`で分かるのは、初期化された順に`CONFIG_SYS_HEAP_ARRAY_SIZE`個までのヒープ。既定の0では1つも分からない。超えたヒープの件数を知るAPIはない。
- `sys_heap_runtime_stats_get`はロックを取らない。読んでいる間にメモリの確保や解放があると、3つの値がそろわないことがある。
- 起動後に作ったスラブは、`CONFIG_OBJ_CORE_MAX_DYNAMIC_OBJECTS`(既定は128)まで登録される。ほかの種類のオブジェクトも同じ枠を使う。
- `stats_group_walk`は、登録の一覧をロックせずにたどる。一覧から外すAPIはない。
- STATSには、I2C、SPI、CAN、SMBus、電源管理などの標準の統計も登録される。どれも、対応する設定を有効にしたときだけ。
- ネットワーク統計には、Agent自身の通信も含まれる。

## 受け入れ条件

| 番号 | 条件 |
|---|---|
| F07-1 | テスト用アプリがヒープとスラブから決まった量を確保すると、使用量の表示が同じだけ増え、解放後も最大使用量が残る |
| F07-2 | CPUを使い続けるスレッドを入れると、CPUの負荷が入れないときより高く表示される |
| F07-3 | テスト用アプリがSTATSに登録した値が、名前と正しい値で表示される。Hostの変更はいらない |
| F07-4 | テスト用アプリが決まった量のデータを送ると、ネットワーク統計がその量以上に増える |
| F07-5 | 無効にした種類は、0ではなく「取得していない」と表示され、必要な設定名が分かる |
| F07-6 | `--elf`を付けると、ヒープとスラブの変数名が表示される |
| F07-7 | `CONFIG_ZRI_METRICS`を無効にすると、FWに組み込まれない |

F07-2は`qemu_x86`で確かめます。`native_sim`では、コードを実行しても時間が進まないためです。ほかは`native_sim`と`qemu_x86`で確かめます。

## 未決事項

- すべて有効にしたときのROM、RAM、送信量の増加。F07でサイズと送信量を測り、CPUの負荷は実機で測る(F06)。
- 件数と、1件に入れる値の数の上限。試作で測ってから決める。
- 起動後に作られ、後で消えるヒープとスラブを、安全に読めるか。
- 電源管理の統計はSTATSとして読める見込み。ネットワークバッファ、割り込みスタックは最初の対象に含めない。
