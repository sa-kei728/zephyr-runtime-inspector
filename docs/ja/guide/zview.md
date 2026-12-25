# ZView

[English](../../guide/zview.md) | [手引きに戻る](README.md)

[ZView](https://github.com/wkhadgar/zview)は、スレッドやカーネルオブジェクトの様子を端末にリアルタイムで表示する、Zephyr版の`htop`のようなツールです。デバッグプローブ経由で機器のメモリを読むため、FWにコードを追加する必要がありません。

> ZViewのREADME(v0.34.0)と公式文書に基づいています。手元ではまだ実行していません。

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

2. ZViewを取得し、アプリをビルドして書き込みます。`zview`スニペットを付けると、ZViewが使う設定が有効になります。

   ```sh
   west update zview
   west build -p -b <board> -S zview <app>
   west flash
   west zview
   ```

画面では、`?`でヘルプ、`Enter`で詳細、`k`でカーネルオブジェクトを表示します。

## 結果の読み方

- 表示されるのは、一定間隔で読み取った値です。読み取りの合間に始まって終わったことは表示されません。
- `idle`スレッドは一覧に出ません。
- 実行中に作ったカーネルオブジェクトは一覧に出ません。`K_MUTEX_DEFINE`などで静的に定義したものだけが対象です。
- GDBサーバーにつないだ場合は、読み取るたびに機器の動作が一瞬止まります。

## 次の一歩

- 記録を残すには、`west zview record`と`west zview replay`を使います。
- 読み取りの合間に起きたことを調べるには、[トレース](tracing.md)を使います。

公式文書: [ZViewのREADME](https://github.com/wkhadgar/zview)、[Zephyr公式文書のZViewのページ](https://docs.zephyrproject.org/latest/develop/manifest/external/zview.html)
