# Thread Analyzer

[日本語](../ja/guide/thread-analyzer.md) | [Back to the guide](README.md)

Thread Analyzer is part of Zephyr. It prints the stack and CPU usage of every thread to the console. You can use it without changing your code.

> Taken from the official documents of Zephyr v4.5.1. We ran the commands in QEMU on 2026-12-26, but not on real hardware.

## Good for

- Checking whether each thread's stack is the right size
- Finding the thread that uses the most CPU

It does not work on `native_sim`. Use QEMU or real hardware.

## Try it

Run this in the `zephyr` folder of your workspace. It builds a sample and prints the result every 5 seconds.

```sh
west build -p -b qemu_x86 samples/synchronization -- \
  -DCONFIG_QEMU_ICOUNT=n -DCONFIG_THREAD_ANALYZER=y \
  -DCONFIG_THREAD_ANALYZER_USE_PRINTK=y -DCONFIG_THREAD_ANALYZER_AUTO=y \
  -DCONFIG_THREAD_ANALYZER_AUTO_INTERVAL=5
west build -t run
```

The lines of the sample itself appear in between. To leave QEMU, press `Ctrl+A`, then `X`.

To use it in your own application, add the same options to `prj.conf`. `CONFIG_QEMU_ICOUNT=n` is only for QEMU.

## Read the result

```text
 thread_a            : STACK: unused  640 usage  384 / 1024 ( 37 %); CPU:   8 %
                     : Total CPU cycles used: 90214068
```

This thread has used up to 384 of its 1024 bytes of stack, and 8% of the CPU.

- The stack value is the **highest usage so far**. Run the heavy parts of your application before you trust it.
- `thread_analyzer` is the tool itself, `idle` is the time when nothing else ran, and `ISR0` is the stack for interrupts.
- Look at the stack of `thread_analyzer` too. If it is close to 100%, raise `CONFIG_THREAD_ANALYZER_AUTO_STACK_SIZE`.

## Next step

- To see more detail without adding work to the target, use [ZView](zview.md).
- To find out why a thread uses the CPU at a bad time, use [Tracing](tracing.md).

Official document: [Thread analyzer](https://docs.zephyrproject.org/4.5.0/services/debugging/thread-analyzer.html)
