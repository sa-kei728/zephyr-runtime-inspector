import { useState, type ReactNode } from "react";
import type { Counter, Group, Memory, Metrics, Source, Thread } from "./api.ts";
import { Meter, Sparkline, Trend } from "./charts.tsx";
import type { Dashboard } from "./dashboard.ts";
import { bytes, change, clock, number, percent, shareOf, sizeOf } from "./format.ts";
import { keyOf, pointsOf } from "./history.ts";
import type { Range } from "./plot.ts";

const STACK_LIMIT = 80; // percent, as in the threads command
const PERCENT: Range = [0, 100];

export function Overview({ dashboard }: { dashboard: Dashboard }) {
  const { target, threads, metrics, history, answeredAt } = dashboard;
  const cpus = metrics.data?.sources.cpu.items ?? [];
  const memories = (["heap", "slab"] as const).flatMap((source) =>
    (metrics.data?.sources[source].items ?? []).map((memory) => ({ source, memory })),
  );
  const fullest = memories
    .toSorted((a, b) => (shareOf(b.memory.used, sizeOf(b.memory)) ?? -1) - (shareOf(a.memory.used, sizeOf(a.memory)) ?? -1))
    .slice(0, 3);
  const busiest = threads.data?.threads.slice(0, 5) ?? [];
  const warnings = warningsOf(dashboard);

  return (
    <>
      {warnings.length > 0 && (
        <section aria-label="Warnings" className="card">
          <h2>Warnings</h2>
          <ul className="warnings">
            {warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </section>
      )}
      {target && metrics.missing && <Missing title="Metrics" reason={metrics.missing} />}
      {cpus.map(({ cpu }) => (
        <section className="card" key={cpu}>
          <Trend
            title={`Load of CPU ${cpu}`}
            points={pointsOf(history, keyOf.load(cpu))}
            now={answeredAt}
            show={percent}
            range={PERCENT}
          />
        </section>
      ))}
      <div className="columns">
        {fullest.length > 0 && (
          <section className="card">
            <h2>Fullest memory</h2>
            <table>
              <tbody>
                {fullest.map(({ source, memory }) => (
                  <tr key={source + memory.id}>
                    <th scope="row">
                      {memory.name} <small>{source}</small>
                    </th>
                    <td className="number">{percent(shareOf(memory.used, sizeOf(memory)))}</td>
                    <td>
                      <Meter share={shareOf(memory.used, sizeOf(memory))} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
        {busiest.length > 0 && (
          <section className="card">
            <h2>Busiest threads</h2>
            <table>
              <tbody>
                {busiest.map((thread) => (
                  <tr key={thread.id + thread.name}>
                    <th scope="row">{thread.name}</th>
                    <td className="number">{percent(thread.cpu_percent)}</td>
                    <td>
                      <Meter share={thread.cpu_percent} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </div>
      {target && threads.missing && <Missing title="Threads" reason={threads.missing} />}
    </>
  );
}

export function warningsOf({ target, threads }: Dashboard): string[] {
  const warnings = (threads.data?.threads ?? [])
    .filter(isStackLow)
    .map(
      (thread) =>
        `${thread.name} has used ${percent(shareOf(thread.stack_used, thread.stack_size))} of its stack ` +
        `(${number(thread.stack_used)} of ${bytes(thread.stack_size)}).`,
    );
  const restarts = target?.gaps.filter((gap) => gap.restarted) ?? [];
  const last = restarts.at(-1);
  if (last) {
    warnings.push(
      `The target has started again ${restarts.length === 1 ? "once" : `${restarts.length} times`}. ` +
        `Last time, there was no data from ${clock(last.start)} to ${last.end ? clock(last.end) : "now"}.`,
    );
  }
  if (target?.elf_error) warnings.push(`Names are not shown, because of the ELF file: ${target.elf_error}`);
  return warnings;
}

function isStackLow(thread: Thread): boolean {
  return (shareOf(thread.stack_used, thread.stack_size) ?? 0) > STACK_LIMIT;
}

export function MetricsScreen({ dashboard }: { dashboard: Dashboard }) {
  const { metrics, history, answeredAt } = dashboard;
  const [chosen, setChosen] = useState<string | null>(null);
  if (!metrics.data) return <Missing title="Metrics" reason={metrics.missing} />;
  const { sources, lost_slabs, heaps_full } = metrics.data;
  const key = chosen ?? firstKey(metrics.data);
  const choice = { key, choose: setChosen, history, now: answeredAt };

  return (
    <>
      <section className="card" aria-label="Trend">
        <ChosenTrend metrics={metrics.data} choice={choice} />
      </section>
      <SourceCard title="CPU load" source={sources.cpu} headings={["CPU", "Load"]}>
        {(items) =>
          items.map(({ cpu, percent: load }) => (
            <Row key={cpu} name={`CPU ${cpu}`} trendKey={keyOf.load(cpu)} range={PERCENT} choice={choice}>
              <td className="number">{percent(load)}</td>
            </Row>
          ))
        }
      </SourceCard>
      {(["heap", "slab"] as const).map((source) => (
        <SourceCard
          key={source}
          title={source === "heap" ? "Heaps" : "Memory slabs"}
          source={sources[source] as Source<Memory>}
          headings={["Name", "Used", "", "Free", "Most used"]}
          note={
            source === "heap"
              ? heaps_full && "There may be more heaps. Raise CONFIG_SYS_HEAP_ARRAY_SIZE until this note is gone."
              : lost_slabs > 0 &&
                `Not recorded: ${lost_slabs} more slabs. Raise CONFIG_ZRI_METRICS_SLABS_MAX to record them.`
          }
        >
          {(items) =>
            items.map((memory) => (
              <Row key={memory.id} name={memory.name} trendKey={keyOf.used(source, memory.id)} choice={choice}>
                <td className="number">
                  {bytes(memory.used)} ({percent(shareOf(memory.used, sizeOf(memory)))})
                </td>
                <td>
                  <Meter share={shareOf(memory.used, sizeOf(memory))} />
                </td>
                <td className="number">{bytes(memory.free)}</td>
                <td className="number">{memory.most_used === null ? "not measured" : bytes(memory.most_used)}</td>
              </Row>
            ))
          }
        </SourceCard>
      ))}
      <CountersCard title="Statistics of the application and drivers" kind="stats" metrics={metrics.data} choice={choice} />
      <CountersCard title="Network" kind="net" metrics={metrics.data} choice={choice} hidesZero />
    </>
  );
}

interface Choice {
  key: string | null;
  choose: (key: string) => void;
  history: Dashboard["history"];
  now: number;
}

function firstKey({ sources }: Metrics): string | null {
  const [cpu, heap, slab] = [sources.cpu.items[0], sources.heap.items[0], sources.slab.items[0]];
  if (cpu) return keyOf.load(cpu.cpu);
  if (heap) return keyOf.used("heap", heap.id);
  if (slab) return keyOf.used("slab", slab.id);
  return null;
}

function ChosenTrend({ metrics, choice }: { metrics: Metrics; choice: Choice }) {
  const { key, history, now } = choice;
  const draw = (title: string, trendKey: string, show: (value: number) => string, range?: Range) => (
    <Trend key={trendKey} title={title} points={pointsOf(history, trendKey)} now={now} show={show} range={range} />
  );
  const { sources } = metrics;
  for (const { cpu } of sources.cpu.items) {
    if (keyOf.load(cpu) === key) return draw(`Load of CPU ${cpu}`, key, percent, PERCENT);
  }
  for (const source of ["heap", "slab"] as const) {
    for (const memory of sources[source].items) {
      if (keyOf.used(source, memory.id) === key) {
        return draw(`Used in ${memory.name}`, key, bytes, [0, sizeOf(memory) || 1]);
      }
    }
  }
  for (const source of ["stats", "net"] as const) {
    for (const group of sources[source].items) {
      for (const { name } of group.values) {
        if (keyOf.value(source, group.id, group.name, name) !== key) continue;
        return (
          <div className="columns">
            {draw(`${group.name}: ${name}`, key, number)}
            {draw("Change since the report before", keyOf.change(source, group.id, group.name, name), change)}
          </div>
        );
      }
    }
  }
  return <p>Choose a value below to see how it changes.</p>;
}

interface SourceCardProps<Item> {
  title: string;
  source: Source<Item>;
  headings: string[];
  note?: ReactNode;
  children: (items: Item[]) => ReactNode;
}

function SourceCard<Item>({ title, source, headings, note, children }: SourceCardProps<Item>) {
  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      {!source.collected ? (
        <p>Not collected. The firmware needs {source.needs}.</p>
      ) : source.items.length === 0 ? (
        <p>The firmware has none.</p>
      ) : (
        <div className="scroll-x">
          <table>
            <thead>
              <tr>
                {headings.map((heading, i) => (
                  <th key={i} className={i > 0 ? "number" : undefined}>
                    {heading}
                  </th>
                ))}
                <th>Trend</th>
              </tr>
            </thead>
            <tbody>{children(source.items)}</tbody>
          </table>
        </div>
      )}
      {note && <p className="note">{note}</p>}
    </section>
  );
}

interface RowProps {
  name: string;
  trendKey: string;
  range?: Range;
  choice: Choice;
  children: ReactNode;
}

function Row({ name, trendKey, range, choice, children }: RowProps) {
  const isChosen = choice.key === trendKey;
  return (
    <tr className={isChosen ? "chosen" : undefined}>
      <th scope="row">
        <button type="button" aria-pressed={isChosen} onClick={() => choice.choose(trendKey)}>
          {name}
        </button>
      </th>
      {children}
      <td>
        <Sparkline points={pointsOf(choice.history, trendKey)} now={choice.now} range={range} />
      </td>
    </tr>
  );
}

interface CountersCardProps {
  title: string;
  kind: "stats" | "net";
  metrics: Metrics;
  choice: Choice;
  hidesZero?: boolean;
}

function CountersCard({ title, kind, metrics, choice, hidesZero = false }: CountersCardProps) {
  const [showsAll, setShowsAll] = useState(!hidesZero);
  const source = metrics.sources[kind];
  const isShown = (counter: Counter) => showsAll || counter.value !== 0;
  const hidden = source.items.flatMap((group: Group) => group.values).filter((counter) => counter.value === 0).length;
  return (
    <SourceCard
      title={title}
      source={source}
      headings={["Name", "Value", "Change"]}
      note={
        hidesZero &&
        hidden > 0 && (
          <label>
            <input type="checkbox" checked={showsAll} onChange={(event) => setShowsAll(event.target.checked)} /> Show
            the {hidden} values that are 0
          </label>
        )
      }
    >
      {(groups) =>
        groups.flatMap((group) =>
          group.values.filter(isShown).map((counter) => {
            const key = keyOf.value(kind, group.id, group.name, counter.name);
            return (
              <Row key={key} name={`${group.name}: ${counter.name}`} trendKey={key} choice={choice}>
                <td className="number">{number(counter.value)}</td>
                <td className="number">{change(counter.change)}</td>
              </Row>
            );
          }),
        )
      }
    </SourceCard>
  );
}

export function ThreadsScreen({ dashboard }: { dashboard: Dashboard }) {
  const { threads, history, answeredAt } = dashboard;
  if (!threads.data) return <Missing title="Threads" reason={threads.missing} />;
  return (
    <section className="card" aria-label="Threads">
      <h2>Threads</h2>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th className="number">CPU</th>
              <th>Trend</th>
              <th className="number">Priority</th>
              <th className="number">Stack used</th>
              <th />
              <th className="number">Stack size</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {threads.data.threads.map((thread) => {
              const share = shareOf(thread.stack_used, thread.stack_size);
              return (
                <tr key={thread.id + thread.name}>
                  <th scope="row">{thread.name}</th>
                  <td className="number">{percent(thread.cpu_percent)}</td>
                  <td>
                    <Sparkline points={pointsOf(history, keyOf.thread(thread.id, thread.name))} now={answeredAt} range={PERCENT} />
                  </td>
                  <td className="number">{thread.priority}</td>
                  <td className="number">
                    {thread.stack_used === null ? "not measured" : `${bytes(thread.stack_used)} (${percent(share)})`}
                  </td>
                  <td>
                    <Meter share={share} isHigh={isStackLow(thread)} />
                  </td>
                  <td className="number">{bytes(thread.stack_size)}</td>
                  <td>{isStackLow(thread) && <span className="badge warning">Stack low</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="note">Stack low: the thread has used more than {STACK_LIMIT}% of its stack at some time.</p>
      {threads.data.lost > 0 && (
        <p className="note">Not recorded: {threads.data.lost} more. Raise CONFIG_ZRI_THREADS_MAX to record them.</p>
      )}
    </section>
  );
}

export function Missing({ title, reason }: { title: string; reason: string | null }) {
  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      <p>No data: {reason}</p>
    </section>
  );
}
