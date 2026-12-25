# Zephyr Runtime Inspector

[日本語](README.ja.md)

> Boot-time breakdown, firmware-to-firmware performance comparison, and network-based runtime monitoring for Zephyr RTOS, plus a beginner-friendly guide to existing Zephyr tracing and profiling tools. Unofficial, work in progress.

**Status:** early development. Boot-time breakdown and firmware comparison work on `native_sim` over TCP, and thread monitoring works in QEMU. The project has not run on real hardware yet. The [guide to existing tools](docs/guide/README.md) is available as a first draft.

## What it will do

| Feature | Question it answers |
|---|---|
| Boot-time breakdown | Which initialization step makes my device slow to start? |
| Firmware comparison | What got slower after this update? |
| Thread monitoring over TCP/IP | How much CPU and stack does each thread use, on a device without a debug probe? |
| Scheduling analysis | Why does my periodic thread run late? |

Development starts on Zephyr's `native_sim` and QEMU, and moves to real hardware later. Timings measured on simulators do not represent the performance of real hardware.

## Existing tools

Zephyr already has good tools for many of these questions, and this project does not try to replace them. The [guide](docs/guide/README.md) helps you pick one and get started. For example, if you have a debug probe and want to watch threads, use [ZView](docs/guide/zview.md).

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

The table is updated every second, with the thread that used the CPU most at the top. `STACK LOW` marks a thread that has used more than 80% of its stack; change the limit with `--stack-limit`. In this demo, Zephyr's own `logging` thread is just over it. In your own firmware, turn the report on with `CONFIG_ZRI_THREADS=y`. If a thread never pauses, also raise the priority of the agent with `CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE=y` and `CONFIG_ZRI_AGENT_PRIORITY`. Otherwise the agent cannot run, and nothing is shown.

`python3 -m zri watch 127.0.0.1` checks the connection by showing a message every second.

Despite its name, `zephyr.exe` is a Linux executable (ELF). Zephyr uses this name for `native_sim` builds. The `zephyr.elf` next to it is an intermediate file and cannot be run.

## Development

The checks need Python 3.12 or later and no other packages. Tests that run the demo app also need the Zephyr environment above, and are skipped without it.

```sh
python3 scripts/check_docs.py          # requirements, features, tests, and links agree
python3 -m unittest discover tests     # tests
```

## Documentation

- [Guide to existing tools](docs/guide/README.md)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [AGENTS.md](AGENTS.md): instructions for coding agents

The working documents are in Japanese only: [status](docs/STATUS.md), [requirements](docs/requirements.md), [architecture](docs/architecture.md), [feature specifications](docs/features/), and [decisions](docs/decisions.md).

## License

[Apache License 2.0](LICENSE)

This is an unofficial project. It is not affiliated with or endorsed by the Zephyr Project or The Linux Foundation. Zephyr is a registered trademark of The Linux Foundation.
