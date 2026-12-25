# 決定記録

後から「なぜこうしたのか」が分かるように、決めたことと理由を残します。覆すときは元の記録を消さず、新しい記録を追加して参照します。

## D-001: 名前は`zephyr-runtime-inspector`とする(2026-12-25)

用途が名前から分かり、検索でも見つけやすいためです。

Linux Foundationの[商標の規定](https://www.linuxfoundation.org/legal/trademark-usage)には、商標を製品名の一部に使わないようにとあり、この名前は厳密には沿っていません。READMEに非公式である旨と商標の帰属を書いて補います。権利者から指摘を受けた場合や、広く配布する場合は改名を検討します。

## D-002: 既存ツールは作り直さず、手引きで案内する(2026-12-25)

起動時間の分析、FW間の比較、ネットワーク経由の監視を自作の中心にします。

スレッドの監視には[ZView](https://github.com/wkhadgar/zview)、スケジューリングの可視化にはZephyr付属のツールなどが既にあります。一方で、ツールごとに前提や始め方が違い、とっつきにくさがあります。そこを手引きで補います。

## D-003: 起動時間の分析とFW間の比較を先に作る(2026-12-25)

当初の案はスレッド監視が先でしたが、既存ツールとの違いを早く形にするために入れ替えました。

## D-004: スレッド監視の開発にはQEMUを使う(2026-12-25)

Zephyr v4.5.1の`THREAD_ANALYZER`には`depends on !ARCH_POSIX`という条件があり、native_simでは有効にできません([Kconfig](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/subsys/debug/thread_analyzer/Kconfig))。F04だけは最初からQEMUを使います。

## D-005: Perfetto形式への変換はZephyr付属のスクリプトを使う(2026-12-25)

Zephyr v4.5.1には、CTFトレースをPerfettoで開ける形式に変換する[ctf2perfetto.py](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/scripts/tracing/ctf2perfetto.py)があります。F05では変換を自作せず、CTFデータをネットワーク経由で取り出す部分を作ります。

## D-006: ライセンスはApache-2.0とする(2026-12-25)

Zephyr本体と同じにして、Zephyrモジュールとして組み込みやすくするためです。

## D-007: 開発用の文書は日本語だけにする(2026-12-25)

READMEと手引きは英語と日本語の両方で書きます。頻繁に更新する開発用の文書(STATUS、要求、仕様、この記録)は、二重管理を避けるため日本語だけにします。

## D-008: 進捗と仕様はリポジトリ内のファイルで管理する(2026-12-25)

cloneするだけで、どのPCからでも作業を再開できるようにするためです。要求、機能仕様、テストの対応は`scripts/check_docs.py`で確認します。

## D-009: 対象のZephyrはv4.5.1に固定する(2026-12-25)

WSL2のUbuntu 24.04とZephyr SDK 1.0.1で、公式サンプルの`echo_server`を`native_sim`(32ビット版)向けにビルドし、TCPで通信できることを確かめたためです。版を固定し、どのPCでも同じ環境を再現できるようにします。版を上げるときは、同じ確認をしてから新しい記録を追加します。
