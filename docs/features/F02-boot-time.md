# F02: 起動時間の分析

| 項目 | 内容 |
|---|---|
| 状態 | 完了 |
| 対応する要求 | REQ-003, REQ-004, REQ-005, REQ-006, REQ-034 |
| テスト | `tests/test_f02_host.py`, `tests/test_f02_target.py` |

## 目的

起動に時間がかかっている初期化処理を見つけられるようにします。`main()`への到達だけでなく、アプリが利用可能になるまでを測ります。

## 仕様

### Target

- `CONFIG_ZRI_BOOT`で有効にする。通信を担うAgentとは独立した部品にする。
- 初期化処理の開始と終了、`main()`への到達をリンカーの`--wrap`で捉える([D-010](../decisions.md))。Zephyrのトレース機能(`CONFIG_TRACING_USER`または`CONFIG_TRACING_CTF`)を有効にしたビルドで動く。
- 時刻、処理、レベル、戻り値をRAMに記録する。件数の上限は`CONFIG_ZRI_BOOT_RECORDS`(既定は64)。超えた分は件数だけを数える。
- アプリは、利用可能になった時点で、スレッドから`zri_app_ready()`を1回呼ぶ。`CONFIG_ZRI_BOOT`が無効なら何もしない。
- 時刻を信頼できない処理には、時刻を付けずに送る([D-011](../decisions.md))。

### メッセージ

`proto`を2に上げる(現在の値は[F01](F01-connection.md)を参照)。Agentは`hello`の直後、`beat`の前に次を送る。`CONFIG_ZRI_BOOT`が無効なら送らない。

```json
{"type": "boot", "hz": 12000000, "records": 13, "lost": 0, "main": 339419, "ready": null}
{"type": "init", "level": "PRE_KERNEL_1", "fn": 8373, "dev": "uart@4000c000", "start": null, "end": null, "result": 0}
```

- `init`は、実行した順に`records`件続く。
- `start`、`end`、`main`、`ready`は`k_cycle_get_32()`の値。1秒あたりの数は`hz`。信頼できない場合や、まだ到達していない場合は`null`。
- `fn`は初期化関数のアドレス。`dev`はデバイス名で、デバイス以外の初期化では`null`。

### Host

- `python3 -m zri boot アドレス [--elf ファイル] [--by-time]`で表示する。結果の保存は[F03](F03-compare.md)で決めている。F01の表示は`python3 -m zri watch アドレス`に変える。
- 実行順に表示し、`--by-time`を付けると時間のかかった順に表示する。
- 関数の名前はELFファイルから求める。見つからないとき、または動作中のFWと別のビルドのファイルのとき([F11](F11-target-choice.md))は、アドレスを表示する。
- `main()`と利用可能になるまでの時間は、信頼できる最初の時刻から数える。どの処理から数えたかも表示する。

## 分かっていること(Zephyr v4.5.1で確認)

- `kernel/init.c`は、すべてのレベルの初期化処理の前後で`sys_trace_sys_init_enter()`と`sys_trace_sys_init_exit()`を呼ぶ。
- CTFトレースと同じビルドで両立できる。`native_sim`とQEMUのCortex-M3で確認した。
- `native_sim`では最初から時刻を取得できる。ほかの環境では、システムタイマーが`PRE_KERNEL_2`で動き始めるまで、`k_cycle_get_32()`は0を返す(QEMUのCortex-M3とx86で確認)。
- Cortex-MのSysTickタイマーは、割り込み禁止中に2周以上すると時間を数え損ねる。`PRE_KERNEL_2`までは割り込み禁止なので、値を信頼できない。QEMUのCortex-M3では、`POST_KERNEL`で2,246万サイクルかかる処理が、`PRE_KERNEL_2`では21万サイクルと記録された。
- ZephyrのDevicetreeで初期化を遅らせる設定にしたデバイスは、フックは呼ばれるが初期化は行われない。

## 受け入れ条件

| 番号 | 条件 | 要求 |
|---|---|---|
| F02-1 | 既知の時間だけ待つ初期化処理を入れると、その時間が結果に表れる | REQ-004 |
| F02-2 | 初期化処理の順番が`west build -t initlevels`の結果と一致する | REQ-004, REQ-006 |
| F02-3 | 失敗した初期化処理の戻り値が表示される | REQ-004 |
| F02-4 | `main()`への到達時刻と利用可能になった時刻が表示される | REQ-005 |
| F02-5 | バッファを小さくしてあふれさせると、失った件数が表示される | REQ-006 |
| F02-6 | 時刻を信頼できない処理は、時間の代わりに計測不可と表示される | REQ-034 |
| F02-7 | CTFトレースを有効にしたビルドでも、起動の記録を取得できる | REQ-004 |
| F02-8 | `CONFIG_ZRI_BOOT`を無効にすると、FWに組み込まれない | REQ-003 |

native_simでは通常の処理をしても時間が進まないため、F02-1では`k_busy_wait()`で時間を進めます。F02-6はQEMUのCortex-M3(SysTick)とx86(HPET)で確かめます。

## 未決事項

- `zri_app_ready()`を`POST_KERNEL`より前に呼ぶと、SysTickでは信頼できない時間が表示される。今はスレッドから呼ぶ決まりで避けている。
- 起動記録の送信を、実機では確かめていない。QEMUでは、Zephyr自身のTCPスタックで送れ、Agentのスタック(2,048バイト)も足りた([F04](F04-thread-monitor.md))。実機ではF06で確かめる。
- 計測不可の範囲をCPU内蔵のカウンター(DWTなど)で測るか。QEMUでは再現できないため、実機を使うF06で検討する。
- CPUの起動やブートローダーなど、`EARLY`より前の時間を扱うか。
- `k_cycle_get_32()`は32ビットで一周する。起動に一周分(480MHzで約9秒)以上かかる場合は、正しい時間を表示できない。
- SysTick以外にも、割り込み禁止中に時間を数え損ねるタイマーがないか。対象の実機(FRDM-MCXN947)はSysTickなので、別のタイマーを使うボードに対応するときに確かめる。
