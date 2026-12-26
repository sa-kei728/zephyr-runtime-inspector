import { useState, type FormEvent } from "react";
import { post, type Answer, type Boot, type Comparison, type Origin, type Step, type TimeChange } from "./api.ts";
import { Meter } from "./charts.tsx";
import { useAnswer } from "./dashboard.ts";
import { ms, number, UNKNOWN } from "./format.ts";
import { Missing } from "./screens.tsx";
import { isSimulator } from "./simulator.ts";

export function BootScreen() {
  const boot = useAnswer<Boot>("boot");
  return (
    <>
      {boot.data ? <BootCard boot={boot.data} /> : <Missing title="Boot" reason={boot.missing} />}
      <CompareCard running={boot.data} />
    </>
  );
}

const nameOf = (step: Step) => (step.device ? `${step.function} (${step.device})` : step.function);

export function BootCard({ boot }: { boot: Boot }) {
  const [byTime, setByTime] = useState(false);
  const numbered = boot.steps.map((step, i) => ({ step, position: i + 1 }));
  const rows = byTime ? numbered.toSorted((a, b) => (b.step.ms ?? -1) - (a.step.ms ?? -1)) : numbered;
  const longest = Math.max(...boot.steps.map((step) => step.ms ?? 0));
  const from = boot.counted_from_step;
  const reached = (time: number | null, otherwise: string) =>
    time !== null ? ms(time) : from === null ? "unknown" : otherwise;

  return (
    <section className="card" aria-label="Boot">
      <h2>Boot of the running firmware</h2>
      <dl>
        <dt>main() reached after</dt>
        <dd>{reached(boot.main_ms, "not reached yet")}</dd>
        <dt>Ready after</dt>
        <dd>{reached(boot.ready_ms, "zri_app_ready() has not been called")}</dd>
      </dl>
      {from !== null && (
        <p className="note">
          Counted from the start of step {from} ({boot.steps[from - 1]!.function}), not from power-on.
        </p>
      )}
      <p className="controls">
        <label>
          <input type="checkbox" checked={byTime} onChange={(event) => setByTime(event.target.checked)} /> Slowest first
        </label>
        <button type="button" disabled={!boot.result} onClick={() => save(boot)}>
          Save this result
        </button>
        {!boot.result && (
          <span className="note">
            To save and compare it, start zri serve with --elf and the file from the build that is running.
          </span>
        )}
      </p>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th className="number">#</th>
              <th>Level</th>
              <th className="number">Time</th>
              <th />
              <th>Function</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map(({ step, position }) => (
              <tr key={position}>
                <td className="number">{position}</td>
                <td>{step.level}</td>
                <td className="number">{ms(step.ms)}</td>
                <td>
                  <Meter share={step.ms === null || longest === 0 ? null : (step.ms * 100) / longest} />
                </td>
                <th scope="row">{nameOf(step)}</th>
                <td>{step.result !== 0 && <span className="badge critical">Failed ({step.result})</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {boot.lost > 0 && (
        <p className="note">Not recorded: {boot.lost} more. Raise CONFIG_ZRI_BOOT_RECORDS to record them.</p>
      )}
    </section>
  );
}

/** Let the browser save the file that boot --save would write. */
function save(boot: Boot) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(boot.result, null, 2) + "\n"], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `boot-${boot.fw}-${boot.time}.json`.replaceAll(/[^\w.+-]/g, "-");
  link.click();
  URL.revokeObjectURL(url);
}

async function read(form: FormData, field: string): Promise<object> {
  const file = form.get(field) as File;
  if (!file.name) throw new Error(`Choose the ${field} result.`);
  try {
    return JSON.parse(await file.text());
  } catch {
    throw new Error(`${file.name} is not a saved result: it is not JSON.`);
  }
}

export function CompareCard({ running }: { running: Boot | null }) {
  const [usesFile, setUsesFile] = useState(false);
  const [answer, setAnswer] = useState<Answer<Comparison> | null>(null);
  const result = running?.result ?? null;
  const needsFile = usesFile || !result;

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const request = {
        old: await read(form, "old"),
        new: needsFile ? await read(form, "new") : result,
        limit_percent: Number(form.get("percent")),
        limit_ms: Number(form.get("ms")),
      };
      setAnswer(await post<Comparison>("compare", request));
    } catch (error) {
      setAnswer({ data: null, missing: (error as Error).message });
    }
  };

  return (
    <section className="card" aria-label="Compare">
      <h2>What got slower?</h2>
      <form onSubmit={submit}>
        <label>
          Old result <input type="file" name="old" accept=".json" />
        </label>
        <label>
          <input type="checkbox" checked={!needsFile} disabled={!result} onChange={(e) => setUsesFile(!e.target.checked)} />{" "}
          Compare it with the running firmware
        </label>
        {needsFile && (
          <label>
            New result <input type="file" name="new" accept=".json" />
          </label>
        )}
        <label>
          Allow a time to grow by <input type="number" name="percent" min="0" step="any" defaultValue="10" required />% or
        </label>
        <label>
          <input type="number" name="ms" aria-label="Allowed ms" min="0" step="any" defaultValue="1" required /> ms
        </label>
        <button type="submit">Compare</button>
      </form>
      {answer?.missing && <p role="alert">Cannot compare: {answer.missing}</p>}
      {answer?.data && <ComparisonView comparison={answer.data} />}
    </section>
  );
}

