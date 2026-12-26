# F06: 実機対応

| 項目 | 内容 |
|---|---|
| 状態 | 作業中 |
| 対応する要求 | REQ-013, REQ-028, REQ-029, REQ-030, REQ-031 |
| テスト | `tests/test_f06_target.py` |

## 目的

シミュレーターで作った機能を実機で使えるようにし、計測の精度と負荷を示します。

## 仕様(概要)

- 対象の実機は、NXPのFRDM-MCXN947(`frdm_mcxn947/mcxn947/cpu0`)([D-026](../decisions.md))。イーサネットでつなぎ、F01からF05と、F07からF11を動かす。
- 計測機能の有無で、起動時間、CPU使用率、RAMとROMの使用量がどれだけ変わるかを記録する。
- 必要に応じて、UARTまたはRTTでの通信を追加する。通信方式を差し替えられること(REQ-002)は、[F01](F01-connection.md)が確かめる。

### ボードの設定

`target/app/boards/`の2つのファイルに書く。ボード名を指定してビルドすれば自動で使われる。

- 固定のIPアドレス`192.168.10.2`(ネットマスク255.255.255.0)で始める。ルーターからDHCPでアドレスを受け取れたら、そちらに切り替える。どちらもコンソールに表示する([D-029](../decisions.md))。
- `main()`は、アドレスが決まるのを待たずに始まる。待つと、その時間が起動時間に混ざるため。
- MACアドレスは、チップ固有の番号から作る。ボードの既定では起動のたびに変わり、IPアドレスも変わることがある。

### 起動の信号

`target/app`は、起動中に1本のピンを動かす。これをロジックアナライザーで測り、起動記録の時間と比べる([D-027](../decisions.md))。

- 初期化処理`raise_boot_signal()`でピンを3.3 Vにし、`main()`の先頭で0 Vに戻す。`raise_boot_signal()`は`POST_KERNEL`で、GPIOドライバーの直後に動く。
- FRDM-MCXN947では、ArduinoヘッダーのD2を使う。
- ピンは、Devicetreeの`zephyr,user`ノードの`boot-signal-gpios`で決める。指定のないボードでは何もしない。
- 計測機能を外したFWでも動くので、起動時間の差も同じ方法で測れる。

### このボードで分かっている制約

Zephyr v4.5.1のソースとボードの資料から読み取ったもので、実機では確かめていない。

- タイマーがSysTickなので、`POST_KERNEL`より前の処理の時間は「計測不可」になる([F02](F02-boot-time.md))。
- 32ビットのサイクルカウンターは150 MHzで動き、約28.6秒で一周する。

## 受け入れ条件(案)

| 番号 | 条件 | 要求 |
|---|---|---|
| F06-1 | 実機で起動時間の一覧を取得でき、処理が関数の名前で表示される | REQ-013 |
| F06-2 | GPIOとロジックアナライザーなど、別の手段で測った時間との差が記録され、REQ-030の範囲に収まる | REQ-030 |
| F06-3 | 計測機能の有無による差が、文書に記録され、REQ-028とREQ-029の範囲に収まる | REQ-013, REQ-028, REQ-029 |
| F06-4 | 実機のスレッドの状態、標準のメトリクス、トレースを取得できる | REQ-013 |
| F06-5 | 実機の値をダッシュボードで見られ、ボードをリセットすると、自動でつながり、途切れた期間と再起動が分かる | REQ-013 |
| F06-6 | 実機の履歴を見返せ、1日あたりに増えるファイルの大きさが、文書に記録されている | REQ-013 |
| F06-7 | すべての計測機能を有効にし、`zri serve`をつないだまま24時間動かしても、FWが停止も再起動もしない | REQ-031 |

## 計測機能によるRAMとROMの増加

2026-12-26に、Zephyr v4.5.1で`target/app`をこのボード向けにビルドして調べた。ビルド結果の大きさだけで、実機では動かしていない。起動時間とCPU使用率の差は、実機が届いてから測る。

