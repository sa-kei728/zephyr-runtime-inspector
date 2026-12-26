# Host side

[日本語](ja/host.md) | [Back to the README](../README.md)

What to do on the computer that looks at the firmware. The firmware needs the agent: see the [board side](board.md).

The commands below are for the demo in QEMU, whose address is `127.0.0.1`. For a board, use the address that its console shows.

## Install

You need Python 3.12 or later, and no other packages. There are two ways:

- **A release.** Download the archive from [Releases](https://github.com/sa-kei728/zephyr-runtime-inspector/releases), and unpack it. It contains the dashboard. Run the commands in the unpacked folder.
- **A clone of this repository.** Run the commands in its folder `host`. For the dashboard, build the page once with Node.js 22 or later, as [web/README.md](../web/README.md) says.

Use the same version on both sides: build the firmware from the tag of the release, such as `v0.3.0`, or from the same clone.

On Windows, start the commands with `py -m zri` or `python -m zri`, depending on how you installed Python.

## Dashboard

```sh
python3 -m zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

Open the address that it prints, `http://127.0.0.1:8243/`. The page is updated every second.

You can also start `serve` without an address, and enter it on the page. The history and the comparison of saved boots work without a target. To look at another target, select **Change target** at the top of any screen:

- All open pages change to it, and forget the values of the target before. Its metrics and threads stay in the [history](#history). Save a trace or a boot that you still need first.
- `--elf` stays the same. If the other target runs another build, you see addresses instead of names. Then start `serve` again with its file.

| Option | What it is for |
|---|---|
| `--elf` | Shows functions, heaps, and slabs by name. Give it `zephyr.elf` from the build that runs on the target. For `native_sim`, that is `zephyr.exe`. With a file from another build, you see addresses instead of wrong names |
| `--zephyr` | Needed to record traces. Must be the source tree of the Zephyr version that the firmware was built with. The default is `ZEPHYR_BASE` |
| `--http-port` | Another port for the page |

| Screen | What it shows |
|---|---|
| Overview | The CPU load, the fullest memory, and the busiest threads |
| Metrics | What Zephyr itself collects: heaps, memory slabs, CPU load, statistics, and network |
| Threads | The CPU, the priority, and the stack use of each thread |
| History | How the metrics and the threads changed, also in earlier runs of the target |
| Boot | The time of each initialization step, and what got slower than in a saved boot |
| Trace | Records what the threads and interrupts do |

![The Threads screen: CPU, priority, and stack use of each thread](images/dashboard-threads.png)

![The Boot screen: the time of each initialization step, the slowest first](images/dashboard-boot.png)

- The lines on the Overview, Metrics, and Threads screens cover the last ten minutes. The page forgets them when you reload it, but the History screen does not.
- `serve` keeps one connection to the target, however many pages are open, and connects again when the target restarts.
- Only this computer can open the page.

### History

`serve` keeps the metrics and the threads in a file, so that you can look back later. The History screen shows each run of the target, from one start to the next, with the times without data.

![The History screen: the runs of the target, and one value over time](images/dashboard-history.png)

The file is `~/.local/share/zri/history.sqlite`, or `%LOCALAPPDATA%\zri\history.sqlite` on Windows. It grows up to 1 GB, which is about 30 days of the demo, and then the oldest data is deleted. Change this with `--history` and `--history-limit`, or turn it off with `--no-history`.

## Commands

Without a browser, each command shows one thing in the terminal. The target serves one host at a time, so stop `serve` first. The outputs below are from the demo in QEMU. **They do not represent the performance of real hardware.**

| Command | What it does |
|---|---|
| [`boot`](#boot-time) | Shows how long each boot step took |
| [`compare`](#what-got-slower) | Shows what got slower between two saved boots |
| [`threads`](#threads) | Shows the CPU and stack use of each thread |
| [`metrics`](#metrics) | Shows what Zephyr itself collects |
| [`trace`, `intervals`](#why-a-thread-runs-late) | Record what the threads do, and show why one runs late |
| `watch` | Checks the connection by showing a message every second |

`--help` after a command lists its options. Every command that connects gives up when the target is silent for 10 seconds. Change this with `--timeout`.

### Boot time

```sh
python3 -m zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --by-time
```

```text
firmware 0.1.0 on qemu_x86
  #  LEVEL                   TIME  FUNCTION
 14  APPLICATION        10.364 ms  tracing_init
 12  POST_KERNEL         2.645 ms  net_init
 11  POST_KERNEL         1.093 ms  e1000_probe (eth0)
 ...
  1  PRE_KERNEL_1  not measurable  statics_init
 ...
main(): 16.261 ms
ready:  16.383 ms
Counted from the start of step 9 (enable_logger), not from power-on.
```

Without `--by-time`, the steps are in the order in which they ran. Steps that ran before the clock could be trusted show `not measurable`.

### What got slower

Save the boot of each firmware, and compare the two files:

```sh
# With the old firmware running
python3 -m zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/old.json
# After you rebuild and start the new firmware
python3 -m zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/new.json
python3 -m zri compare ~/old.json ~/new.json
```

The largest slowdown comes first. `compare` exits with 3 when a time grew by more than both 10% and 1 ms, so a CI job can fail on it. Change the limits with `--limit-percent` and `--limit-ms`.

It also exits with 3 when the old firmware called `zri_app_ready()` and the new one had not called it by the time you saved its boot. Wait until the application is ready before you run `boot --save`.

### Threads

```sh
python3 -m zri threads 127.0.0.1
```

```text
firmware 0.1.0 on qemu_x86
    CPU  PRIORITY        STACK USED  STACK SIZE  NAME
  99.4%        15       272 (53.1%)         512  idle
   0.4%        14      1492 (72.9%)        2048  zri_agent
   0.1%        -1       988 (65.9%)        1500  rx_q[0]
   0.0%         0       524 (51.2%)        1024  main
 ...
```

The table is updated every second, with the thread that used the CPU most at the top. `STACK LOW` marks a thread that has used more than 80% of its stack. Change the limit with `--stack-limit`.

### Metrics

```sh
python3 -m zri metrics 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

```text
            CPU LOAD  CPU
                0.5%  0

     SLAB BYTES USED          FREE       MOST USED  NAME
        1352 (33.3%)          2704            1352  tcp_conns_slab
 ...
               STATS        CHANGE  NAME
                  92           +10  demo: wakeups

             NETWORK        CHANGE  NAME
               34770         +3888  eth0: bytes_sent
 ...
```

`CHANGE` is the difference from one second before. For whatever the firmware does not collect, the command names the settings that it needs. The network statistics include the connection of this tool itself, about 2 KB per second for the metrics.

### Why a thread runs late

```sh
python3 -m zri trace 127.0.0.1 --save ~/trace --zephyr ~/zephyrproject/zephyr
python3 -m zri intervals ~/trace main --zephyr ~/zephyrproject/zephyr
```

```text
main: started 10 times in 1025.848 ms
Interval: shortest 101.994 ms, average 102.098 ms, longest 102.251 ms
The longest ended at 791.107 ms. The thread was ready at 791.048 ms, and waited 0.059 ms for the CPU while these ran:
     0.041 ms  interrupts
     0.009 ms  idle
```

`trace` records for one second (change this with `--ms`) and saves a folder. Open `trace.json` from it at [ui.perfetto.dev](https://ui.perfetto.dev) to see every thread and interrupt on a timeline. `intervals` shows the time between the starts of a thread, and what ran while the thread waited for the longest one. The demo's `main` thread wakes up every 100 ms.

If the recording is cut off, see [the board side](board.md#if-a-trace-is-cut-off).

## Use it from your own programs

While `serve` runs, your programs can get the same data in JSON, also without the page:

```sh
curl http://127.0.0.1:8243/api/metrics
```

`/api/target`, `/api/boot`, `/api/threads`, and `/api/metrics` return the latest data. The [specification](features/F08-backend.md) (Japanese) lists everything, including how to change the target, compare two boots, and record a trace. `/api/history` returns [what was saved](features/F10-history.md) (Japanese).

## When nothing is shown

| What you see | What to check |
|---|---|
| The connection is refused, there is no answer, or there is no address for the name | The message says what to check. The [board side](board.md#connect-it-to-the-network) says which address to use |
| The target has sent nothing for 10 s | Does another command or `serve` use the target? It serves one host at a time. Or does [a thread never pause](board.md#if-a-thread-never-pauses)? |
| The target uses another protocol | The firmware and the host have different versions. [Use the same](#install) |
| Addresses instead of names, and a warning about the ELF file | The file is not from the build that runs. After each build, flash or start the new firmware, and give `--elf` its file |
| The firmware does not report something | The message names the setting. See [what to report](board.md#choose-what-to-report) |
| The page says that this copy has no dashboard | You use a clone. Build the page, or use a release |
