// What the page knows, and how each answer of zri serve changes it.

import { useEffect, useState } from "react";
import { ask, type Answer, type Answers, type Metrics, type Target, type Threads } from "./api.ts";
import { addSample, valuesOf, type Sample } from "./history.ts";

const INTERVAL_MS = 1000;
const TIMEOUT_MS = 5000;
// Browsers slow down pages that nobody looks at. After a longer pause than this, data may be missing.
const LONGEST_PAUSE_MS = 5000;

export interface Dashboard {
  backend: "starting" | "answering" | "silent";
  answeredAt: number; // ms since 1970
  target: Target | null;
  threads: Answer<Threads>;
  metrics: Answer<Metrics>;
  history: readonly Sample[];
  interrupted: boolean; // data may be missing since the last sample
}

const NOTHING_YET = { data: null, missing: "Waiting for the first data." };

export const START: Dashboard = {
  backend: "starting",
  answeredAt: 0,
  target: null,
  threads: NOTHING_YET,
  metrics: NOTHING_YET,
  history: [],
  interrupted: false,
};

export function receive(before: Dashboard, answers: Answers, now: number): Dashboard {
  const { target, threads, metrics } = answers;
  const isFlowing = target.state === "connected";
  const paused = before.answeredAt > 0 && now - before.answeredAt > LONGEST_PAUSE_MS;
  const interrupted = before.interrupted || paused || !isFlowing;
  const updated = metrics.data?.updated ?? threads.data?.updated;
  const history = updated
    ? addSample(before.history, Date.parse(updated), valuesOf(metrics.data, threads.data), interrupted, target.gaps)
    : before.history;
  return {
    backend: "answering",
    answeredAt: now,
    ...answers,
    history,
    interrupted: history === before.history ? interrupted : !isFlowing,
  };
}

export function hearNothing(before: Dashboard): Dashboard {
  return { ...before, backend: "silent", interrupted: true };
}

/** Whether the values on the page are those of now. */
export function isLive({ backend, target }: Dashboard): boolean {
  return backend === "answering" && target?.state === "connected";
}

/** Ask zri serve every second, as long as the page is open. */
export function useDashboard(): Dashboard {
  const [dashboard, setDashboard] = useState(START);
  useEffect(() => {
    const closed = new AbortController();
    let timer: number | undefined;
    const poll = async () => {
      const started = Date.now();
      try {
        const answers = await ask(AbortSignal.any([closed.signal, AbortSignal.timeout(TIMEOUT_MS)]));
        if (!closed.signal.aborted) setDashboard((before) => receive(before, answers, Date.now()));
      } catch {
        if (!closed.signal.aborted) setDashboard(hearNothing);
      }
      if (!closed.signal.aborted) timer = window.setTimeout(poll, INTERVAL_MS - (Date.now() - started));
    };
    void poll();
    return () => {
      closed.abort();
      window.clearTimeout(timer);
    };
  }, []);
  return dashboard;
}
