// What zri serve has kept, also of the runs before this one.

import { useState } from "react";
import type { Kept, PastPoints, PastRun, PastRunDetails, PastValue } from "./api.ts";
import { Trend } from "./charts.tsx";
import { useAnswer, useLoaded } from "./dashboard.ts";
import { bytes, change, megabytes, moment, number, percent, uptime } from "./format.ts";
import type { Point } from "./history.ts";
import type { Range } from "./plot.ts";
import { Missing } from "./screens.tsx";
import { isSimulator } from "./simulator.ts";

const HOUR_MS = 3_600_000;
const POINTS = 600; // about one for each pixel of a line

const SOURCES: Record<PastValue["source"], string> = {
  cpu: "CPU load",
  threads: "Threads",
  heap: "Heaps",
  slab: "Memory slabs",
  stats: "Statistics of the application and drivers",
  net: "Network",
};

const FIELDS: Record<string, string> = {
  percent: "load",
  cpu_percent: "CPU",
  stack_used: "stack used",
  stack_size: "stack size",
  most_used: "most used",
};

const REASONS: Record<string, string> = {
  disconnected: "There was no connection to the target.",
  stopped: "zri serve was not running.",
  recording: "The target recorded a trace.",
  not_saved: "The history could not be saved.",
};

export function HistoryScreen() {
  const kept = useAnswer<Kept>("history");
  return kept.data ? <HistoryView kept={kept.data} /> : <Missing title="History" reason={kept.missing} />;
}

export function HistoryView({ kept }: { kept: Kept }) {
  const [chosen, setChosen] = useState<number | null>(null);
  const run = kept.runs.find((run) => run.run === chosen) ?? kept.runs[0];
  return (
    <>
      <section className="card" aria-label="Runs">
        <h2>Runs of the target</h2>
        {kept.error && <p role="alert">Nothing is saved at the moment: {kept.error}</p>}
        {run ? (
          <RunTable runs={kept.runs} chosen={run} choose={setChosen} />
        ) : (
          <p>Nothing has been saved yet. The first data of a target starts a run.</p>
        )}
        <p className="note">
          A run lasts until the target starts again. {megabytes(kept.size_bytes)} of {megabytes(kept.limit_bytes)} are used
          in {kept.file}. Beyond that, the oldest data is deleted.
        </p>
      </section>
      {run && <RunView run={run} choose={setChosen} />}
    </>
  );
}

interface RunTableProps {
  runs: PastRun[];
  chosen: PastRun;
  choose: (run: number) => void;
}

