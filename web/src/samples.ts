// Answers of zri serve for the tests.

import type { Answers, Boot, Comparison, Metrics, Target, Threads } from "./api.ts";

export const NOON = Date.parse("2026-12-26T12:00:00Z");

export const at = (seconds: number) => new Date(NOON + seconds * 1000).toISOString();

export const TARGET: Target = {
  address: "127.0.0.1:4243",
  state: "connected",
  error: null,
  elf_error: null,
  firmware: { fw: "1.2.3", board: "frdm_mcxn947", zephyr: "4.5.1", can_trace: true },
  updated: at(0),
  uptime_ms: 5000,
  gaps: [],
};

const off = (needs: string) => ({ collected: false, needs, items: [] });

export const METRICS: Metrics = {
  updated: at(0),
  lost_slabs: 0,
  heaps_full: false,
  sources: {
    cpu: { collected: true, needs: null, items: [{ cpu: 0, percent: 10 }] },
    heap: {
      collected: true,
      needs: null,
      items: [{ id: "0x1000", name: "demo_heap", used: 100, free: 300, most_used: 200 }],
    },
    slab: { collected: true, needs: null, items: [] },
    stats: off("CONFIG_STATS=y"),
    net: {
      collected: true,
      needs: null,
      items: [
        {
          id: "0x1",
          name: "eth0",
          values: [
            { name: "bytes_sent", value: 1500, change: 500 },
            { name: "errors", value: 0, change: 0 },
          ],
        },
      ],
    },
  },
};

export const THREADS: Threads = {
  updated: at(0),
  lost: 0,
  threads: [
    { id: "0x10", name: "worker", priority: 5, cpu_percent: 25, stack_size: 1000, stack_used: 801 },
    { id: "0x20", name: "idle", priority: 15, cpu_percent: 75, stack_size: 1000, stack_used: 800 },
    { id: "0x30", name: "odd", priority: -2, cpu_percent: null, stack_size: 1000, stack_used: null },
  ],
};

export function answers(seconds: number, load = 10, target: Partial<Target> = {}): Answers {
  const updated = at(seconds);
  const cpu = { ...METRICS.sources.cpu, items: [{ cpu: 0, percent: load }] };
  return {
    target: { ...TARGET, updated, ...target },
    threads: { data: { ...THREADS, updated }, missing: null },
    metrics: { data: { ...METRICS, updated, sources: { ...METRICS.sources, cpu } }, missing: null },
  };
}

const ORIGIN = { time: at(0), fw: "1.2.3", board: "frdm_mcxn947", zephyr: "4.5.1" };

export const BOOT: Boot = {
  ...ORIGIN,
  lost: 0,
  main_ms: 10,
  ready_ms: null,
  counted_from_step: 2,
  steps: [
    { level: "PRE_KERNEL_1", function: "uart_init", device: "uart@40", ms: null, result: 0 },
    { level: "POST_KERNEL", function: "fast_init", device: null, ms: 1, result: 0 },
    { level: "POST_KERNEL", function: "slow_init", device: null, ms: 5, result: -5 },
  ],
  result: { format: 1 },
};

export const COMPARISON: Comparison = {
  old: ORIGIN,
  new: { ...ORIGIN, fw: "1.3.0" },
  warnings: [],
  worse: false,
  no_longer_ready: false,
  reached: [
    { name: "main()", old_ms: 10, new_ms: 10, increase_ms: 0, slower: false },
    { name: "ready", old_ms: null, new_ms: 20, increase_ms: null, slower: false },
  ],
  changed: [],
  not_comparable: [],
  same_time: 3,
  added: [],
  removed: [],
  results: [],
};
