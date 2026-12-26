# Zephyr Runtime Inspector

[日本語](README.ja.md)

> Boot-time breakdown, firmware-to-firmware performance comparison, and network-based runtime monitoring for Zephyr RTOS, plus a beginner-friendly guide to existing Zephyr tracing and profiling tools. Unofficial, work in progress.

**Status:** early development. Boot-time breakdown, firmware comparison, and scheduling analysis work on `native_sim` over TCP, and thread monitoring works in QEMU. The metrics that Zephyr itself collects can be shown on both. A web dashboard shows all of this in a browser. The project has not run on real hardware yet. The [guide to existing tools](docs/guide/README.md) is available as a first draft.

## What it will do

| Feature | Question it answers |
|---|---|
| Boot-time breakdown | Which initialization step makes my device slow to start? |
| Firmware comparison | What got slower after this update? |
| Thread monitoring over TCP/IP | How much CPU and stack does each thread use, on a device without a debug probe? |
| Scheduling analysis | Why does my periodic thread run late? |
| Zephyr's own metrics | How do memory, CPU load, network statistics, and my own counters change? |
| Web dashboard | Can I see all of this in a browser? |
| History | How did the metrics change before I looked? |

Development starts on Zephyr's `native_sim` and QEMU, and moves to real hardware later. Timings measured on simulators do not represent the performance of real hardware.

## Existing tools

Zephyr already has good tools for many of these questions, and this project does not try to replace them. The metrics that Zephyr itself collects are read through its public APIs, not measured again. The [guide](docs/guide/README.md) helps you pick one and get started. For example, if you have a debug probe and want to watch threads, use [ZView](docs/guide/zview.md).

## Try it

This needs Linux or WSL2 with [Zephyr v4.5.1](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html) in `~/zephyrproject`.

```sh
# Terminal 1: build and run the demo app
cd ~/zephyrproject && source .venv/bin/activate
west build -b native_sim -d ~/zri-demo <repository>/target/app
~/zri-demo/zephyr/zephyr.exe

# Terminal 2: show how it booted
cd <repository>/host
python3 -m zri boot 127.0.0.1 --elf ~/zri-demo/zephyr/zephyr.exe
```

This lists every initialization step with its time and result. Add `--by-time` to see the slowest first. The demo shows 0 ms for every step, because time does not advance on `native_sim` while normal code runs. Steps that ran before the clock could be trusted show `not measurable` instead of a time.

To find out what got slower after an update, save the boot of each firmware and compare the two files:

```sh
# With the old firmware running
python3 -m zri boot 127.0.0.1 --elf ~/zri-demo/zephyr/zephyr.exe --save ~/old.json
# After you rebuild and start the new firmware
python3 -m zri boot 127.0.0.1 --elf ~/zri-demo/zephyr/zephyr.exe --save ~/new.json
python3 -m zri compare ~/old.json ~/new.json
```

The largest slowdown comes first. `compare` exits with 3 when a time grew by more than both 10% and 1 ms, so a CI job can fail on it. Change the limits with `--limit-percent` and `--limit-ms`. It also exits with 3 when the old firmware called `zri_app_ready()` and the new one had not called it by the time you saved its boot. Wait until the application is ready before you run `boot --save`.

To watch the threads, run the demo app in QEMU, because stack use has no meaning on `native_sim`. Stop the `native_sim` demo first: both use port 4243.

```sh
# Terminal 1: build and run the demo app in QEMU (leave with Ctrl+A, then X)
west build -b qemu_x86 -d ~/zri-qemu <repository>/target/app
west build -d ~/zri-qemu -t run

# Terminal 2: show the CPU and stack use of each thread
python3 -m zri threads 127.0.0.1
```

The table is updated every second, with the thread that used the CPU most at the top. `STACK LOW` marks a thread that has used more than 80% of its stack; change the limit with `--stack-limit`. In your own firmware, turn the report on with `CONFIG_ZRI_THREADS=y`. If a thread never pauses, also raise the priority of the agent with `CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE=y` and `CONFIG_ZRI_AGENT_PRIORITY`. Otherwise the agent cannot run, and nothing is shown.

To see the metrics that Zephyr itself collects, use `metrics`. It works with both demos, but `native_sim` has no CPU load, and its network counters stay at 0:

