# Zephyr Runtime Inspector

[日本語](README.ja.md)

> Boot-time breakdown, firmware-to-firmware performance comparison, and network-based runtime monitoring for Zephyr RTOS, plus a beginner-friendly guide to existing Zephyr tracing and profiling tools. Unofficial, work in progress.

**Status:** early development. Everything below works on Zephyr's simulators, `native_sim` and QEMU. It has not run on real hardware yet.

![The Overview screen of the dashboard: the load of the CPU over the last minute, the fullest memory, and the busiest threads](docs/images/dashboard-overview.png)

*The demo app in QEMU. Values from a simulator do not represent the performance of real hardware.*

## Quick Start

See the demo in your browser, without any hardware. You need Linux or WSL2 with Python 3.12 or later, and [Zephyr v4.5.1 with its SDK](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html) in `~/zephyrproject`.

**Terminal 1: the board side.** Build the demo app, and run it in QEMU:

```sh
git clone --branch v0.2.0 https://github.com/sa-kei728/zephyr-runtime-inspector.git ~/zri-quickstart
cd ~/zephyrproject && source .venv/bin/activate
west build -b qemu_x86 -d ~/zri-qemu ~/zri-quickstart/target/app
west build -d ~/zri-qemu -t run
```

**Terminal 2: the host side.** Download the release, and start the dashboard:

```sh
cd ~/zri-quickstart
curl -LO https://github.com/sa-kei728/zephyr-runtime-inspector/releases/download/v0.2.0/zri-v0.2.0.zip
python3 -m zipfile -e zri-v0.2.0.zip .
cd zri-v0.2.0
python3 -m zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

Open <http://127.0.0.1:8243/>. With WSL2, a browser on Windows works too.

To stop, press Ctrl+C in terminal 2, and Ctrl+A and then X in terminal 1.

## What it does

| Feature | Question it answers | Screen | Command |
|---|---|---|---|
| Boot-time breakdown | Which initialization step makes my device slow to start? | Boot | `boot` |
| Firmware comparison | What got slower after this update? | Boot | `compare` |
| Thread monitoring | How much CPU and stack does each thread use, on a device without a debug probe? | Threads | `threads` |
| Zephyr's own metrics | How do memory, CPU load, network statistics, and my own counters change? | Metrics | `metrics` |
| Scheduling analysis | Why does my periodic thread run late? | Trace | `trace`, `intervals` |
| History | How did the metrics change before I looked? | History | `serve` |

| Threads | Boot | History |
|---|---|---|
| [![The Threads screen: CPU, priority, and stack use of each thread](docs/images/dashboard-threads.png)](docs/images/dashboard-threads.png) | [![The Boot screen: the time of each initialization step, the slowest first](docs/images/dashboard-boot.png)](docs/images/dashboard-boot.png) | [![The History screen: the runs of the target, and one value over time](docs/images/dashboard-history.png)](docs/images/dashboard-history.png) |

There is no photo of a real board yet, because none has run this. The [host side](docs/host.md) shows the output of the commands too.

Zephyr already has good tools for many of these questions, and this project does not try to replace them. The [guide to existing tools](docs/guide/README.md) helps you pick one. For example, if you have a debug probe and want to watch threads, use [ZView](docs/guide/zview.md).

## Two sides

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
  subgraph host["Host side: your computer"]
    browser["Browser"] -- "HTTP, this computer only" --> zri["python3 -m zri<br>(Python)"]
  end
  subgraph board["Board side: your firmware"]
    agent["ZRI agent<br>(Zephyr module, C)"] --- app["Your application"]
  end
  zri -- "TCP port 4243" --> agent
```

| | Board side | Host side |
|---|---|---|
| What it is | The firmware, on a board or in a simulator | The computer that you look at it with |
| What you need | Linux or WSL2, Zephyr v4.5.1 and its SDK | Python 3.12 or later, and a browser |
| What you do | 1. Add the module to your application<br>2. Turn on what to report<br>3. Give the firmware an IP address<br>4. Build it, and run it | 1. Unpack a [release](https://github.com/sa-kei728/zephyr-runtime-inspector/releases)<br>2. Run `python3 -m zri serve ADDRESS`<br>3. Open the page |
| Details | **[Board side](docs/board.md)** | **[Host side](docs/host.md)** |

The connection has no authentication and no encryption. Enable the agent only in development builds, on a network you trust.

## Supported environments

*Tested* means that a test or a person ran it. *Builds only* means that nobody has run it yet.

**Board side.** Zephyr v4.5.1 with SDK 1.0.1, on Ubuntu 24.04 (also in WSL2). The connection is TCP over IPv4.

| Board | State | Boot, comparison | Threads | Metrics | Trace |
|---|---|---|---|---|---|
| `qemu_x86` | Tested | Yes | Yes | Yes | Yes |
| `native_sim` | Tested | Yes, but code takes 0 ms | No | No CPU load, network counters stay 0 | Yes |
| `qemu_cortex_m3` | Tested with the apps in `tests/`, not with the demo | Yes | Yes | Not tested | Not tested |
| `frdm_mcxn947/mcxn947/cpu0` | Builds only | - | - | - | - |
| Other boards | Not tested | - | - | - | - |

Not supported: recording a trace on firmware that uses several CPUs (`CONFIG_SMP`).

**Host side.**

| Item | Tested | Not tested |
|---|---|---|
| Operating system | Ubuntu 24.04 (also in WSL2), Windows 11, Windows Server 2025 | macOS, other Linux distributions |
| Python | 3.12. No other packages are needed | 3.13 and later, which should work |
| Browser | Chromium | Firefox, Safari |
| Node.js, only to build the page yourself | 26 | 22 to 25, which should work |

## Development

The checks need Python 3.12 or later and no other packages. Tests that run the demo app also need Zephyr as above, and are skipped without it.

```sh
python3 scripts/check_docs.py          # requirements, features, tests, and links agree
python3 -m unittest discover tests     # tests
```

The dashboard has its own checks, which need Node.js. See [web/README.md](web/README.md). GitHub Actions runs all of them for every pull request and on `main`. The tests that need no Zephyr run on Windows too.

## Documentation

- [Board side](docs/board.md) and [host side](docs/host.md): how to use this tool
- [Guide to existing tools](docs/guide/README.md)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [AGENTS.md](AGENTS.md): instructions for coding agents

The working documents are in Japanese only: [status](docs/STATUS.md), [requirements](docs/requirements.md), [architecture](docs/architecture.md), [feature specifications](docs/features/), and [decisions](docs/decisions.md).

## License

[Apache License 2.0](LICENSE)

This is an unofficial project. It is not affiliated with or endorsed by the Zephyr Project or The Linux Foundation. Zephyr is a registered trademark of The Linux Foundation.
