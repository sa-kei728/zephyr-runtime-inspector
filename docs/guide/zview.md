# ZView

[日本語](../ja/guide/zview.md) | [Back to the guide](README.md)

[ZView](https://github.com/wkhadgar/zview) shows threads and kernel objects live in your terminal, like `htop` for Zephyr. It reads the target's memory through a debug probe, so you add no code to the firmware.

> Taken from the ZView README (v0.34.0) and the official documents. We ran the steps for QEMU on 2026-12-26. Nobody has run the steps for a debug probe yet.

## Good for

- Watching the CPU and stack usage of each thread
- Watching heaps, semaphores, mutexes, message queues, work queues, and timers
- Recording a session and looking at it later without the hardware

You need a debug probe supported by J-Link, pyOCD, or nrfutil, or a GDB server such as QEMU.

## Try it

1. Create `zephyr/submanifests/zview.yaml` in your workspace:

   ```yaml
   manifest:
     projects:
       - name: zview
         url: https://github.com/wkhadgar/zview
         revision: v0.34.0
         path: modules/tools/zview
         west-commands: scripts/west-commands.yml
   ```

2. Fetch ZView.

   ```sh
   west update zview
   ```

3. Build an application and look at it. The `zview` snippet turns on the options that ZView uses.

   **Without hardware**, use QEMU. Run this in the `zephyr` folder of your workspace:

   ```sh
   # Terminal 1: build a sample, and start QEMU with a GDB server
   west build -p -b qemu_x86 -S zview samples/synchronization
   west debugserver

   # Terminal 2
   west zview live -r gdb -t localhost:1234
   ```

   The sample starts only when ZView connects, so the first list can be empty. If you see `No threads found in the kernel`, press `R` (capital). `r`, which the screen suggests, did not help when we tried it. QEMU accepts only one connection at a time. To leave QEMU, press `Ctrl+A`, then `X`.

   **With a debug probe**, ZView finds the probe and the target in the build folder:

   ```sh
   west build -p -b <board> -S zview <app>
   west flash
   west zview
   ```

In ZView, press `?` for help, `Enter` for details, and `k` for kernel objects. Press `q` twice to quit.

## Read the result

- Values are samples. Anything that starts and ends between two samples does not appear.
- The `idle` thread is not listed.
- Kernel objects created at run time are not listed. Only objects defined statically, for example with `K_MUTEX_DEFINE`, appear.
- With a GDB server, the target stops briefly at each read.

## Next step

- To keep a record, close ZView and use `record`. Do this after ZView has shown the threads once, or the record may have none. `replay` shows it later without the target, but still needs the build folder. With QEMU:

  ```sh
  west zview record -r gdb -t localhost:1234 -o rec.ndjson.gz --duration 30
  west zview replay -i rec.ndjson.gz
  ```

- To see what happens between samples, use [Tracing](tracing.md).

Official documents: [ZView README](https://github.com/wkhadgar/zview), [ZView in the Zephyr documentation](https://docs.zephyrproject.org/latest/develop/manifest/external/zview.html)
