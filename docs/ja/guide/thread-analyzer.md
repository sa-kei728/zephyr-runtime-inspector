# Thread Analyzer

[English](../../guide/thread-analyzer.md) | [手引きに戻る](README.md)

Thread Analyzerは、Zephyrに付属する機能です。すべてのスレッドのスタック使用量とCPU使用率を、コンソールに表示します。アプリのコードを変更せずに使えます。

> Zephyr v4.5.1の公式文書に基づいています。2026-12-26にQEMUで実行して確かめました。実機では実行していません。

## 向いていること

- 各スレッドのスタックの大きさが適切か確かめる
- CPUを一番使っているスレッドを見つける

`native_sim`では使えません。QEMUか実機で使います。

## 試す

ワークスペースの`zephyr`フォルダで実行します。サンプルをビルドし、5秒ごとに結果を表示します。

```sh
west build -p -b qemu_x86 samples/synchronization -- \
  -DCONFIG_QEMU_ICOUNT=n -DCONFIG_THREAD_ANALYZER=y \
  -DCONFIG_THREAD_ANALYZER_USE_PRINTK=y -DCONFIG_THREAD_ANALYZER_AUTO=y \
  -DCONFIG_THREAD_ANALYZER_AUTO_INTERVAL=5
west build -t run
```

サンプル自身の出力も間に混ざります。QEMUを終了するには、`Ctrl+A`に続けて`X`を押します。

自分のアプリで使う場合は、同じ設定を`prj.conf`に書きます。`CONFIG_QEMU_ICOUNT=n`はQEMUで動かすときだけ必要です。

## 結果の読み方

```text
 thread_a            : STACK: unused  640 usage  384 / 1024 ( 37 %); CPU:   8 %
                     : Total CPU cycles used: 90214068
```

このスレッドは、1024バイトのスタックのうち最大で384バイトを使い、CPUを8%使っています。

- スタックの値は、**これまでの最大使用量**です。アプリの負荷が高い処理を一通り動かしてから判断してください。
- `thread_analyzer`はこのツール自身、`idle`は何も動いていなかった時間、`ISR0`は割り込み用のスタックです。
- `thread_analyzer`のスタックの使用率も確かめてください。100%に近い場合は、`CONFIG_THREAD_ANALYZER_AUTO_STACK_SIZE`を増やします。

## 次の一歩

- 機器の負荷を増やさずに詳しく見たい場合は、[ZView](zview.md)を使います。
- スレッドが都合の悪いタイミングでCPUを使う理由を調べたい場合は、[トレース](tracing.md)を使います。

公式文書: [Thread analyzer](https://docs.zephyrproject.org/4.5.0/services/debugging/thread-analyzer.html)
