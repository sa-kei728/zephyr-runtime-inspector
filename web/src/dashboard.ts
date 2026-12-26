// What the page knows, and how each answer of zri serve changes it.

import { useEffect, useState } from "react";
import { ask, get, type Answer, type Answers, type Metrics, type Target, type Threads } from "./api.ts";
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
  changes: number; // how often another target was chosen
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
  changes: 0,
};

export function receive(last: Dashboard, answers: Answers, now: number): Dashboard {
  const { target, threads, metrics } = answers;
  const isOther = last.target !== null && last.target.address !== target.address;
  const before = isOther ? { ...START, changes: last.changes + 1 } : last;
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
    changes: before.changes,
  };
}

export function hearNothing(before: Dashboard): Dashboard {
  return { ...before, backend: "silent", interrupted: true };
}

/** Whether the values on the page are those of now. */
export function isLive({ backend, target }: Dashboard): boolean {
  return backend === "answering" && target?.state === "connected";
}

/** Ask again every second, until the returned function is called. */
function poll<Data>(ask: (signal: AbortSignal) => Promise<Data>, take: (data: Data) => void, fail: () => void) {
  const closed = new AbortController();
  let timer: number | undefined;
  const next = async () => {
    const started = Date.now();
    try {
      const data = await ask(AbortSignal.any([closed.signal, AbortSignal.timeout(TIMEOUT_MS)]));
      if (!closed.signal.aborted) take(data);
    } catch {
      if (!closed.signal.aborted) fail();
    }
    if (!closed.signal.aborted) timer = window.setTimeout(next, INTERVAL_MS - (Date.now() - started));
  };
  void next();
  return () => {
    closed.abort();
    window.clearTimeout(timer);
  };
}

/** Follow the target as long as the page is open. */
export function useDashboard(): Dashboard {
  const [dashboard, setDashboard] = useState(START);
  useEffect(
    () =>
      poll(
        ask,
        (answers) => setDashboard((before) => receive(before, answers, Date.now())),
        () => setDashboard(hearNothing),
      ),
    [],
  );
  return dashboard;
}

/** Load something once, and again when the name or the number of looks changes. Until then, the last answer stays. */
export function useLoaded<Data>(name: string, looks = 0): { answer: Answer<Data>; isLoading: boolean } {
  const [answer, setAnswer] = useState<Answer<Data>>({ data: null, missing: "Loading." });
  const [loaded, setLoaded] = useState<string | null>(null);
  const wanted = `${looks} ${name}`;
  useEffect(() => {
    const closed = new AbortController();
    const take = (answer: Answer<Data>) => {
      if (closed.signal.aborted) return;
      setAnswer(answer);
      setLoaded(wanted);
    };
    get<Data>(name, closed.signal).then(take, () => take({ data: null, missing: "zri serve does not answer." }));
    return () => closed.abort();
  }, [name, wanted]);
  return { answer, isLoading: loaded !== wanted };
}

/** Follow what only one screen shows. While zri serve does not answer, the last answer stays. */
export function useAnswer<Data>(name: string): Answer<Data> {
  const [answer, setAnswer] = useState<Answer<Data>>(NOTHING_YET);
  useEffect(
    () =>
      poll(
        (signal) => get<Data>(name, signal),
        setAnswer,
        () => {},
      ),
    [name],
  );
  return answer;
}
