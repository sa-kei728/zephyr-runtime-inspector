import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Kept, PastRun, PastRunDetails, PastValue } from "./api.ts";
import { findSame, HistoryView, labelOf } from "./past.tsx";
import { at, NOON } from "./samples.ts";

const RUN: PastRun = {
  run: 2, address: "192.0.2.1:4243", fw: "1.2.3", board: "frdm_mcxn947", zephyr: "4.5.1",
  start: at(0), end: at(7200), goes_on: false,
}; // prettier-ignore
const OLD: PastRun = { ...RUN, run: 1, fw: "1.0.0", board: "qemu_x86", start: at(-7200), end: at(-3600) };
const KEPT: Kept = {
  file: "/data/history.sqlite", size_bytes: 12_340_000, limit_bytes: 1e9, error: null, runs: [RUN, OLD],
}; // prettier-ignore

const value = (source: PastValue["source"], name: string, field: string, id = "0x1"): PastValue => ({ source, id, name, field });
const LOAD = value("cpu", "0", "percent", "0");
const READS = value("stats", "sensor", "reads");
const DETAILS = {
  gaps: [{ start: at(60), end: at(120), reason: "disconnected" }],
  interval_ms: 1000,
  values: [LOAD, value("heap", "demo_heap", "used"), READS, value("threads", "main", "cpu_percent")],
};

let asked: URL[] = [];
let details: Record<number, Partial<PastRunDetails>> = {};

