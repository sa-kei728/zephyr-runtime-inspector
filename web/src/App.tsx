import { useEffect, useState } from "react";
import { isLive, useDashboard, type Dashboard } from "./dashboard.ts";
import { clock } from "./format.ts";
import { BootScreen } from "./boot.tsx";
import { isSimulator } from "./simulator.ts";
import { HistoryScreen } from "./past.tsx";
import { TargetLine } from "./target.tsx";
import { TraceScreen } from "./trace.tsx";
import { MetricsScreen, Overview, ThreadsScreen } from "./screens.tsx";

// Old values of the target are dimmed on the screens that show those of now.
const SCREENS = [
  { path: "#/", name: "Overview", Screen: Overview, showsNow: true },
  { path: "#/metrics", name: "Metrics", Screen: MetricsScreen, showsNow: true },
  { path: "#/threads", name: "Threads", Screen: ThreadsScreen, showsNow: true },
  { path: "#/history", name: "History", Screen: HistoryScreen, showsNow: false },
  { path: "#/boot", name: "Boot", Screen: BootScreen, showsNow: false },
  { path: "#/trace", name: "Trace", Screen: TraceScreen, showsNow: false },
] as const;

export function App() {
  return <Page dashboard={useDashboard()} />;
}

export function Page({ dashboard }: { dashboard: Dashboard }) {
  const path = usePath();
  const { Screen, showsNow } = SCREENS.find((screen) => screen.path === path) ?? SCREENS[0];
  const { target } = dashboard;
  const firmware = target?.firmware;
  return (
    <>
      <header>
        <h1>Zephyr Runtime Inspector</h1>
        <nav>
          {SCREENS.map((screen) => (
            <a key={screen.path} href={screen.path} aria-current={screen.Screen === Screen ? "page" : undefined}>
              {screen.name}
            </a>
          ))}
        </nav>
        <Status dashboard={dashboard} />
      </header>
      {firmware && isSimulator(firmware.board) && (
        <p className="banner">
          Simulator: these times and loads do not represent the performance of real hardware.
        </p>
      )}
      <main>
        {target && <TargetLine target={target} />}
        <Staleness dashboard={dashboard} />
        <div className={showsNow && !isLive(dashboard) && target?.address ? "stale" : undefined}>
          {/* A new key, so that a screen keeps nothing of the target before. */}
          <Screen key={dashboard.changes} dashboard={dashboard} />
        </div>
      </main>
    </>
  );
}

function Status({ dashboard: { backend, target } }: { dashboard: Dashboard }) {
  const [kind, text] =
    backend === "silent"
      ? ["critical", "zri serve does not answer"]
      : !target
        ? ["neutral", "Starting"]
        : {
            connected: ["good", "Connected"],
            recording: ["neutral", "Recording a trace"],
            disconnected: ["critical", "Disconnected"],
            no_target: ["neutral", "No target"],
          }[target.state];
  return (
    <span className={`badge ${kind}`} role="status">
      {text}
    </span>
  );
}

/** Say so when the values on the page are not those of now, and why. */
function Staleness({ dashboard }: { dashboard: Dashboard }) {
  const { backend, target } = dashboard;
  if (isLive(dashboard) || backend === "starting" || (backend === "answering" && !target?.address)) return null;
  const reason =
    backend === "silent"
      ? "zri serve does not answer. Check that it is still running."
      : target?.state === "recording"
        ? "The target sends nothing while it records a trace."
        : `No connection to the target: ${target?.error ?? "not connected yet"}`;
  return (
    <p className={backend === "answering" && target?.state === "recording" ? "stale-note expected" : "stale-note"}>
      {reason} {target?.updated && `The values below are from ${clock(target.updated)}.`}
    </p>
  );
}

function usePath(): string {
  const [path, setPath] = useState(window.location.hash);
  useEffect(() => {
    const follow = () => setPath(window.location.hash);
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);
  return path;
}
