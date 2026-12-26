# F07: Zephyr標準のメトリクス

| 項目 | 内容 |
|---|---|
| 状態 | 完了 |
| 対応する要求 | REQ-003, REQ-015, REQ-016, REQ-017 |
| テスト | `tests/test_f07_host.py`, `tests/test_f07_target.py` |

## 目的

Zephyrが標準で集めているメトリクスを、ほかの計測結果と同じ接続で確認できるようにします。計測は作り直さず、Zephyrの公開APIを読んで送るだけにします([D-030](../decisions.md))。

## 仕様

### 対象

| 種類(`source`) | 分かること | 使う公開API | FWに必要な設定 |
|---|---|---|---|
| `heap` | ヒープごとの使用量、空き、最大使用量 | `sys_heap_array_get`、`sys_heap_runtime_stats_get` | `CONFIG_SYS_HEAP_RUNTIME_STATS`、`CONFIG_SYS_HEAP_ARRAY_SIZE`を1以上 |
| `slab` | メモリスラブごとの使用量、空き、最大使用量 | `k_obj_type_walk_locked`、`k_mem_slab_runtime_stats_get` | `CONFIG_OBJ_CORE`。最大使用量には`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION` |
| `cpu` | CPUごとの負荷 | `k_thread_runtime_stats_cpu_get` | `CONFIG_THREAD_RUNTIME_STATS`。`native_sim`では選べない |
| `stats` | アプリやドライバーがSTATSに登録した値 | `stats_group_walk`、`stats_walk` | `CONFIG_STATS`。値の名前には`CONFIG_STATS_NAMES` |
| `net` | インターフェースごとの送受信量、エラー、IP、ICMP、TCP、UDPの件数 | `net_mgmt(NET_REQUEST_STATS_GET_ALL)` | `CONFIG_NET_STATISTICS_USER_API`、`CONFIG_NET_STATISTICS_PER_INTERFACE` |

### Target

- `CONFIG_ZRI_METRICS`で有効にする。その下に種類ごとの設定を置き、上の設定がそろっている種類だけを選べるようにする。Zephyr側の設定は、利用者が選ぶ。
- `cpu`は`native_sim`では選べない。コードを実行しても時間が進まず、いつも0%になるため。
- 読んだ値をそのまま送る。差分、割合、単位の変換はHostで行う。
- 値を0に戻すAPIは呼ばない。アプリも同じ値を使っている可能性があるため。
- Hostが接続している間だけ読む。
- スラブの値は、一覧をたどり終えてから送る。通信を待つ間に、後から作られたスラブが消えることがあるため。
- スラブの件数の上限は`CONFIG_ZRI_METRICS_SLABS_MAX`(既定は32)。超えた分は件数だけを数える。ほかの種類には上限を設けない。
- 1行をためずに、256バイト以下に分けて送る。Agentのスタックを増やさないため。

### メッセージ

`proto`を6に上げる。Agentは、`threads`と同じ時期に、その後に続けて次を送る。`CONFIG_ZRI_METRICS`が無効なら送らない。

```json
{"type": "metrics", "sources": ["heap", "cpu", "stats"], "records": 3, "lost": 0, "heaps_full": false}
{"type": "metric", "source": "heap", "id": 1218700, "name": null, "values": {"free": 3816, "allocated": 200, "max": 512}}
{"type": "metric", "source": "cpu", "id": 0, "name": null, "values": {"total": 200944347, "busy": 623925}}
{"type": "metric", "source": "stats", "id": 1220044, "name": "sensor", "values": {"reads": 42, "errors": 0}}
```

- `sources`は、FWで有効な種類。ここにない種類は「取得していない」、あるのに`metric`がない種類は「対象が1つもない」と区別する(REQ-017)。
- `lost`は、上限を超えたスラブの件数。
- `heaps_full`は、ヒープの一覧が`CONFIG_SYS_HEAP_ARRAY_SIZE`個まで埋まっていること。ほかにもヒープがあるかもしれないが、Zephyrからは分からない。`heap`が無効なら`false`。
- 測っていない値は`null`にする。たとえば、`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION`が無効なときのスラブの最大使用量は、ZephyrのAPIでは0になるが、`null`として送る。
- 1件に入れる値は16個まで。超える分は、同じ`source`と`id`の`metric`に分ける。Hostは1つにまとめて表示する。
- 名前は64文字までに切り詰める。使えない文字の扱いは、`thread`([F04](F04-thread-monitor.md))と同じ。

### Host

- `python3 -m zri metrics アドレス [--count N] [--elf ファイル]`で、種類ごとの表を表示する。
- ヒープとスラブには名前がない。`--elf`があれば、アドレスから変数名を調べて表示する。ないとき、または動作中のFWと別のビルドのファイルのとき([F11](F11-target-choice.md))は、アドレスを表示する。変数(ELFの`OBJECT`)だけを使い、設定値などの絶対値のシンボルは除く。
- `lost`があれば件数と`CONFIG_ZRI_METRICS_SLABS_MAX`を、`heaps_full`なら`CONFIG_SYS_HEAP_ARRAY_SIZE`を上げるとよいことを表示する。
- CPUの負荷は、F04と同じく、続けて受け取った2回の差から求める。
- 使用量の%は、使用量と空きの合計に対する割合。
- STATSとネットワークの値には、前回からの増分も表示する。STATSには増え続ける値とそうでない値があり、Zephyrは区別の情報を持たないので、1秒あたりの速さには直さない。
- ネットワークの値は種類が多く、ほとんどが0なので、0でない値だけを表示し、残りは件数を示す。
- FWがメトリクスを送らない場合は、`CONFIG_ZRI_METRICS=y`を示すエラーで終了する。
- 取得していない種類には、有効にするための設定名を表示する。