| 入れた機能 | ROM(バイト) | RAM(バイト) | ROMの増加 | RAMの増加 |
|---|---|---|---|---|
| なし | 110,572 | 35,496 | - | - |
| Agent | 113,072 | 37,696 | 2,500 | 2,200 |
| Agentと起動記録 | 116,324 | 39,680 | 5,752 | 4,184 |
| Agentとスレッド監視 | 114,792 | 40,248 | 4,220 | 4,752 |
| Agentとトレース | 133,972 | 54,848 | 23,400 | 19,352 |
| すべて(標準のメトリクスを除く) | 136,228 | 58,136 | 25,656 | 22,640 |
| すべて | 143,676 | 61,840 | 33,104 | 26,344 |

- 「なし」にも、ネットワーク、DHCP、ログ、起動の信号が入っている。これらを使っていないアプリに加えると、増加はもっと大きい。
- 表は、FWにビルドIDを入れる前([F11](F11-target-choice.md))の値。ビルドIDで、「すべて」のROMは204バイト増えて143,880になった。RAMは変わらない。
- トレースのRAMのうち16,384バイトは、記録用のバッファ(`CONFIG_ZRI_TRACE_BUFFER_SIZE`)。
- すべて入れても、RAMは320 KBの18.9%、ROMは2 MBの6.9%。

