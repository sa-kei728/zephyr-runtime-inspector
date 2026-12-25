# Zephyr Runtime Inspector

[日本語](README.ja.md)

> Boot-time breakdown, firmware-to-firmware performance comparison, and network-based runtime monitoring for Zephyr RTOS, plus a beginner-friendly guide to existing Zephyr tracing and profiling tools. Unofficial, work in progress.

**Status:** planning. The tool itself does not exist yet. The [guide to existing tools](docs/guide/README.md) is available as a first draft.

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

## Development

The checks need Python 3.12 or later and no other packages.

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