```sh
python3 -m zri metrics 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

It shows the use of each heap and memory slab, the load of each CPU, the network statistics, and the values that your application and the drivers register with Zephyr's [statistics module](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/include/zephyr/stats/stats.h). `CHANGE` is the difference from one second before. `--elf` gives heaps and slabs their names. For `native_sim`, name `zephyr.exe` instead.

In your own firmware, set `CONFIG_ZRI_METRICS=y` and turn on what you want Zephyr to collect. [prj.conf](target/app/prj.conf) of the demo turns on everything. The command names the options for whatever the firmware does not collect. The network statistics include the connection of this tool itself, about 2 KB per second for the metrics.

To find out why a periodic thread runs late, record what the firmware does. This works with both demos:

```sh
python3 -m zri trace 127.0.0.1 --save ~/trace --zephyr ~/zephyrproject/zephyr
python3 -m zri intervals ~/trace main --zephyr ~/zephyrproject/zephyr
```

`trace` records for one second (change this with `--ms`) and saves a folder. Open `trace.json` from it at [ui.perfetto.dev](https://ui.perfetto.dev) to see every thread and interrupt on a timeline. `intervals` shows the shortest, average, and longest time between the starts of a thread, and what ran while the thread waited for the longest one. The demo's `main` thread wakes up every 100 ms.

In your own firmware, set `CONFIG_TRACING=y`, `CONFIG_TRACING_CTF=y`, `CONFIG_TRACING_SYNC=y`, and `CONFIG_ZRI_TRACE=y`. `--zephyr` must point to the Zephyr version that the firmware was built with. The recording stays in RAM until it ends, so its length depends on `CONFIG_ZRI_TRACE_BUFFER_SIZE`. If the buffer fills up too early, leave out events that you do not need, for example with `CONFIG_TRACING_SYSCALL=n`: every character that is logged to a UART makes two of them. Each thread needs more stack while recording, up to 172 bytes more in QEMU. Check with `threads` that yours have room.

To watch the target in a browser, use `serve`. The archives under [Releases](https://github.com/sa-kei728/zephyr-runtime-inspector/releases) contain the page and need only Python. In a clone of this repository, build the page once with Node.js 22 or later, as [web/README.md](web/README.md) says.

```sh
python3 -m zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

Open the address that it prints, `http://127.0.0.1:8243/`. The page is updated every second. It shows the CPU load, the memory, the statistics, and the threads, and how each value changed in the last ten minutes. You can also save a boot, compare it with that of the running firmware, and record a trace. The page forgets these ten minutes when you reload it. `serve` keeps one connection to the target, however many pages are open, and connects again when the target restarts.

`serve` also keeps the metrics and the threads in a file, so that you can look back later. The History screen shows each run of the target, from one start to the next, with the times without data. The file is `~/.local/share/zri/history.sqlite`, or `%LOCALAPPDATA%\zri\history.sqlite` on Windows. It grows up to 1 GB, which is about 30 days of the demo, and then the oldest data is deleted. Change this with `--history` and `--history-limit`, or turn it off with `--no-history`.

Your own programs can get the same data in JSON, also without the page:

```sh
curl http://127.0.0.1:8243/api/metrics
```

`/api/target`, `/api/boot`, `/api/threads`, and `/api/metrics` return the latest data. The [specification](docs/features/F08-backend.md) (Japanese) lists everything, including how to compare two boots and record a trace. `/api/history` returns [what was saved](docs/features/F10-history.md). `serve` accepts connections only from the same computer. The target serves one host at a time, so stop `serve` before you use the other commands.

`python3 -m zri watch 127.0.0.1` checks the connection by showing a message every second. Every command that connects gives up when the target is silent for 10 seconds; change this with `--timeout`.

The connection has no authentication and no encryption. Anyone who can reach the port can read the reports and start recordings, so enable the agent only in development builds, on a network you trust.

The `python3 -m zri` commands also run on Windows, with Python 3.12 or later. Start them with `py -m zri` or `python -m zri`, depending on how you installed Python. Building the firmware still needs Linux or WSL2.

Despite its name, `zephyr.exe` is a Linux executable (ELF). Zephyr uses this name for `native_sim` builds. The `zephyr.elf` next to it is an intermediate file and cannot be run.

## Development

The checks need Python 3.12 or later and no other packages. Tests that run the demo app also need the Zephyr environment above, and are skipped without it.

```sh
python3 scripts/check_docs.py          # requirements, features, tests, and links agree
python3 -m unittest discover tests     # tests
```

The dashboard has its own checks, which need Node.js. See [web/README.md](web/README.md).

GitHub Actions runs all of them for every pull request and on `main`. The tests that need no Zephyr run on Windows too.

## Documentation

- [Guide to existing tools](docs/guide/README.md)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [AGENTS.md](AGENTS.md): instructions for coding agents

The working documents are in Japanese only: [status](docs/STATUS.md), [requirements](docs/requirements.md), [architecture](docs/architecture.md), [feature specifications](docs/features/), and [decisions](docs/decisions.md).

## License

[Apache License 2.0](LICENSE)

This is an unofficial project. It is not affiliated with or endorsed by the Zephyr Project or The Linux Foundation. Zephyr is a registered trademark of The Linux Foundation.
