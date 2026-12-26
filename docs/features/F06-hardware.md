# F06: 実機対応

| 項目 | 内容 |
|---|---|
| 状態 | 作業中 |
| 対応する要求 | REQ-002, REQ-013 |
| テスト | なし |

## 目的

シミュレーターで作った機能を実機で使えるようにし、計測の精度と負荷を示します。

## 仕様(概要)

- 対象の実機は、NXPのFRDM-MCXN947(`frdm_mcxn947/mcxn947/cpu0`)([D-026](../decisions.md))。イーサネットでつなぎ、F02からF05を動かす。
- 計測機能の有無で、起動時間、CPU使用率、RAMとROMの使用量がどれだけ変わるかを記録する。
- 必要に応じて、UARTまたはRTTでの通信を追加する。

### ボードの設定

`target/app/boards/`の2つのファイルに書く。ボード名を指定してビルドすれば自動で使われる。

- IPアドレスはルーターからDHCPで受け取り、コンソールに表示する。
- `main()`は、アドレスが決まるのを待たずに始まる。待つと、その時間が起動時間に混ざるため。
- MACアドレスは、チップ固有の番号から作る。ボードの既定では起動のたびに変わり、IPアドレスも変わることがある。

### このボードで分かっている制約

Zephyr v4.5.1のソースとボードの資料から読み取ったもので、実機では確かめていない。

- タイマーがSysTickなので、`POST_KERNEL`より前の処理の時間は「計測不可」になる([F02](F02-boot-time.md))。
- 32ビットのサイクルカウンターは150 MHzで動き、約28.6秒で一周する。

## 受け入れ条件(案)

| 番号 | 条件 |
|---|---|
| F06-1 | 実機で起動時間の一覧を取得できる |
| F06-2 | GPIOとオシロスコープなど、別の手段で測った時間との差が記録されている |
| F06-3 | 計測機能の有無による差が、文書に記録されている |

## 計測機能によるRAMとROMの増加

2026-12-26に、Zephyr v4.5.1で`target/app`をこのボード向けにビルドして調べた。ビルド結果の大きさだけで、実機では動かしていない。起動時間とCPU使用率の差は、実機が届いてから測る。

| 入れた機能 | ROM(バイト) | RAM(バイト) | ROMの増加 | RAMの増加 |
|---|---|---|---|---|
| なし | 109,428 | 35,496 | - | - |
| Agent | 112,164 | 37,696 | 2,736 | 2,200 |
| Agentと起動記録 | 115,328 | 39,680 | 5,900 | 4,184 |
| Agentとスレッド監視 | 113,876 | 40,248 | 4,448 | 4,752 |
| Agentとトレース | 132,448 | 54,848 | 23,020 | 19,352 |
| すべて | 134,708 | 58,136 | 25,280 | 22,640 |

- 「なし」にも、ネットワーク、DHCP、ログが入っている。これらを使っていないアプリに加えると、増加はもっと大きい。
- トレースのRAMのうち16,384バイトは、記録用のバッファ(`CONFIG_ZRI_TRACE_BUFFER_SIZE`)。
- すべて入れても、RAMは320 KBの17.7%、ROMは2 MBの6.4%。

機能は、手順1のビルドコマンドの末尾に次の指定を足して外した。

| 入れた機能 | 足した指定 |
|---|---|
| なし | `-DCONFIG_ZRI_AGENT=n -DCONFIG_ZRI_BOOT=n -DCONFIG_ZRI_THREADS=n -DCONFIG_TRACING=n` |
| Agent | `-DCONFIG_ZRI_BOOT=n -DCONFIG_ZRI_THREADS=n -DCONFIG_TRACING=n` |
| Agentと起動記録 | `-DCONFIG_ZRI_THREADS=n -DCONFIG_TRACING_CTF=n -DCONFIG_TRACING_USER=y` |
| Agentとスレッド監視 | `-DCONFIG_ZRI_BOOT=n -DCONFIG_TRACING=n` |
| Agentとトレース | `-DCONFIG_ZRI_BOOT=n -DCONFIG_ZRI_THREADS=n` |
| すべて | なし |

## ボードが届いたときの手順

