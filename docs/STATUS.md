# 現在の状況

作業を再開するときは、最初にこのファイルを読みます。作業を終えるときは、必ずこのファイルを更新します。

最終更新: 2026-12-26

## 現在地

`native_sim`で動くアプリにTCPでつなぎ、起動時の初期化処理ごとの時間、順番、戻り値を表示できます。結果をファイルに保存し、2つのFWを比べて遅くなった処理を見つけることもできます。QEMUでは、スレッドごとのCPU使用率、スタックの使用量、優先度も表示できます。スレッドと割り込みの動きを記録して、周期処理が遅れた原因を調べることもできます。Zephyrが標準で集めているメトリクス(メモリ、CPUの負荷、STATS、ネットワーク統計)も表示できます。これらはブラウザーのダッシュボードでも見られます(`zri serve`)。起動時間の比較とトレースの記録も、ダッシュボードからできます。`zri serve`は、メトリクスとスレッドの状態をファイルに保存するので、過去の記録もダッシュボードで見返せます。ビルド済みの画面とHostをzipで配り、[v0.2.0](https://github.com/sa-kei728/zephyr-runtime-inspector/releases/tag/v0.2.0)までをプレリリースとして公開しました。実機(FRDM-MCXN947)は、設定を用意してビルドできることを確かめましたが、まだ動かしていません。

| 機能 | 内容 | 状態 |
|---|---|---|
| [F01](features/F01-connection.md) | native_simとTCP接続の土台 | 完了 |
| [F02](features/F02-boot-time.md) | 起動時間の分析 | 完了 |
| [F03](features/F03-compare.md) | FW間の比較と性能劣化の検出 | 完了 |
| [F04](features/F04-thread-monitor.md) | ネットワーク経由のスレッド監視 | 完了 |
| [F05](features/F05-scheduling.md) | スケジューリング分析 | 完了 |
| [F06](features/F06-hardware.md) | 実機対応 | 作業中 |
| [F07](features/F07-standard-metrics.md) | Zephyr標準のメトリクス | 完了 |
| [F08](features/F08-backend.md) | WebUIのバックエンド | 完了 |
| [F09](features/F09-dashboard.md) | Webダッシュボード | 完了 |
| [F10](features/F10-history.md) | メトリクスの履歴 | 完了 |

状態は各機能仕様が正です。この表との食い違いは`scripts/check_docs.py`が検出します。

## 次の一手

ボードなしで進められる機能は、すべて終わった。残りはF06だけで、ボードの到着を待っている。

[F06](features/F06-hardware.md)の実機はFRDM-MCXN947に決まった。ボード、ネットワークの部品、計測器は、[issue #8](https://github.com/sa-kei728/zephyr-runtime-inspector/issues/8#issuecomment-8081434977)のリストのとおり購入済み。届く前にできる準備は終わった。

1. ボードが届いたら、F06の「ボードが届いたときの手順」を進める。動いたら、実機の写真をREADMEに加え、対応環境の表を直す。
2. 起動時間の一覧を取得できたら、Raspberry Pi Pico Hを使って、F06の「時間を比べる手順」を進める。

別のPCで再開するときは、先にF01の手順1と2で環境を作る。

## 未解決事項

| 内容 | 決める時期 |
|---|---|
| 計測機能の有無によるCPU使用率の差の測り方 | 実機でF02からF05が動いた後 |
| `test_f08_target.py`のスレッドのテストが、全テストの同時実行中に一度だけ失敗した(2026-12-26)。QEMUにつないだCLIが10秒で終わらなかった。CPUの混雑や使い捨ての接続では再現せず、原因は不明 | 再発したとき。テストが途中までの出力を報告する |
| 手引きのうち、デバッグプローブと実機が必要な手順の確認 | F06で実機を使えるようになった後 |

## 再開の手順

1. リポジトリのフォルダーをVS Codeで開く。初めてのPCでは、先にcloneする。

   ```sh
   git clone https://github.com/sa-kei728/zephyr-runtime-inspector.git
   ```

2. この文書の「次の一手」を読み、対象の機能仕様を開く。Claude Codeには「STATUS.mdを読んで続きを進めて」と頼めばよい。
3. 文書に不整合がないことを確かめる。Python 3.12以降があれば動く。

   ```sh
   python3 scripts/check_docs.py
   python3 -m unittest discover tests
   ```

Windowsでは、フォルダーをWindows側に置いたまま編集し、**ビルドとテストだけをWSL2のUbuntuで動かす**。`native_sim`がLinuxでしか動かないため。リポジトリのフォルダーで`wsl -d Ubuntu-24.04`を実行すると、同じフォルダーをWSL2側で開ける。Zephyr本体とビルド結果は、読み書きの速いWSL2側(`~/`以下)に置く。

## 文書の地図

| 知りたいこと | 文書 |
|---|---|
| 何を実現するのか | [要求仕様](requirements.md) |
| 全体の仕組み | [全体仕様](architecture.md) |
| 各機能の動作と受け入れ条件 | [features/](features/) |
| なぜそう決めたのか | [決定記録](decisions.md) |
| このツールの使い方 | [Board側](ja/board.md)、[Host側](ja/host.md) |
| 既存ツールの使い方 | [手引き](ja/guide/README.md) |

## 作業記録

新しいものを上に書きます。1回の作業につき1、2行にとどめます。

- 2026-12-26: READMEをクイックスタート、画面の例、対応環境に絞り、使い方をBoard側とHost側の文書に分けた。全体仕様に、OSI参照モデルに沿ったHostとTargetの構成図を加えた。この形を保つスキル`user-docs`も作った([D-039](decisions.md))。
- 2026-12-26: `v0.2.0`をプレリリースとして公開した。リリースノートをGitHub Actionsで作る流れと、`v0.1.0`のFW(`native_sim`)がこの版のHostにつながることを確かめた。
- 2026-12-26: F10の2回目。過去の記録を見る画面を作った。QEMUのデモで確かめ、実機では未確認。
- 2026-12-26: F10の1回目。`zri serve`がメトリクスとスレッドの状態をSQLiteに保存し、APIで返すようにした([D-038](decisions.md))。`native_sim`とQEMUで確かめ、実機では未確認。
- 2026-12-26: `v0.1.0`をプレリリースとして公開した。リリースノートを、手作業でも同じ内容で作れるようにした([D-037](decisions.md)、[手順](releases/README.md))。
- 2026-12-26: F09の2回目。起動と比較、トレースの画面を作り、Hostとビルド済みの画面をzipで配る仕組みを加えた([D-036](decisions.md))。リリースはまだ。
- 2026-12-26: F09の1回目。ダッシュボードの土台と、概要、メトリクス、スレッドの画面を作った([D-035](decisions.md))。`zri serve`が画面も返す。APIの`updated`を、データごとの時刻に直した。
- 2026-12-26: F08を実装。`zri serve`がTargetへの接続を1本だけ持ち、HTTPで答える。画面への通知はせず、問い合わせに答えるだけにした([D-034](decisions.md))。`native_sim`とQEMUで確かめ、実機では未確認。
- 2026-12-26: F07を実装。`proto`を6に上げ、`zri metrics`を加えた。`native_sim`とQEMUで確かめ、実機では未確認。
- 2026-12-26: 要求仕様を見直し、Zephyr標準のメトリクスとWebダッシュボードを加えた(REQ-015からREQ-027、F07からF10、[D-030からD-033](decisions.md))。実装はまだ。
- 2026-12-26: 実機を、ルーターのない閉じたネットワークでも使えるように、固定のIPアドレスを加えた([D-029](decisions.md))。QEMUで確かめ、実機では未確認。
- 2026-12-26: F06の購入物を組み立てた状態で確かめ直し、配線とPicoのファームウェアの指定を直した。部品を確かめる手順をスキルにした([D-028](decisions.md))。
- 2026-12-26: F06-2の計測器をRaspberry Pi Pico Hに決め、起動の信号を`target/app`に加えた([D-027](decisions.md))。`native_sim`で確かめ、実機では未確認。
- 2026-12-26: F06に着手。実機をFRDM-MCXN947に決め([D-026](decisions.md))、ボードの設定、RAMとROMの増加、届いたときの手順を用意した。実機では未確認。
- 2026-12-26: HostをWindowsで確かめ、`threads`の表示、Ctrl+C、文字コードの問題を直した([D-025](decisions.md))。
- 2026-12-26: 文書の検査とすべてのテストを、GitHub Actionsで動かすようにした([D-024](decisions.md))。
- 2026-12-26: 手引きのコマンドを`native_sim`とQEMUで実行して確かめた。ZViewをQEMUで使う手順が抜けていたので加えた。
- 2026-12-26: Targetが黙ったらHostが終了するようにし([D-022](decisions.md))、認証は付けないと決めた([D-023](decisions.md))。F06の実機の候補を比べ、[issue #8](https://github.com/sa-kei728/zephyr-runtime-inspector/issues/8)に記録。
- 2026-12-26: F05を実装。`proto`を5に上げた。記録中にスタックがあふれる問題を見つけ、既定値を上げて直した([D-021](decisions.md))。
- 2026-12-26: F04を実装。`proto`を4に上げ、Zephyr自身のTCPスタックで接続を繰り返せるように、Hostの切断方法を変えた([D-018](decisions.md))。
- 2026-12-25: 利用可能にならなくなったFWを、`compare`で劣化とするように変更([D-015](decisions.md))。
- 2026-12-25: プルリクエストを日本語で書く規則を`AGENTS.md`に追加([D-014](decisions.md))。
- 2026-12-25: F03を実装。`hello`にZephyrの版を加え、`proto`を3に上げた。残る課題はF03の未決事項に記録。
- 2026-12-25: F02を実装。信頼できない時間は「計測不可」と表示する([D-010、D-011](decisions.md))。残る課題はF02の未決事項に記録。
- 2026-12-25: F01を実装。受け入れ条件のテストがすべて通った。残る課題はF01の未決事項に記録。
- 2026-12-25: WSL2にZephyr v4.5.1とSDK 1.0.1を導入し、`echo_server`とのTCP通信を確認。Zephyrの版を固定([D-009](decisions.md))。
- 2026-12-25: Windows側で編集し、ビルドとテストはWSL2で動かす形に決定。再開と環境構築の手順を具体化。
- 2026-12-25: 文書のひな型を作成。Zephyr v4.5.1のソースを読み、Thread Analyzerがnative_simで使えないことなどを確認し、[決定記録](decisions.md)に反映。
