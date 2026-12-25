# Guide to Existing Zephyr Tools

[日本語](../ja/guide/README.md)

Zephyr has many tools for looking inside a running system, and each one has different requirements. Start from what you want to know.

> The commands in this guide come from the official documents of Zephyr v4.5.1 and of each tool. We ran them on WSL2 with `native_sim` and QEMU on 2026-12-26. Nobody has run the steps for real hardware yet, and each page says which ones they are.

## Pick a tool

| I want to know | Tool | What you need |
|---|---|---|
| Whether a thread is about to run out of stack | [Thread Analyzer](thread-analyzer.md) | A console. Does not work on `native_sim` |
| What threads, heaps, and mutexes are doing right now | [ZView](zview.md) | A debug probe, or QEMU |
| When each thread ran, and what it was waiting for | [Tracing](tracing.md) | `native_sim`, or a way to get the trace out of the device |
| The order in which drivers are initialized | `west build -t initlevels` | Only a finished build |

If you have no hardware at hand, start with [Tracing](tracing.md). You can try it on your PC with `native_sim`.

## Two ways of looking

- **Sampling** looks at the state at intervals. It is easy to read and good for finding threads that use too much stack or CPU. It misses anything that happens between two looks. Thread Analyzer and ZView work this way.
- **Tracing** records every event with a timestamp. It shows why something was late, but it produces a lot of data and adds work to the target.

A common order is to find the suspicious thread by sampling, then use tracing to find the reason.

## Other tools

These are not covered here yet.

| Tool | Notes |
|---|---|
| [SEGGER SystemView](https://www.segger.com/products/development-tools/systemview/) | Timeline viewer that uses SEGGER RTT. Built into Zephyr as the `rtt-tracing` snippet |
| [Percepio View and Tracealyzer](https://docs.zephyrproject.org/4.5.0/services/tracing/index.html) | Timeline viewers. View is free of charge and works with snapshots; Tracealyzer is the paid version with streaming |
| [zTracer](https://github.com/qualcomm-zephyr/zephyr-tracer) | Profiler and dashboard that uses CTF traces over UART. Its setup includes applying a patch to Zephyr |