## 分かっていること(Zephyr v4.5.1のソースで確認)

- 5種類とも公開APIで読める。
- ヒープの使用量には管理領域が含まれる。`k_heap_alloc`で200バイトを確保すると204バイト、`k_malloc`で100バイトを確保すると108バイト増えた。
- CPUの負荷は、`qemu_x86`で、CPUを使い続けるスレッドを入れる前が約1%、入れた後が100%になった。`native_sim`では、試作で読むと0%のままだった。
- `native_sim`のデモはLinuxのソケットを使うので、ネットワーク統計は0のまま。Zephyr自身のTCP/IPを使う`qemu_x86`では値が出る。
- `malloc`のヒープも、Zephyrの共通実装を使うビルドなら、`z_malloc_heap`として見える。
- 1回に送る量は、5種類の13件で約2.0キロバイト。1秒ごとの既定では、毎秒約2キロバイトになる。
- `target/app`を実機(FRDM-MCXN947)向けにビルドすると、Zephyr側の設定と合わせて、ROMが7,448バイト、RAMが3,704バイト増えた([F06](F06-hardware.md))。
- Agentのスタックは、`threads`と5種類を合わせて、`qemu_x86`で最大1,516バイト、`qemu_cortex_m3`で1,212バイトを使った。既定の2,048バイトで足りる。
- STATSの値の個数は、Zephyrが構造体の大きさから計算する。末尾にすき間ができる場合、すき間も値として数えられる。64ビットのビルドで32ビットの値が1個だけのグループでは、存在しない`s1`が表示された。Zephyrの数え方なので直さない。
- STATSの値の大きさ(16、32、64ビット)を知るには、`stats_hdr`の`s_size`を読む必要がある。文書では内部用だが、Zephyr付属のShellとMCUmgrも同じように読んでいる。
- `k_obj_type_walk_locked`は、後から作られたオブジェクトのメモリーが解放済みかを確かめてから渡す。
- `sys_heap_array_get`で分かるのは、初期化された順に`CONFIG_SYS_HEAP_ARRAY_SIZE`個までのヒープ。既定の0では1つも分からない。超えたヒープの件数を知るAPIはない。
- `sys_heap_runtime_stats_get`はロックを取らない。読んでいる間にメモリの確保や解放があると、3つの値がそろわないことがある。
- 起動後に作ったスラブは、`CONFIG_OBJ_CORE_MAX_DYNAMIC_OBJECTS`(既定は128)まで登録される。ほかの種類のオブジェクトも同じ枠を使う。
- `stats_group_walk`は、登録の一覧をロックせずにたどる。一覧から外すAPIはない。
- STATSには、I2C、SPI、CAN、SMBus、電源管理などの標準の統計も登録される。どれも、対応する設定を有効にしたときだけ。
- ネットワーク統計には、Agent自身の通信も含まれる。

## 受け入れ条件

| 番号 | 条件 | 要求 |
|---|---|---|
| F07-1 | テスト用アプリがヒープとスラブから決まった量を確保すると、使用量の表示がその量だけ増え(ヒープは管理領域の分だけ多い)、解放すると戻り、最大使用量は残る | REQ-015 |
| F07-2 | CPUを使い続けるスレッドを入れると、CPUの負荷が入れないときより高く表示される | REQ-015 |
| F07-3 | テスト用アプリがSTATSに登録した値が、名前と正しい値で表示される。Hostの変更はいらない | REQ-016 |
| F07-4 | テスト用アプリが決まった量のデータを送ると、ネットワーク統計がその量以上に増える | REQ-015 |
| F07-5 | 無効にした種類は、0ではなく「取得していない」と表示され、必要な設定名が分かる | REQ-017 |
| F07-6 | `--elf`を付けると、ヒープとスラブの変数名が表示される | REQ-015 |
| F07-7 | `CONFIG_ZRI_METRICS`を無効にすると、FWに組み込まれない | REQ-003 |
| F07-8 | 上限を超えたスラブの件数と、ヒープの一覧が埋まっていることが表示される | REQ-015 |

F07-2とF07-4は`qemu_x86`で確かめます。`native_sim`では、コードを実行しても時間が進まず、通信もLinuxのソケットを使うためです。ほかは`native_sim`と`qemu_x86`で確かめます。

## 未決事項

- CPUへの負荷は実機で測る(F06)。
- 起動後に作られ、後で消えるヒープ。一覧から外すAPIがないので、消えた後も読んでしまう。そのようなアプリでは`heap`を無効にする必要がある。
- STATSの1つのグループに同じ名前の値が2つあると、後の値だけが表示される。名前が64文字を超え、先頭が同じ場合も同じ。
- 値を読んでいる間に消えるスラブ。確かめてから読むまでの短い間に消えることは、防げない。
- 電源管理の統計はSTATSとして読める見込み。ネットワークバッファ、割り込みスタックは最初の対象に含めない。