function RunTable({ runs, chosen, choose }: RunTableProps) {
  return (
    <div className="scroll scroll-x">
      <table>
        <thead>
          <tr>
            <th>Start</th>
            <th>End</th>
            <th className="number">Length</th>
            <th>Firmware</th>
            <th>Board</th>
            <th>Address</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.run} className={run === chosen ? "chosen" : undefined}>
              <th scope="row" className="when">
                <button type="button" aria-pressed={run === chosen} onClick={() => choose(run.run)}>
                  {moment(run.start)}
                </button>
              </th>
              <td className="when">{run.goes_on ? "goes on" : moment(run.end)}</td>
              <td className="number">{uptime(Date.parse(run.end) - Date.parse(run.start))}</td>
              <td>{run.fw}</td>
              <td>{run.board}</td>
              <td>{run.address}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Follow the choices of the user from run to run, where possible. */
function RunView({ run, choose }: { run: PastRun; choose: (run: number) => void }) {
  const [looks, setLooks] = useState(0);
  const { answer, isLoading } = useLoaded<PastRunDetails>(`history/run?run=${run.run}`, looks);
  const [value, setValue] = useState<PastValue | null>(null);
  const [zoom, setZoom] = useState<{ run: number; span: Range } | null>(null);
  const details = answer.data;
  if (!details) return <Missing title="Run" reason={answer.missing} />;

  const whole: Range = [Date.parse(details.start), Date.parse(details.end)];
  const span = zoom?.run === details.run ? zoom.span : whole;
  const setSpan = (span: Range) => setZoom({ run: details.run, span });
  const shown = findSame(details.values, value) ?? details.values[0];
  if (!shown) return <Missing title="Run" reason="the target reported no values" />;
  const last = (length: number): Range => [Math.max(whole[0], whole[1] - length), whole[1]];
  return (
    <section className="card" aria-label="Run">
      <h2>
        Firmware {details.fw} on {details.board}
      </h2>
      <p className="note">
        Zephyr {details.zephyr} at {details.address}
        {details.interval_ms !== null && `, a report about every ${number(Math.round(details.interval_ms))} ms`}
      </p>
      {isSimulator(details.board) && (
        <p>A simulator took these values. They do not represent the performance of real hardware.</p>
      )}
      <p className="controls">
        <label>
          Value <ValueChoice values={details.values} chosen={shown} choose={setValue} />
        </label>
        <button type="button" onClick={() => setZoom(null)}>
          Whole run
        </button>
        <button type="button" onClick={() => setSpan(last(24 * HOUR_MS))}>
          Last day
        </button>
        <button type="button" onClick={() => setSpan(last(HOUR_MS))}>
          Last hour
        </button>
        {run.goes_on && (
          <button
            type="button"
            onClick={() => {
              choose(run.run); // a newer run would take its place otherwise
              setLooks(looks + 1);
            }}
          >
            Load the latest data
          </button>
        )}
      </p>
      <p className="controls">
        <TimeField label="From" time={span[0]} change={(time) => time < span[1] && setSpan([time, span[1]])} />
        <TimeField label="To" time={span[1]} change={(time) => time > span[0] && setSpan([span[0], time])} />
        <span className="note">Or drag over the chart to zoom in.</span>
      </p>
      <div className={isLoading ? "past stale" : "past"}>
        <PastTrends run={details.run} value={shown} span={span} zoom={setSpan} />
      </div>
      <GapTable details={details} />
    </section>
  );
}

/** Find this value in another run, where another build may have given it another address. */
export function findSame(values: PastValue[], wanted: PastValue | null): PastValue | undefined {
  if (!wanted) return undefined;
  const same = values.filter(
    ({ source, name, field }) => source === wanted.source && name === wanted.name && field === wanted.field,
  );
  return same.find(({ id }) => id === wanted.id) ?? same[0];
}

export function labelOf({ source, name, field }: PastValue): string {
  return `${source === "cpu" ? "CPU " : ""}${name}: ${source === "stats" || source === "net" ? field : (FIELDS[field] ?? field)}`;
}

interface ValueChoiceProps {
  values: PastValue[];
  chosen: PastValue;
  choose: (value: PastValue) => void;
}

function ValueChoice({ values, chosen, choose }: ValueChoiceProps) {
  const labels = values.map(labelOf);
  const isShared = (label: string) => labels.indexOf(label) !== labels.lastIndexOf(label);
  return (
    <select value={values.indexOf(chosen)} onChange={(event) => choose(values[Number(event.target.value)]!)}>
      {Object.entries(SOURCES).map(([source, title]) => {
        const options = values.flatMap((value, i) => (value.source === source ? [{ value, i, label: labels[i]! }] : []));
        return (
          options.length > 0 && (
            <optgroup key={source} label={title}>
              {options.map(({ value, i, label }) => (
                <option key={i} value={i}>
                  {isShared(label) ? `${label} (${value.id})` : label}
                </option>
              ))}
            </optgroup>
          )
        );
      })}
    </select>
  );
}

function TimeField({ label, time, change }: { label: string; time: number; change: (time: number) => void }) {
  // Until somebody has finished typing, because each digit of a year makes another valid time.
  const [draft, setDraft] = useState<string | null>(null);
  const finish = () => {
    const chosen = draft === null ? NaN : Date.parse(draft); // local time, as shown
    if (!Number.isNaN(chosen)) change(chosen);
    setDraft(null);
  };
  return (
    <label>
      {label}{" "}
      <input
        type="datetime-local"
        step="1"
        value={draft ?? moment(time).replace(" ", "T")}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={finish}
        onKeyDown={(event) => event.key === "Enter" && finish()}
      />
    </label>
  );
}

interface PastTrendsProps {
  run: number;
  value: PastValue;
  span: Range;
  zoom: (span: Range) => void;
}

function PastTrends({ run, value, span, zoom }: PastTrendsProps) {
  const isCounter = value.source === "stats" || value.source === "net";
  const isPercent = value.field === "percent" || value.field === "cpu_percent";
  const isMemory = !isCounter && !isPercent && value.field !== "priority";
  const props = { run, value, span, zoom };
  if (isPercent) return <PastTrend {...props} title={labelOf(value)} show={percent} range={[0, 100]} />;
  if (!isCounter) return <PastTrend {...props} title={labelOf(value)} show={isMemory ? bytes : number} />;
  return (
    <div className="columns">
      <PastTrend {...props} title={labelOf(value)} show={number} />
      <PastTrend {...props} title="Change since the report before" show={change} showsChange />
    </div>
  );
}

interface PastTrendProps extends PastTrendsProps {
  title: string;
  show: (value: number) => string;
  range?: Range;
  showsChange?: boolean;
}

function PastTrend({ run, value, span, zoom, title, show, range, showsChange = false }: PastTrendProps) {
  const query = new URLSearchParams({
    run: String(run),
    source: value.source,
    id: value.id,
    name: value.name,
    field: value.field,
    from_ms: String(span[0]),
    to_ms: String(span[1]),
    points: String(POINTS),
    show: showsChange ? "change" : "value",
  });
  const { answer, isLoading } = useLoaded<PastPoints>(`history/points?${query}`);
  if (!answer.data) return <p>{answer.missing}</p>;
  return (
    <div className={isLoading ? "stale" : undefined} aria-busy={isLoading}>
      <Trend title={title} points={pastPoints(answer.data)} show={show} range={range} past={{ span, zoom }} />
    </div>
  );
}

export function pastPoints({ points }: PastPoints): Point[] {
  return points.map(({ time_ms, average, low, high, starts_segment }) => ({
    time: time_ms,
    value: average,
    extent: [low, high],
    startsSegment: starts_segment,
  }));
}

function GapTable({ details: { gaps } }: { details: PastRunDetails }) {
  if (gaps.length === 0) return <p className="note">No data is missing in this run.</p>;
  return (
    <>
      <h3>Times without data</h3>
      <div className="scroll scroll-x">
        <table>
          <thead>
            <tr>
              <th>From</th>
              <th>To</th>
              <th className="number">Length</th>
              <th>Why</th>
            </tr>
          </thead>
          <tbody>
            {gaps.map(({ start, end, reason }) => (
              <tr key={start}>
                <td className="when">{moment(start)}</td>
                <td className="when">{moment(end)}</td>
                <td className="number">{uptime(Date.parse(end) - Date.parse(start))}</td>
                <td>{REASONS[reason] ?? reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
