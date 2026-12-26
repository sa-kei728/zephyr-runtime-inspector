---
name: firmware-build
description: Rules for building Zephyr firmware and running the Target tests without using up the memory of the computer. Use before you start more than one west build at a time, run the whole test suite or several test files at once, write a script that builds or measures firmware, add a build to a test, or change how the tests or GitHub Actions build. Also when WSL2 stops, a compiler is killed, or a build is slow.
---

# Build firmware

Each `west build` starts as many compilers as the computer has CPUs, and knows nothing of other builds. On 2026-12-26, all test files at once started about 30 builds, used up the 16 GB of WSL2, and Linux killed its programs. WSL2 then kept stopping, also in tests that need little memory.

## Rules

1. **In a test, build only with `build()` of `tests/zephyr_target.py`.** It lets half as many builds as CPUs go on at a time, with 3 compilers each, in all processes of the computer together. Do not call `west build` in a test in another way, and do not raise the numbers without a measurement.
2. **In your own script or command, limit both numbers:** the builds at a time, and the compilers of each. Without the limit of `build()`, keep builds times compilers at the number of CPUs or below, and do not run it next to the tests:

   ```sh
   west build -o=-j3 -b qemu_x86 -d <folder> <app>
   ```

3. **Give each build its own folder**, on the Linux side (`~/` or `/tmp`), not in `/mnt/c`. Two builds in one folder at a time break each other. Delete only folders that you made. `~/zri-demo` and `~/zri-qemu` may belong to the user.
4. **Build once for each configuration.** Build in `setUpClass`, start the builds together with `ThreadPoolExecutor`, and share the result between tests. To see the effect of one change of the source, build again in the same folder: otherwise the paths differ too.
5. **Do not run browser tests, a benchmark, or a demo next to the builds.** They depend on time, and fail or give wrong numbers on a busy computer.

## Run all tests

`python3 -m unittest discover tests` runs one file after the other. This starts all files at the same time and is faster. The limit of `build()` makes it safe:

```sh
mkdir -p build/tests
ls tests/test_*.py | xargs -P 0 -I{} sh -c 'n=$(basename {}); python3 -m unittest discover -s tests -p $n > build/tests/$n.log 2>&1 || echo "FAILED: $n"'
grep -hE '^(Ran|OK|FAILED)' build/tests/*.log
```

`OK (skipped=...)` has not passed. If a test fails only in this way, run its file alone before you look for a cause in the code, and record a failure that you cannot explain in `docs/STATUS.md`.

## When WSL2 stops

`Wsl/Service/E_UNEXPECTED`, or a command that ends without its output, is not a result of the test.

1. Look for the reason: `dmesg | grep -iE 'out of memory|oom'`. The log is gone once the virtual machine ends.
2. Do not start the same command again at once. After such a failure, the virtual machine stopped again and again, until it was new. It ends by itself about a minute after the last program in it. Check on Windows that the process `vmmemWSL` is gone. `wsl --shutdown` also stops everything else in WSL2, such as Docker, so ask the user first.
3. Run the tests again from the start. Do not count results from before.

## Why this way

Six builds of `target/app` at a time, on 16 CPUs and 16 GB, without ccache:

| Limit | Time | Most compilers | Least memory left |
|---|---|---|---|
| None | 27.4 s | 106 | 8.7 GB |
| 6 builds, 3 compilers each | 28.2 s | 18 | 12.4 GB |
| 4 builds, 4 compilers each | 33.1 s | 16 | 12.7 GB |
| 3 builds, 6 compilers each | 32.7 s | 18 | 12.5 GB |
| 2 builds, 8 compilers each | 38.5 s | 16 | 13.3 GB |

A large part of a build is CMake, which uses one CPU. So many builds with few compilers are faster than the other way round. All 340 tests at once took 193 s with 5 builds at a time, and 166 s with 8, with 12.9 GB left. These are single runs.

Other ways, and when to look at them again:

- **One pool of jobs for all builds (jobserver).** Zephyr's own test runner, twister, does this. It is the better way, because a build that waits leaves its share to others. It needs Ninja 1.13 or later, and Ubuntu 24.04 has 1.11. Change to it when Ubuntu or the SDK brings that version.
- **ccache.** Zephyr v4.5.1 uses it only from version 4.12. Ubuntu 24.04 has 4.9, which Zephyr ignores: CMake prints `Found unsuitable version`. A newer one may save much time. The tests build in new folders, so it would also need `CCACHE_BASEDIR` and `CCACHE_NOHASHDIR`. Nobody has tried it here. Installing it changes the user's computer, so ask first.
- **More memory for WSL2** in `.wslconfig`. It moves the limit and does not remove it, and it takes memory from Windows. That is the user's choice.
- **`ninja -l`**, which looks at the load. The load rises only after the compilers have started, and it says nothing about memory.