機能は、手順1のビルドコマンドの末尾に`--`と次の指定を足して外した。「すべて」以外の行では、標準のメトリクスを外す`-DCONFIG_ZRI_METRICS=n -DCONFIG_SYS_HEAP_RUNTIME_STATS=n -DCONFIG_SYS_HEAP_ARRAY_SIZE=0 -DCONFIG_OBJ_CORE=n -DCONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION=n -DCONFIG_STATS=n -DCONFIG_NET_STATISTICS=n`も足す。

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
   west build -p -b frdm_mcxn947/mcxn947/cpu0 -d ~/zri-frdm target/app
   mkdir -p tmp && cp ~/zri-frdm/zephyr/zephyr.bin tmp/
   ```

2. **つなぐ。** USB Type-CのJ17をPCにつなぐ。J17は、電源、書き込み、コンソールを兼ねる。LANは、ルーターのない閉じたネットワークにする。買うものは[issue #8](https://github.com/sa-kei728/zephyr-runtime-inspector/issues/8#issuecomment-8081434977)に書いた。

   `PC - USB-LANアダプター - LANケーブル - ハブ - LANケーブル - ボード`

   PCのアダプターには、固定のIPアドレスを付ける。管理者として開いたPowerShellで実行する。`イーサネット 2`は、`Get-NetAdapter`で表示されるアダプターの名前に変える。インターネットにつながっているほうを変えないように注意する。

   ```powershell
   Get-NetAdapter
   New-NetIPAddress -InterfaceAlias "イーサネット 2" -IPAddress 192.168.10.1 -PrefixLength 24
   ```

   ゲートウェイは指定しない。指定すると、インターネットへの通信がボード側に流れることがある。PCがすでに`192.168.10.x`のネットワークを使っているなら、PCとFW(`CONFIG_NET_CONFIG_MY_IPV4_ADDR`)の両方を別の範囲に変える。

   元に戻すときは、次を実行する。

   ```powershell
   Remove-NetIPAddress -InterfaceAlias "イーサネット 2" -IPAddress 192.168.10.1 -Confirm:$false
   Set-NetIPInterface -InterfaceAlias "イーサネット 2" -Dhcp Enabled
   ```

   ルーターにつなぐ場合は、PCの設定は要らない。
3. **コンソールを開く。** Tera TermなどでJ17のCOMポートを開き、115200 bps、8ビット、パリティなし、ストップビット1にする。
4. **書き込む。** Windowsに[LinkServer](https://mcuxpresso.nxp.com/linkserver/latest/Readme.html)を入れ、PowerShellでリポジトリのフォルダーから実行する。`<版>`は入れた版に合わせる。

   ```powershell
   $ls = "C:\NXP\LinkServer_<版>\LinkServer.exe"
   & $ls probes
   & $ls flash --override /device/memory/1/flash-driver=MCXN9xx_S.cfx --override /device/memory/1/location=0x10000000 MCXN947:FRDM-MCXN947 load tmp\zephyr.bin:0x10000000
   ```

   Zephyrの`west flash`が実行するコマンドを、LinkServerの文書にある書き方に直したもの。RAMの範囲を教える3つの指定は、書き込みには要らないと推測して省いた。失敗したら、WSL2にもLinkServerを入れ、[usbipd-win](https://learn.microsoft.com/ja-jp/windows/wsl/connect-usb)でボードをWSL2に渡して、`west flash -d ~/zri-frdm`を試す。
5. **IPアドレスを確かめる。** SW1(リセット)を押し、コンソールに`IPv4 address: 192.168.10.2`と出ることを確かめる。ルーターにつないだ場合は、その後にもう1行出るアドレスを使う。次に、PowerShellでPCから届くことを確かめる。`TcpTestSucceeded`が`True`ならよい。

   ```powershell
   Test-NetConnection 192.168.10.2 -Port 4243
   ```

6. **CLIで各機能を動かす。** `trace`がZephyrのソースを使うので、WSL2の、手順1と同じ端末で実行する。`tmp/`はGitに入らない。WSL2からボードに届かなければ、WindowsのPythonで`boot`と`threads`を試し、原因がWSL2のネットワークかどうかを切り分ける。

   ```sh
   cd host
   ip=192.168.10.2   # ルーターにつないだ場合は、手順5で確かめたアドレスに変える
   python3 -m zri boot $ip --elf ~/zri-frdm/zephyr/zephyr.elf --save ../tmp/frdm-1.json
   python3 -m zri threads $ip --count 3
   python3 -m zri metrics $ip --elf ~/zri-frdm/zephyr/zephyr.elf --count 3
   python3 -m zri trace $ip --save ../tmp/frdm-trace
   python3 -m zri intervals ../tmp/frdm-trace main
   ```

   `boot`と`metrics`で、別のビルドのELFファイルだという警告が出ず、名前が表示されることを確かめる。実機でのビルドIDの照合([F11](F11-target-choice.md))は、ここで初めて確かめる。

7. **ダッシュボードで見る。** 画面が`host/zri/web/`にないときは、先に[web/README.md](../../web/README.md)の手順でビルドする。手順6と同じ端末で次を実行し、表示されたURLを開く。

   ```sh
   python3 -m zri serve $ip --elf ~/zri-frdm/zephyr/zephyr.elf
   ```

   6つの画面を開き、値が手順6の表示とかけ離れていないことを確かめる。SW1を押し、自動でつながることと、途切れた期間と再起動が表示されることを確かめる(F06-5)。実行中は、CLIから同じボードにつなげない。
8. **次の点を調べて、この文書に記録する。**
   - `threads`で、スタックの使用率が80%を超えるスレッドがないか。同じ設定をQEMUで動かすと、ネットワークの受信スレッド`rx_q[0]`が79.2%で最も高かった。
   - SW1で10回起動し、起動時間がどれだけ揺れるか。`compare`の既定のしきい値([F03](F03-compare.md))を見直す材料にする。
   - 「なし」と「すべて」のFWで、起動時間とCPU使用率がどれだけ違うか(F06-3)。起動時間は、次の節の方法で起動の信号を測って比べる。CPU使用率の測り方は未決事項。
   - LANケーブルを抜いたとき、Hostが約10秒で終了するか。挿し直した後、次の接続を受け付けるまで何秒かかるか([F01](F01-connection.md)の未決事項)。
   - `zri serve`をつないだまま24時間動かし、履歴に再起動や途切れた期間がないか(F06-7)。履歴のファイルが何MB増えたか(F06-6)。

## 時間を比べる手順(F06-2)

計測器には、Raspberry Pi Pico Hを使う。買うものは[issue #8](https://github.com/sa-kei728/zephyr-runtime-inspector/issues/8#issuecomment-8081434977)に書いた。FRDM-MCXN947で起動時間の一覧を取得した後に行う。**PicoとPulseViewを使う手順は、まだ誰も実行していない。** [sigrok-picoの説明書](https://github.com/pico-coder/sigrok-pico/blob/main/USER_GUIDE.md)を元に書いた。

1. **Picoに書き込む。** PicoのBOOTSELボタンを押したままUSBをつなぎ、現れたドライブに[pico_rel3_baseline.uf2](https://github.com/pico-coder/sigrok-pico/tree/main/pico_sdk_sigrok/release)をコピーする。名前の似た`pico_baseline.uf2`は使わない。信号が4本以下のとき、8サンプル分の余分な時間が混ざることがある([不具合の報告](https://github.com/pico-coder/sigrok-pico/issues/75))。
2. **PulseViewを入れる。** 安定版の0.4.2は対応していないので、[sigrokのダウンロードページ](https://sigrok.org/wiki/Downloads)から開発版(nightly)を入れる。
3. **配線する。** 両方の電源を切り、次の2本をつなぐ。Picoの入力は3.3 Vまでなので、ほかの電圧のピンにつながない。はんだ付けは要らない。

   | FRDM-MCXN947 | Pico H | 間に入れるもの |
   |---|---|---|
   | D2(J1の6番、外側の列) | GP2(4番) | 1 kΩの抵抗 |
   | GND(J2の14番、外側の列) | GND(3番) | なし |

   Pico Hは、ブレッドボード(EIC-301)の中央の溝をまたいで、1番から20番のピンをC列に、残りをH列に挿す。両側に2穴ずつ残る。抵抗は、GP2と同じ行の穴と、端にあるXの列の間に挿す。D2からのワイヤも、Xの列に挿す。

4. **記録する。** PulseViewでドライバー`raspberrypi_pico`とPicoのCOMポートを選ぶ。チャンネルはD2だけ、500 kHz、500万点(10秒)にする。トリガーは使わない。記録を始めてからSW1を押す。
5. **パルスの長さを読む。** 最後に上がってから下がるまでの時間を測る。SW1を押している間はピンの電圧が決まらないので、その前の変化は無視する。刻みは2 µs。
6. **起動記録の値を求める。** 同じ起動の結果を保存し、`raise_boot_signal()`の終わりから`main()`までの時間を計算する。`host`フォルダーで実行する。

   ```sh
   python3 -m zri boot $ip --elf ~/zri-frdm/zephyr/zephyr.elf --save ../tmp/signal-1.json
   python3 -c '
   import json, sys
   boot = json.load(open(sys.argv[1]))
   step = next(s for s in boot["steps"] if s["function"] == "raise_boot_signal")
   print((boot["main"] - step["end"]) % 2**32 * 1000 / boot["hz"], "ms")
   ' ../tmp/signal-1.json
   ```

7. **差を記録する。** 10回起動し、手順5と6の値と差をこの文書に書く。次に「なし」のFWを書き込み、手順5を10回行って、「すべて」のFWと比べる(F06-3)。

## 未決事項

- 計測機能の有無によるCPU使用率の差を、どう測るか。「なし」のFWにはHostからつなげない。
- 要求の仮の数値(REQ-028からREQ-031)を、測った結果に合わせてどう決め直すか。
- 自動化できない確認の結果を、どの形で残すか。
- UARTとRTTのどちらを先に追加するか。
- CIでこのボード向けのビルドも確かめるか。今のCIはこのボードをビルドしないので、設定が壊れても気づけない。