確かめたのは手順1のビルドだけ。**手順2以降は、まだ誰も実行していない。** 違っていたら、この手順を直す。

1. **ビルドする。** WSL2で、リポジトリのフォルダーから実行する。環境は[F01](F01-connection.md)の手順1で作ったもの。最後の行で、書き込むファイルをWindowsから見える場所に置く。

   ```sh
   source ~/zephyrproject/.venv/bin/activate
   export ZEPHYR_BASE=~/zephyrproject/zephyr
   west build -p -b frdm_mcxn947/mcxn947/cpu0 -d ~/zri-frdm target/app -- -DZEPHYR_EXTRA_MODULES=$PWD/target
   mkdir -p tmp && cp ~/zri-frdm/zephyr/zephyr.bin tmp/
   ```

2. **つなぐ。** USB Type-CのJ17をPCに、LANケーブルをルーターにつなぐ。J17は、電源、書き込み、コンソールを兼ねる。
3. **コンソールを開く。** Tera TermなどでJ17のCOMポートを開き、115200 bps、8ビット、パリティなし、ストップビット1にする。
4. **書き込む。** Windowsに[LinkServer](https://mcuxpresso.nxp.com/linkserver/latest/Readme.html)を入れ、PowerShellでリポジトリのフォルダーから実行する。`<版>`は入れた版に合わせる。

   ```powershell
   $ls = "C:\NXP\LinkServer_<版>\LinkServer.exe"
   & $ls probes
   & $ls flash --override /device/memory/1/flash-driver=MCXN9xx_S.cfx --override /device/memory/1/location=0x10000000 MCXN947:FRDM-MCXN947 load tmp\zephyr.bin:0x10000000
   ```

   Zephyrの`west flash`が実行するコマンドを、LinkServerの文書にある書き方に直したもの。RAMの範囲を教える3つの指定は、書き込みには要らないと推測して省いた。失敗したら、WSL2にもLinkServerを入れ、[usbipd-win](https://learn.microsoft.com/ja-jp/windows/wsl/connect-usb)でボードをWSL2に渡して、`west flash -d ~/zri-frdm`を試す。
5. **IPアドレスを確かめる。** SW1(リセット)を押し、コンソールに出る`IPv4 address:`の行を読む。もう一度押して、同じアドレスになることも確かめる。
6. **F02からF05を動かす。** `trace`がZephyrのソースを使うので、WSL2の、手順1と同じ端末で実行する。`tmp/`はGitに入らない。

   ```sh
   cd host
   ip=192.168.0.10   # 手順5で確かめたアドレスに変える
   python3 -m zri boot $ip --elf ~/zri-frdm/zephyr/zephyr.elf --save ../tmp/frdm-1.json
   python3 -m zri threads $ip --count 3
   python3 -m zri trace $ip --save ../tmp/frdm-trace
   python3 -m zri intervals ../tmp/frdm-trace main
   ```

7. **次の点を調べて、この文書に記録する。**
   - `threads`で、スタックの使用率が80%を超えるスレッドがないか。同じ設定をQEMUで動かすと、ネットワークの受信スレッド`rx_q[0]`が79.2%で最も高かった。
   - SW1で10回起動し、起動時間がどれだけ揺れるか。`compare`の既定のしきい値([F03](F03-compare.md))を見直す材料にする。
   - 「なし」と「すべて」のFWで、起動時間とCPU使用率がどれだけ違うか(F06-3)。「なし」のFWにはHostからつなげないので、GPIOなど別の手段で測る。
   - LANケーブルを抜いたとき、Hostが約10秒で終了するか。挿し直した後、次の接続を受け付けるまで何秒かかるか([F01](F01-connection.md)の未決事項)。

## 未決事項

- F06-2で使う計測器。オシロスコープはないので、USB接続のロジックアナライザーを候補にしている。決まったら、GPIOを動かす処理を`target/app`に加える。
- 自動化できない確認の結果を、どの形で残すか。
- UARTとRTTのどちらを先に追加するか。
- CIでこのボード向けのビルドも確かめるか。今のCIはこのボードをビルドしないので、設定が壊れても気づけない。
