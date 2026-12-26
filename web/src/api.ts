// What zri serve answers. docs/features/F08-backend.md describes it.

export interface Gap {
  start: string;
  end: string | null; // null: not over yet
  restarted: boolean | null; // null: not known yet
}

export interface Target {
  address: string;
  state: "disconnected" | "connected" | "recording";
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

async function get<Data>(name: string, signal: AbortSignal): Promise<Answer<Data>> {
  const response = await fetch(`/api/${name}`, { signal });
  const answer = await response.json();
  return response.ok ? { data: answer, missing: null } : { data: null, missing: answer.error };
}

/** Ask for everything that the page follows. Throws when zri serve does not answer. */
export async function ask(signal: AbortSignal): Promise<Answers> {
  const [target, threads, metrics] = await Promise.all([
    get<Target>("target", signal),
    get<Threads>("threads", signal),
    get<Metrics>("metrics", signal),
  ]);
  if (target.data === null) throw new Error(target.missing);
  return { target: target.data, threads, metrics };
}
