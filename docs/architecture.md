# 全体仕様

実装済みなのは、F01の接続部分、F02の起動時間の分析、F03の保存と比較、F04のスレッド監視、F05のスケジューリング分析、F07の標準のメトリクス、F08のバックエンド、F09のダッシュボードです。履歴(F10)は、保存とAPIまでできていて、画面はまだありません。実装しながら更新します。

## 構成

```mermaid
flowchart LR
  subgraph target["Target(Zephyr)"]
    hooks["計測フック"] --> buf["RAMバッファ"] --> agent["Agent"]
  end
  subgraph host["Host(開発PC)"]
    collector["Collector"] --> store["保存"] --> report["分析・比較・表示"]
  end
  agent -- "TCP/IP" --> collector
```

F08からF10で、次の形に広げました。

```mermaid
flowchart LR
  subgraph target["Target(Zephyr)"]
    standard["Zephyr標準のメトリクス"] --> agent["Agent"]
    hooks["計測フック"] --> agent
  end
  subgraph host["Host(開発PC)"]
    backend["バックエンド(zri serve)"] --> db[("SQLite")]
    cli["CLI"]
    web["ブラウザーの画面"]
  end
  agent -- "TCP/IP(1本)" --> backend
  agent -. "TCP/IP" .-> cli
  backend -- "HTTP" --> web
```

Targetは一度に1つの相手だけを扱います。バックエンドがその1本を持ち、複数の画面に配ります。バックエンドの実行中は、CLIから同じTargetにつなげません。バックエンドとCLIは、受信と分析に同じ処理を使います。

| Targetが行うこと | Hostが行うこと |
|---|---|
| イベントの収集と時刻の付与 | 受信とデータの解釈 |
| RAMへの一時保存 | 保存と統計処理 |
| データの送信 | FW間の比較、警告、表示 |

FWへの影響を抑えるため、Targetでは集計や整形をしません。

## 設計の方針

- **Zephyr本体は変更しない。** Zephyrモジュールとして組み込み、公開されたフックとAPIだけを使います。
- **TargetがTCPサーバーになる。** Hostが機器のアドレスを指定して接続します。
- **Zephyr標準のメトリクスは作り直さない。** 公開APIで読んだ値を、そのまま送ります([D-030](decisions.md))。
- **収集と通信を分ける。** UARTやRTTに対応するときに、収集側を書き直さずに済むようにします(REQ-002)。
- **データに形式の版番号を含める。** TargetとHostの版が違うことを検出できるようにします。

## 起動時の流れ

ネットワークが使えるようになるのは、起動処理の後半です。そのため、起動中のイベントはRAMに記録し、Hostが接続した後にまとめて送ります(REQ-006)。バッファがあふれた場合は、失った件数を数えて送ります。

## 実行環境

| 環境 | 用途 | 使えないもの |
|---|---|---|
| native_sim | F01、F02、F03、F05、F07、F08、F10の開発と自動テスト | Thread Analyzer(`depends on !ARCH_POSIX`のため)、CPUの負荷(時間が進まないため) |
| QEMU | F04、F05、F07、F08の開発と自動テスト。F09とF10の動作の確認 | IPv6(QEMUのユーザーモードネットワークの制限) |
| 実機 | 性能の計測、F06 | - |

**native_simとQEMUの計測値は、実機の性能を表しません。** 特にnative_simの時間はシミュレーション上のもので、通常のコードを実行しても進みません。この2つは、ツールが正しく動くかを確かめるために使います。

対象のZephyrは**v4.5.1**に固定します([D-009](decisions.md))。

## 予定のフォルダ構成

```text
target/    ZephyrモジュールとAgent(C)
host/      Collector、分析、表示、バックエンド(Python)
web/       ダッシュボードの画面(TypeScript)。ビルドするとhost/zri/web/にできる
tests/     自動テスト
docs/      文書
scripts/   開発用スクリプト
```

TargetとHostの間のメッセージは、[F01](features/F01-connection.md)、[F02](features/F02-boot-time.md)、[F04](features/F04-thread-monitor.md)、[F05](features/F05-scheduling.md)、[F07](features/F07-standard-metrics.md)で決めています。バックエンドのAPIは[F08](features/F08-backend.md)で決めています。保存するファイルの形式は[F03](features/F03-compare.md)、[F05](features/F05-scheduling.md)、[F10](features/F10-history.md)で決めています。
