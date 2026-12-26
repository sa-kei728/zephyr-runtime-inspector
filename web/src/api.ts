// What zri serve answers. docs/features/F08-backend.md describes it.

export interface Gap {
  start: string;
  end: string | null; // null: not over yet
  restarted: boolean | null; // null: not known yet
}

export interface Target {
  address: string | null; // null: none has been chosen
  state: "no_target" | "disconnected" | "connected" | "recording";
  error: string | null;
  elf_error: string | null;
  firmware: { fw: string; board: string; zephyr: string; can_trace: boolean } | null;
  updated: string | null;
  uptime_ms: number | null;
  gaps: Gap[];
}

export interface Thread {
  id: string;
  name: string;
  priority: number;
  cpu_percent: number | null;
  stack_size: number;
  stack_used: number | null;
}

export interface Threads {
  updated: string;
  lost: number;
  threads: Thread[];
}

export interface Load {
  cpu: number;
  percent: number | null;
}

export interface Memory {
  id: string;
  name: string;
  used: number | null;
  free: number | null;
  most_used: number | null;
}

export interface Counter {
  name: string;
  value: number | null;
  change: number | null;
}

export interface Group {
  id: string;
  name: string;
  values: Counter[];
}

export interface Source<Item> {
  collected: boolean;
  needs: string | null; // the options that turn it on
  items: Item[];
}

export interface Metrics {
  updated: string;
  lost_slabs: number;
  heaps_full: boolean;
  sources: {
    cpu: Source<Load>;
    heap: Source<Memory>;
    slab: Source<Memory>;
    stats: Source<Group>;
    net: Source<Group>;
  };
}

// Either the data, or why there is none.
export type Answer<Data> = { data: Data; missing: null } | { data: null; missing: string };

export interface Answers {
  target: Target;
  threads: Answer<Threads>;
  metrics: Answer<Metrics>;
}

export interface Step {
  level: string;
  function: string;
  device: string | null;
  ms: number | null; // null: not measurable
  result: number; // 0: success
}

export interface Origin {
  time: string;
  fw: string;
  board: string;
  zephyr: string;
}

export interface Boot extends Origin {
  lost: number;
  main_ms: number | null;
  ready_ms: number | null;
  counted_from_step: number | null; // starts at 1
  steps: Step[];
  result: object | null; // what boot --save writes. null: zri serve has no ELF file
}

export interface TimeChange {
  name: string;
  old_ms: number | null;
  new_ms: number | null;
  increase_ms: number | null;
  slower: boolean;
}

export interface Comparison {
  old: Origin;
  new: Origin;
  warnings: string[];
  worse: boolean;
  no_longer_ready: boolean;
  reached: TimeChange[];
  changed: TimeChange[];
  not_comparable: TimeChange[];
  same_time: number;
  added: Step[];
  removed: Step[];
  results: { name: string; old: number; new: number }[];
}

export interface Trace {
  state: "none" | "requested" | "recording" | "converting" | "ready" | "failed";
  cannot_start: string | null; // why no trace can be recorded now
  ms?: number;
  events?: number;
  lost?: number;
  error?: string | null;
}

// What zri serve has kept. docs/features/F10-history.md describes it.

export interface PastRun {
  run: number;
  address: string;
  fw: string;
  board: string;
  zephyr: string;
  start: string;
  end: string;
  goes_on: boolean;
}

export interface Kept {
  file: string;
  size_bytes: number;
  limit_bytes: number;
  error: string | null; // why nothing can be saved now
  runs: PastRun[]; // the latest first
}

export interface PastValue {
  source: "threads" | "cpu" | "heap" | "slab" | "stats" | "net";
  id: string;
  name: string;
  field: string;
}

export interface PastRunDetails extends PastRun {
  interval_ms: number | null;
  gaps: { start: string; end: string; reason: string }[];
  values: PastValue[];
}

export interface PastPoints {
  points: { time_ms: number; average: number; low: number; high: number; starts_segment: boolean }[];
}

export const TRACE_FILE = "/api/trace/file";

async function request<Data>(name: string, options: RequestInit): Promise<Answer<Data>> {
  const response = await fetch(`/api/${name}`, options);
  const answer = await response.json();
  return response.ok ? { data: answer, missing: null } : { data: null, missing: answer.error };
}

export function get<Data>(name: string, signal: AbortSignal): Promise<Answer<Data>> {
  return request(name, { signal });
}

export async function post<Data>(name: string, body: object): Promise<Answer<Data>> {
  try {
    return await request(name, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    return { data: null, missing: "zri serve does not answer" };
  }
}

/** Ask for everything that the page follows. Throws when zri serve does not answer. */
export async function ask(signal: AbortSignal): Promise<Answers> {
  // First the target, so that its name never stands over values of the one before.
  const target = await get<Target>("target", signal);
  if (target.data === null) throw new Error(target.missing);
  const [threads, metrics] = await Promise.all([get<Threads>("threads", signal), get<Metrics>("metrics", signal)]);
  return { target: target.data, threads, metrics };
}
