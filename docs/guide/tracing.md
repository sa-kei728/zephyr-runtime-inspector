# Tracing

[日本語](../ja/guide/tracing.md) | [Back to the guide](README.md)

Tracing records what the kernel does, such as thread switches, interrupts, and waiting on semaphores. You then look at the record as a timeline. This page uses CTF (Common Trace Format), which works without special hardware or paid tools.

> Taken from the official documents of Zephyr v4.5.1. We ran the commands on `native_sim` on 2026-12-26. We have not opened a trace in Trace Compass or on the Perfetto website, and have not tried real hardware.

## Good for

- Finding out why a thread ran late
- Seeing which thread or interrupt was running at a given moment

## Try it on your PC

You need Linux or WSL2. Run this in the `zephyr` folder of your workspace.

1. Build and run the sample. Stop it with `Ctrl+C` after a few seconds.

   ```sh
   west build -p -b native_sim samples/subsys/tracing/basic -- -DEXTRA_CONF_FILE=prj_native_ctf.conf
   ./build/zephyr/zephyr.exe
   ```

   The trace is saved as `channel0_0` in the current folder.

2. Put the trace next to the `metadata` file, which describes its format.

   ```sh
   mkdir -p ctf
   mv channel0_0 ctf/
   cp subsys/tracing/ctf/tsdl/metadata ctf/
   ```

3. View it in one of these ways.

   ```sh
   # In the terminal (press q to quit)
   ./scripts/tracing/trace_viewer.py ctf/channel0_0

   # In the browser: convert, then open trace.json at https://ui.perfetto.dev
   ./scripts/tracing/ctf2perfetto.py ctf/channel0_0 -o trace.json
   ```

[Trace Compass](https://eclipse.dev/tracecompass/) can open the `ctf` folder as it is.

## Read the result

Each row is a thread. In `trace_viewer.py`, the color shows its state.

| State | Meaning |
|---|---|
| Running | Using the CPU |
| Ready | Could run, but another thread is using the CPU |
| Blocked | Waiting for something, such as a mutex |
| Sleeping | Waiting for time to pass |

If a thread is late, look at the moment before it ran. If it was ready for a long time, a thread with higher priority was probably running. If it was blocked, check who held what it was waiting for.

On `native_sim`, time does not advance while normal code runs. Use it to learn the tools and see the order of events, not to measure durations.

## On real hardware

You need a way to get the trace out, for example UART, USB, or RAM read with a debugger. The [sample's README](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/samples/subsys/tracing/basic/README.rst) has a configuration for each. Tracing adds work to the target, so timings change slightly.

If the device is on a network, the [`trace` command](../host.md#why-a-thread-runs-late) of this project can get the trace out too. Nobody has tried it on real hardware yet.

Official document: [Tracing](https://docs.zephyrproject.org/4.5.0/services/tracing/index.html)
