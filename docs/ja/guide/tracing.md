# トレース

[English](../../guide/tracing.md) | [手引きに戻る](README.md)

トレースは、スレッドの切り替え、割り込み、セマフォ待ちなど、カーネルの動作を記録する機能です。記録は時系列の図として見られます。このページでは、特別な機器や有償ツールがなくても使えるCTF(Common Trace Format)という形式を使います。

> Zephyr v4.5.1の公式文書に基づいています。2026-12-26に`native_sim`で実行して確かめました。Trace CompassとPerfettoのサイトでの表示と、実機での手順は確かめていません。

## 向いていること

- スレッドの実行が遅れた理由を調べる
- ある時点で、どのスレッドや割り込みが動いていたかを見る

## PCだけで試す

LinuxかWSL2が必要です。ワークスペースの`zephyr`フォルダで実行します。

1. サンプルをビルドして動かします。数秒たったら`Ctrl+C`で止めます。

   ```sh
   west build -p -b native_sim samples/subsys/tracing/basic -- -DEXTRA_CONF_FILE=prj_native_ctf.conf
   ./build/zephyr/zephyr.exe
   ```

   今いるフォルダに、トレースが`channel0_0`という名前で保存されます。

2. 形式を説明する`metadata`ファイルと、同じフォルダに置きます。

   ```sh
   mkdir -p ctf
   mv channel0_0 ctf/
   cp subsys/tracing/ctf/tsdl/metadata ctf/
   ```

3. 次のどちらかの方法で見ます。

   ```sh
   # 端末で見る(qで終了)
   ./scripts/tracing/trace_viewer.py ctf/channel0_0

   # ブラウザーで見る: 変換した trace.json を https://ui.perfetto.dev で開く
   ./scripts/tracing/ctf2perfetto.py ctf/channel0_0 -o trace.json
   ```

[Trace Compass](https://eclipse.dev/tracecompass/)なら、`ctf`フォルダをそのまま開けます。

## 結果の読み方

1行が1つのスレッドです。`trace_viewer.py`では、色が状態を表します。

| 状態 | 意味 |
|---|---|
| Running | CPUを使っている |
| Ready | 動ける状態だが、他のスレッドがCPUを使っている |
| Blocked | ミューテックスなど、何かを待っている |
| Sleeping | 時間がたつのを待っている |

スレッドが遅れたときは、動き出す直前を見ます。Readyが長ければ、優先度の高いスレッドが動いていた可能性があります。Blockedなら、待っていたものを誰が持っていたかを調べます。

`native_sim`では、通常のコードを実行しても時間が進みません。ツールに慣れたり、処理の順番を見たりするために使い、所要時間の計測には使わないでください。

## 実機で使う

UART、USB、デバッガーで読み出すRAMなど、トレースを取り出す手段が必要です。それぞれの設定は[サンプルのREADME](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/samples/subsys/tracing/basic/README.rst)にあります。トレースは機器の負荷を増やすため、処理のタイミングが少し変わります。

ネットワークにつながる機器なら、このプロジェクトの[`trace`コマンド](../../../README.ja.md#試してみる)でもトレースを取り出せます。実機ではまだ試していません。

公式文書: [Tracing](https://docs.zephyrproject.org/4.5.0/services/tracing/index.html)