export function ComparisonView({ comparison }: { comparison: Comparison }) {
  const { old, new: now, changed, reached, not_comparable, added, removed, results, same_time } = comparison;
  const slower = [...changed, ...reached].filter((change) => change.slower);
  return (
    <div className="comparison">
      <p role="status">
        <span className={comparison.worse ? "badge critical" : "badge good"}>
          {comparison.no_longer_ready
            ? "Not ready: the new result was saved before zri_app_ready() was called, or it is never called."
            : slower.length > 0
              ? `Slower: ${slower.map((change) => change.name).join(", ")}`
              : "Nothing got slower by more than allowed."}
        </span>
      </p>
      <p className="note">Old: {describe(old)}</p>
      <p className="note">New: {describe(now)}</p>
      {[old, now].some(({ board }) => isSimulator(board)) && (
        <p>A simulator took at least one of them. Its times do not represent the performance of real hardware.</p>
      )}
      {comparison.warnings.length > 0 && (
        <ul className="warnings">
          {comparison.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      <Changes title="Steps with another time" changes={changed} />
      <Changes title="Reached after" changes={reached} />
      <Changes title="Cannot be compared" changes={not_comparable} />
      <Steps title="Added" steps={added} />
      <Steps title="Removed" steps={removed} />
      {results.length > 0 && (
        <>
          <h3>Another result</h3>
          <ul>
            {results.map((result, i) => (
              <li key={i}>
                {result.name}: {result.old} → {result.new} {result.new !== 0 && result.old === 0 && <strong>newly failed</strong>}
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="note">Steps with the same time: {same_time}</p>
    </div>
  );
}

const describe = ({ fw, board, zephyr, time }: Origin) =>
  `firmware ${fw} on ${board}, Zephyr ${zephyr}, taken ${new Date(time).toLocaleString("sv-SE")}`;

function Changes({ title, changes }: { title: string; changes: TimeChange[] }) {
  if (changes.length === 0) return null;
  return (
    <>
      <h3>{title}</h3>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th className="number">Old</th>
              <th className="number">New</th>
              <th className="number">Difference</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {changes.map((change, i) => (
              <tr key={i}>
                <th scope="row">{change.name}</th>
                <td className="number">{change.old_ms === null ? UNKNOWN : ms(change.old_ms)}</td>
                <td className="number">{change.new_ms === null ? UNKNOWN : ms(change.new_ms)}</td>
                <td className="number">{difference(change)}</td>
                <td>{change.slower && <span className="badge critical">Slower</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function difference({ old_ms, increase_ms }: TimeChange): string {
  if (increase_ms === null) return UNKNOWN;
  const sign = increase_ms > 0 ? "+" : "";
  const share = old_ms ? ` (${sign}${number(Number(((increase_ms * 100) / old_ms).toFixed(1)))}%)` : "";
  return `${sign}${ms(increase_ms)}${share}`;
}

function Steps({ title, steps }: { title: string; steps: Step[] }) {
  if (steps.length === 0) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul>
        {steps.map((step, i) => (
          <li key={i}>
            {nameOf(step)}: {ms(step.ms)}
          </li>
        ))}
      </ul>
    </>
  );
}
