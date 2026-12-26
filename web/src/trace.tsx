import { useState, type FormEvent } from "react";
import { post, TRACE_FILE, type Trace } from "./api.ts";
import { useAnswer } from "./dashboard.ts";
import { number } from "./format.ts";
import { Missing } from "./screens.tsx";

const LONGEST_MS = 600_000;

export function TraceScreen() {
  const trace = useAnswer<Trace>("trace");
  return trace.data ? <TraceCard trace={trace.data} /> : <Missing title="Trace" reason={trace.missing} />;
}

export function TraceCard({ trace }: { trace: Trace }) {
  const [refused, setRefused] = useState<string | null>(null);
  const isGoingOn = ["requested", "recording", "converting"].includes(trace.state);

  const start = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const ms = Number(new FormData(event.currentTarget).get("ms"));
    setRefused((await post<Trace>("trace", { ms })).missing);
  };

  return (
    <section className="card" aria-label="Trace">
      <h2>Record what the threads and interrupts do</h2>
      <form onSubmit={start}>
        <label>
          Record for <input type="number" name="ms" min="1" max={LONGEST_MS} step="1" defaultValue="1000" required /> ms
        </label>
        <button type="submit" disabled={trace.cannot_start !== null}>
          Start
        </button>
      </form>
      {trace.cannot_start && !isGoingOn && <p>Cannot record now: {trace.cannot_start}</p>}
      {refused && <p role="alert">Not started: {refused}</p>}
      <p className="note">
        The target sends nothing else while it records. Only the last trace is kept, so save it before you start another
        or change the target.
      </p>
      <div role="status">
        <Progress trace={trace} />
      </div>
    </section>
  );
}

function Progress({ trace }: { trace: Trace }) {
  switch (trace.state) {
    case "none":
      return null;
    case "requested":
    case "recording":
      return <p className="badge neutral">Recording for {number(trace.ms)} ms</p>;
    case "converting":
      return <p className="badge neutral">Converting the trace</p>;
    case "failed":
      return <p className="badge critical">The last recording failed: {trace.error}</p>;
    case "ready":
      return (
        <>
          <p className="badge good">
            {number(trace.events)} events in {number(trace.ms)} ms
          </p>
          {Boolean(trace.lost) && (
            <p>
              The buffer was full, and {number(trace.lost)} later events were not recorded. Record for a shorter time, or
              raise CONFIG_ZRI_TRACE_BUFFER_SIZE.
            </p>
          )}
          <p>
            <a href={TRACE_FILE} download="trace.json">
              Save trace.json
            </a>{" "}
            and open it at{" "}
            <a href="https://ui.perfetto.dev" target="_blank" rel="noreferrer">
              ui.perfetto.dev
            </a>
            .
          </p>
        </>
      );
  }
}
