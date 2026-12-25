# ZView

[日本語](../ja/guide/zview.md) | [Back to the guide](README.md)

[ZView](https://github.com/wkhadgar/zview) shows threads and kernel objects live in your terminal, like `htop` for Zephyr. It reads the target's memory through a debug probe, so you add no code to the firmware.

> Taken from the ZView README (v0.34.0) and the official documents. We have not run these commands ourselves yet.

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

2. Fetch ZView, then build and flash your application. The `zview` snippet turns on the options that ZView uses.

   ```sh
   west update zview
   west build -p -b <board> -S zview <app>
   west flash
   west zview
   ```

In the terminal, press `?` for help, `Enter` for details, and `k` for kernel objects.

## Read the result

- Values are samples. Anything that starts and ends between two samples does not appear.
- The `idle` thread is not listed.
- Kernel objects created at run time are not listed. Only objects defined statically, for example with `K_MUTEX_DEFINE`, appear.
- With a GDB server, the target stops briefly at each read.

## Next step

- To keep a record, use `west zview record` and `west zview replay`.
- To see what happens between samples, use [Tracing](tracing.md).

Official documents: [ZView README](https://github.com/wkhadgar/zview), [ZView in the Zephyr documentation](https://docs.zephyrproject.org/latest/develop/manifest/external/zview.html)
