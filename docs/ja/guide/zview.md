# ZView

[English](../../guide/zview.md) | [手引きに戻る](README.md)

[ZView](https://github.com/wkhadgar/zview)は、スレッドやカーネルオブジェクトの様子を端末にリアルタイムで表示する、Zephyr版の`htop`のようなツールです。デバッグプローブ経由で機器のメモリを読むため、FWにコードを追加する必要がありません。

> ZViewのREADME(v0.34.0)と公式文書に基づいています。2026-12-26に、QEMUでの手順を実行して確かめました。デバッグプローブでの手順はまだ実行していません。

## 向いていること

- 各スレッドのCPU使用率とスタック使用量を見る
- ヒープ、セマフォ、ミューテックス、メッセージキュー、ワークキュー、タイマーの様子を見る
- 動作を記録し、後から機器なしで見直す

J-Link、pyOCD、nrfutilのいずれかで使えるデバッグプローブが必要です。QEMUなどのGDBサーバーにも接続できます。

## 試す

1. ワークスペースに`zephyr/submanifests/zview.yaml`を作ります。

   ```yaml
   manifest:
     projects:
       - name: zview
         url: https://github.com/wkhadgar/zview
         revision: v0.34.0
         path: modules/tools/zview
         west-commands: scripts/west-commands.yml
   ```

2. ZViewを取得します。

   ```sh
   west update zview
   ```

3. アプリをビルドして、様子を見ます。`zview`スニペットを付けると、ZViewが使う設定が有効になります。

   **機器がない場合**は、QEMUを使います。ワークスペースの`zephyr`フォルダで実行します。

   ```sh
   # 端末1: サンプルをビルドし、GDBサーバー付きでQEMUを起動する
   west build -p -b qemu_x86 -S zview samples/synchronization
   west debugserver

   # 端末2
   west zview live -r gdb -t localhost:1234
   ```

   サンプルはZViewが接続してから動き始めるので、最初の一覧は空のことがあります。`No threads found in the kernel`と表示されたら、大文字の`R`を押してください。画面が勧める小文字の`r`では、試したところ直りませんでした。QEMUに同時に接続できるのは1つだけです。QEMUを終了するには、`Ctrl+A`に続けて`X`を押します。

   **デバッグプローブがある場合**は、ZViewがビルドフォルダからプローブと機器の種類を読み取ります。

   ```sh
   west build -p -b <board> -S zview <app>
   west flash
   west zview
   ```

ZViewの画面では、`?`でヘルプ、`Enter`で詳細、`k`でカーネルオブジェクトを表示します。`q`を2回押すと終了します。

## 結果の読み方

- 表示されるのは、一定間隔で読み取った値です。読み取りの合間に始まって終わったことは表示されません。
- `idle`スレッドは一覧に出ません。
- 実行中に作ったカーネルオブジェクトは一覧に出ません。`K_MUTEX_DEFINE`などで静的に定義したものだけが対象です。
- GDBサーバーにつないだ場合は、読み取るたびに機器の動作が一瞬止まります。

## 次の一歩

- 記録を残すには、ZViewを終了してから`record`を使います。一度ZViewでスレッドが表示されてから記録してください。そうしないと、記録にスレッドが入らないことがあります。`replay`を使うと、後から機器なしで見直せます。ただし、ビルドフォルダは必要です。QEMUの場合は次のとおりです。

  ```sh
  west zview record -r gdb -t localhost:1234 -o rec.ndjson.gz --duration 30
  west zview replay -i rec.ndjson.gz
  ```

- 読み取りの合間に起きたことを調べるには、[トレース](tracing.md)を使います。

公式文書: [ZViewのREADME](https://github.com/wkhadgar/zview)、[Zephyr公式文書のZViewのページ](https://docs.zephyrproject.org/latest/develop/manifest/external/zview.html)
