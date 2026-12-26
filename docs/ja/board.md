# Board側

[English](../board.md) | [READMEに戻る](../../README.ja.md)

[Host側](host.md)から様子を見られるように、FWの側で行うことをまとめています。ここでの「ボード」には、シミュレーターも含みます。

LinuxまたはWSL2と、`~/zephyrproject`に入れたZephyr v4.5.1とSDKが必要です。Ubuntu 24.04で環境を作るコマンドは、[F01の手順1](../features/F01-connection.md#作業手順)にあります。新しい端末を開くたびに、ビルドの前に次を実行します。

```sh
cd ~/zephyrproject && source .venv/bin/activate
```

`<リポジトリ>`は、このリポジトリをcloneしたフォルダーに読み替えてください。

## デモを動かす

`target/app`のデモでは、すべての機能を有効にしています。どちらのシミュレーターもポート4243を使うので、同時には動かせません。

**QEMU**では、すべての機能を試せます。終えるときは、Ctrl+Aに続けてXを押します。

```sh
west build -b qemu_x86 -d ~/zri-qemu <リポジトリ>/target/app
west build -d ~/zri-qemu -t run
```

**`native_sim`**は、より早く始められます。

```sh
west build -b native_sim -d ~/zri-demo <リポジトリ>/target/app
~/zri-demo/zephyr/zephyr.exe
```

- 通常の処理をしても時間が進まないため、起動の各処理は0 msになり、CPUの負荷は表示できません。
- スレッドの監視はできません。スレッドが、Zephyrの用意したスタックの上で動かないためです。
- Linuxのソケットを使うので、ネットワークの件数は0のままです。
- `zephyr.exe`は、名前は`.exe`ですがLinuxの実行ファイル(ELF形式)です。同じ場所にできる`zephyr.elf`は途中で作られるファイルで、実行できません。

## 自分のアプリに加える

1. アプリの`CMakeLists.txt`で、`find_package(Zephyr)`より前にモジュールを指定します。

   ```cmake
   list(APPEND EXTRA_ZEPHYR_MODULES <リポジトリ>/target)
   ```

   ファイルを変えずに、`west build`に`-- -DEXTRA_ZEPHYR_MODULES=<リポジトリ>/target`を付けてもかまいません。

2. アプリに[`VERSION`ファイル](https://docs.zephyrproject.org/4.5.0/build/version/index.html)を置きます。[デモのもの](../../target/app/VERSION)が参考になります。Agentは、この版を報告します。ファイルがないと、`zephyr/app_version.h`が見つからずにビルドが止まります。

3. `prj.conf`で、ネットワークとAgentを有効にします。

   ```
   CONFIG_NETWORKING=y
   CONFIG_NET_IPV4=y
   CONFIG_NET_TCP=y
   CONFIG_NET_SOCKETS=y
   CONFIG_ZRI_AGENT=y
   ```

4. [見たいもの](#報告する内容を選ぶ)と、ボードの[ネットワークの設定](#ネットワークにつなぐ)を加えます。

5. アプリが利用可能になった時点を知りたい場合は、その時点でスレッドから次を呼びます。`CONFIG_ZRI_BOOT`が無効なら、何もしません。

   ```c
   #include <zri/boot.h>

   zri_app_ready();
   ```

## 報告する内容を選ぶ

どれも単独で使えます。選ばなかったものは、コンパイルされません。

| 内容 | 設定 |
|---|---|
| 起動時間 | `CONFIG_ZRI_BOOT=y`、`CONFIG_TRACING=y`。トレースも使う場合を除き、`CONFIG_TRACING_USER=y` |
| スレッド | `CONFIG_ZRI_THREADS=y` |
| メトリクス | `CONFIG_ZRI_METRICS=y`と、次の表にある種類ごとのZephyrの設定 |
| トレース | `CONFIG_ZRI_TRACE=y`、`CONFIG_TRACING=y`、`CONFIG_TRACING_CTF=y`、`CONFIG_TRACING_SYNC=y` |

| メトリクスの種類 | Zephyrの設定 |
|---|---|
| ヒープ | `CONFIG_SYS_HEAP_RUNTIME_STATS=y`。`CONFIG_SYS_HEAP_ARRAY_SIZE`にヒープの数を指定する |
| メモリスラブ | `CONFIG_OBJ_CORE=y`。最大の使用量も見るなら`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION=y` |
| CPUの負荷 | `CONFIG_THREAD_RUNTIME_STATS=y` |
| 自分やドライバーのカウンター | `CONFIG_STATS=y`。名前も見るなら`CONFIG_STATS_NAMES=y`。値は、Zephyrの[統計モジュール](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/include/zephyr/stats/stats.h)に登録する |
| ネットワーク | `CONFIG_NET_STATISTICS=y`、`CONFIG_NET_STATISTICS_USER_API=y` |

デモの[prj.conf](../../target/app/prj.conf)では、すべて有効にしています。モジュールの全設定の説明は、[Kconfig](../../target/Kconfig)にあります。

### CPUを使い続けるスレッドがある場合

Agentの優先度は、アプリをなるべく妨げないように最低にしています。CPUを使い続けるスレッドがほかにあると、Agentが動けず、Host側に何も表示されません。`CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE=y`と`CONFIG_ZRI_AGENT_PRIORITY`で、優先度を上げてください。

### トレースが途中で切れる場合

記録は終わるまでRAMに置くので、記録できる長さは`CONFIG_ZRI_TRACE_BUFFER_SIZE`(既定は16 KB)で決まります。すぐに満杯になる場合は、`CONFIG_TRACING_SYSCALL=n`などで不要なイベントを減らしてください。UARTに出すログは、1文字ごとにこのイベントを2件生みます。

記録中は、各スレッドがスタックを余分に使います(QEMUでは最大172バイト)。余裕があるかを、Threads画面で確かめてください。

### FWに加わる負荷

FRDM-MCXN947では、すべての機能を加えると、同じアプリよりROMが33,104バイト、RAMが26,344バイト増えます。RAMのうち16,384バイトは、トレース用のバッファです。これはビルド結果の大きさで、CPUの負荷は実機ではまだ測っていません。機能ごとの値は、[F06の仕様](../features/F06-hardware.md)にあります。

## ネットワークにつなぐ

FWは、IPv4のTCPポート4243でHostを待ちます。ポートは`CONFIG_ZRI_AGENT_TCP_PORT`で変えられます。同時につなげるHostは1つです。

| 動かす場所 | ネットワーク | Hostで指定するアドレス |
|---|---|---|
| `native_sim` | Linuxのソケットを使う。設定は[native_sim.conf](../../target/app/boards/native_sim.conf)から写す | `127.0.0.1` |
| `qemu_x86` | Zephyr自身のTCP/IPを使い、QEMUがポートを転送する。設定は[qemu_x86.conf](../../target/app/boards/qemu_x86.conf)から写す | `127.0.0.1` |
| FRDM-MCXN947 | イーサネット。DHCPか、固定のアドレス`192.168.10.2`を使う。[設定](../../target/app/boards/frdm_mcxn947_mcxn947_cpu0.conf)を参照 | コンソールに表示されるアドレス |

**認証と暗号化はありません。** ポートに届く相手は、誰でもデータを読み、記録を始められます。Agentは、開発用のビルドでだけ有効にし、信頼できるネットワークで使ってください。

## 実機

実機では、まだ誰も動かしていません。デモは、NXPのFRDM-MCXN947向けにビルドできます。

```sh
west build -b frdm_mcxn947/mcxn947/cpu0 -d ~/zri-frdm <リポジトリ>/target/app
```

つなぎ方、書き込み、確認の手順は、[F06の仕様](../features/F06-hardware.md#ボードが届いたときの手順)にあります。ビルドより後の手順は、まだ確かめていません。