beforeEach(() => {
  asked = [];
  details = {};
  vi.stubGlobal("fetch", async (path: string) => {
    const url = new URL(path, "http://127.0.0.1");
    asked.push(url);
    const run = Number(url.searchParams.get("run"));
    const points = [
      { time_ms: NOON, average: 10, low: 10, high: 10, starts_segment: true },
      { time_ms: NOON + 3_600_000, average: 20, low: 5, high: 99, starts_segment: false },
    ];
    const answer = url.pathname.endsWith("/run")
      ? { ...KEPT.runs.find((kept) => kept.run === run), ...DETAILS, ...details[run] }
      : { points };
    return { ok: true, json: async () => answer };
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const lastPoints = () => asked.filter(({ pathname }) => pathname.endsWith("/points")).at(-1)!.searchParams;
const lastSpan = () => [Number(lastPoints().get("from_ms")), Number(lastPoints().get("to_ms"))];
const chart = () => screen.findByRole("img");

test("the latest run is shown first, as a whole", async () => {
  render(<HistoryView kept={KEPT} />);
  const figure = (await chart()).closest("figure")!;
  within(figure).getByText("CPU 0: load");
  within(figure).getByText("5.0% to 99.0%");
  expect(lastSpan()).toEqual([NOON, NOON + 7_200_000]);
  expect(screen.queryByText(/simulator/)).toBeNull();
  screen.getByText(/12\.3 MB of 1,000 MB are used in \/data\/history\.sqlite/);
  screen.getByText("There was no connection to the target.");
  screen.getByText(/a report about every 1,000 ms/);
});

test("a run of a simulator says so, and the choices stay from run to run", async () => {
  const reads = { ...READS, id: "0x99" }; // another build has another address
  details[1] = { values: [LOAD, reads], gaps: [] };
  render(<HistoryView kept={KEPT} />);
  await chart();
  fireEvent.change(screen.getByLabelText("Value"), { target: { value: String(DETAILS.values.indexOf(READS)) } });
  await screen.findByText("Change since the report before");

  fireEvent.click(within(screen.getByRole("region", { name: "Runs" })).getAllByRole("button")[1]!);
  await screen.findByText("Firmware 1.0.0 on qemu_x86");
  screen.getByText(/do not represent the performance of real hardware/);
  screen.getByText("No data is missing in this run.");
  await waitFor(() => expect(lastPoints().get("id")).toBe("0x99"));
  expect(lastPoints().get("run")).toBe("1");
  expect(asked.slice(-2).map((url) => url.searchParams.get("show"))).toEqual(["value", "change"]);
});

test("the time can be chosen with buttons, fields, and the mouse", async () => {
  render(<HistoryView kept={KEPT} />);
  await chart();
  const end = NOON + 7_200_000;
  fireEvent.click(screen.getByRole("button", { name: "Last hour" }));
  await waitFor(() => expect(lastSpan()).toEqual([end - 3_600_000, end]));
  fireEvent.click(screen.getByRole("button", { name: "Last day" })); // the run is shorter
  await waitFor(() => expect(lastSpan()).toEqual([NOON, end]));

  const from = screen.getByLabelText<HTMLInputElement>("From");
  expect(Date.parse(from.value)).toBe(NOON);
  const half = from.value.replace(/T(\d\d):00.*/, "T$1:30");
  const loaded = asked.length;
  fireEvent.change(from, { target: { value: half.replace(/^\d{4}/, "0002") } }); // on the way to a year
  fireEvent.change(from, { target: { value: half } });
  expect(asked).toHaveLength(loaded);
  fireEvent.keyDown(from, { key: "Enter" });
  await waitFor(() => expect(lastSpan()).toEqual([NOON + 1_800_000, end]));
  fireEvent.change(from, { target: { value: half.replace(/^\d{4}/, "9999") } }); // after the end
  fireEvent.blur(from);
  expect(Date.parse(from.value)).toBe(NOON + 1_800_000);
  fireEvent.click(screen.getByRole("button", { name: "Whole run" }));
  await waitFor(() => expect(lastSpan()).toEqual([NOON, end]));

  // The chart is 640 pixels wide without a layout, with its axis from 56 to 628.
  const svg = await chart();
  svg.setPointerCapture = () => {};
  const point = (clientX: number) => ({ clientX, button: 0, pointerId: 1 });
  fireEvent.pointerDown(svg, point(628));
  fireEvent.pointerMove(svg, point(400));
  fireEvent.pointerUp(svg, point(342)); // to the left works too
  await waitFor(() => expect(lastSpan()).toEqual([NOON + 3_600_000, end]));
  const before = asked.length;
  fireEvent.pointerDown(svg, point(300));
  fireEvent.pointerUp(svg, point(302)); // only a click
  expect(asked).toHaveLength(before);
});

test("a run that goes on is loaded again on request", async () => {
  const { rerender } = render(<HistoryView kept={{ ...KEPT, runs: [{ ...RUN, goes_on: true }, OLD] }} />);
  await chart();
  screen.getByText("goes on");
  details[2] = { end: at(7300) };
  fireEvent.click(screen.getByRole("button", { name: "Load the latest data" }));
  await waitFor(() => expect(lastSpan()[1]).toBe(NOON + 7_300_000));

  // A newer run does not take the place of the one that somebody looks at.
  const newest = { ...RUN, run: 3, goes_on: true };
  rerender(<HistoryView kept={{ ...KEPT, runs: [newest, RUN, OLD] }} />);
  expect(screen.getAllByRole("button", { pressed: true })).toHaveLength(1);
  expect(lastPoints().get("run")).toBe("2");
  expect(screen.queryByRole("button", { name: "Load the latest data" })).toBeNull();
});

test("without data, the screen says why", () => {
  render(<HistoryView kept={{ ...KEPT, runs: [], error: "database or disk is full" }} />);
  screen.getByText(/Nothing has been saved yet/);
  expect(screen.getByRole("alert").textContent).toContain("disk is full");
  expect(asked).toEqual([]);
});

test("the names of the values", () => {
  expect(
    [LOAD, value("heap", "demo_heap", "most_used"), READS, value("net", "eth0", "percent")].map(labelOf),
  ).toEqual(["CPU 0: load", "demo_heap: most used", "sensor: reads", "eth0: percent"]);
  const [one, two] = [value("threads", "worker", "cpu_percent", "0x1"), value("threads", "worker", "cpu_percent", "0x2")];
  expect(findSame([one, two], { ...two })).toBe(two);
  expect(findSame([one, two], READS)).toBeUndefined();
});

test("two values with the same name can be told apart", async () => {
  details[2] = { values: [value("threads", "worker", "priority", "0x1"), value("threads", "worker", "priority", "0x2")] };
  render(<HistoryView kept={KEPT} />);
  await chart();
  expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual([
    "worker: priority (0x1)",
    "worker: priority (0x2)",
  ]);
});
