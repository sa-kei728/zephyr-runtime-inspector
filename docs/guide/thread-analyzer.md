# Thread Analyzer

[日本語](../ja/guide/thread-analyzer.md) | [Back to the guide](README.md)

Thread Analyzer is part of Zephyr. It prints the stack and CPU usage of every thread to the console. You can use it without changing your code.

> Taken from the official documents of Zephyr v4.5.1. We have not run these commands ourselves yet.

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

To use it in your own application, add the same options to `prj.conf`. `CONFIG_QEMU_ICOUNT=n` is only for QEMU.

## Read the result

```text
thread_a            : STACK: unused 648 usage 376 / 1024 (36 %); CPU: 9 %
```

This thread has used up to 376 of its 1024 bytes of stack, and 9% of the CPU.

- The stack value is the **highest usage so far**. Run the heavy parts of your application before you trust it.
- A high value for the `thread_analyzer` thread is the tool's own usage. If it is close to 100%, raise `CONFIG_THREAD_ANALYZER_AUTO_STACK_SIZE`.

## Next step

- To see more detail without adding work to the target, use [ZView](zview.md).
- To find out why a thread uses the CPU at a bad time, use [Tracing](tracing.md).

Official document: [Thread analyzer](https://docs.zephyrproject.org/4.5.0/services/debugging/thread-analyzer.html)
