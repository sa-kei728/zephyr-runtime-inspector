import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test } from "vitest";
import { Page } from "./App.tsx";
import type { Target } from "./api.ts";
import { hearNothing, receive, START, type Dashboard } from "./dashboard.ts";
import { isSimulator } from "./simulator.ts";
import { answers, at, NOON, TARGET, THREADS } from "./samples.ts";

beforeEach(() => {
  window.location.hash = "";
});
afterEach(cleanup);

const dashboard = (target: Partial<Target> = {}) => receive(START, answers(0, 10, target), NOON);

function show(state: Dashboard, path = "#/") {
  window.location.hash = path;
  return render(<Page dashboard={state} />);
}

test("simulators are named, and real boards are not", () => {
  expect(["native_sim", "native_sim/native/64", "qemu_x86", "qemu_cortex_m3"].every(isSimulator)).toBe(true);
  expect(["frdm_mcxn947", "my_qemu_board"].some(isSimulator)).toBe(false);
  show(dashboard());
  expect(screen.queryByText(/real hardware/)).toBeNull();
  cleanup();
  show(dashboard({ firmware: { ...TARGET.firmware!, board: "qemu_x86" } }));
  screen.getByText(/do not represent the performance of real hardware/);
});

test("old values do not look like those of now", () => {
  const { container } = show(dashboard({ state: "disconnected", error: "Connection refused" }));
  screen.getByText("Disconnected");
  screen.getByText(/Connection refused.*The values below are from/);
  expect(container.querySelector(".stale")).not.toBeNull();
  cleanup();

  show(hearNothing(dashboard()));
  screen.getByText("zri serve does not answer");
  cleanup();

  show(dashboard({ state: "recording" }));
  screen.getByText("Recording a trace");
  expect(screen.queryByText("Disconnected")).toBeNull();
  cleanup();

  expect(show(dashboard()).container.querySelector(".stale")).toBeNull();
});

test("the overview warns about what needs attention", () => {
  const gaps = [
    { start: at(-9), end: at(-8), restarted: false },
    { start: at(-7), end: at(-5), restarted: true },
  ];
  show(dashboard({ gaps, elf_error: "not an ELF file" }));
  const warnings = within(screen.getByRole("region", { name: "Warnings" })).getAllByRole("listitem");
  expect(warnings.map((item) => item.textContent)).toEqual([
    "worker has used 80.1% of its stack (801 of 1,000 B).",
    expect.stringMatching(/^The target has started again once\./),
    expect.stringMatching(/not an ELF file$/),
  ]);
});

test("without problems, there are no warnings", () => {
  const calm = answers(0);
  calm.threads = { data: { ...THREADS, threads: THREADS.threads.slice(1) }, missing: null };
  show(receive(START, calm, NOON));
  expect(screen.queryByRole("region", { name: "Warnings" })).toBeNull();
});

test("what is not collected is not shown as 0", () => {
  show(dashboard(), "#/metrics");
  const stats = screen.getByRole("region", { name: /Statistics/ });
  expect(stats.textContent).toContain("Not collected. The firmware needs CONFIG_STATS=y.");
  expect(screen.getByRole("region", { name: "Memory slabs" }).textContent).toContain("The firmware has none.");
});

test("network values that are 0 are shown on request", () => {
  show(dashboard(), "#/metrics");
  expect(screen.queryByText("eth0: errors")).toBeNull();
  fireEvent.click(screen.getByRole("checkbox"));
  screen.getByText("eth0: errors");
});

test("a chosen value is drawn with its change", () => {
  show(dashboard(), "#/metrics");
  const trend = screen.getByRole("region", { name: "Trend" });
  within(trend).getByText("Load of CPU 0");
  fireEvent.click(screen.getByRole("button", { name: "eth0: bytes_sent" }));
  within(trend).getByText("eth0: bytes_sent");
  within(trend).getByText("+500");
  fireEvent.click(screen.getByRole("button", { name: "demo_heap" }));
  within(trend).getByText("Used in demo_heap");
});

test("the values of a chart can be read with the keyboard and in a table", () => {
  const later = receive(dashboard(), answers(1, 30), NOON + 1000);
  show(later, "#/metrics");
  const trend = within(screen.getByRole("region", { name: "Trend" }));
  const chart = trend.getByRole("img");
  fireEvent.keyDown(chart, { key: "ArrowLeft" });
  expect(trend.getByRole("status").textContent).toMatch(/^10\.0%/);
  fireEvent.keyDown(chart, { key: "ArrowRight" });
  expect(trend.getByRole("status").textContent).toMatch(/^30\.0%/);
});

test("threads", () => {
  show(dashboard(), "#/threads");
  const [, ...rows] = screen.getAllByRole("row");
  expect(rows).toHaveLength(3);
  expect(rows[0]!.textContent).toMatch(/worker25\.0%5801 B \(80\.1%\)1,000 BStack low/);
  expect(rows[1]!.textContent).not.toContain("Stack low"); // exactly 80%
  expect(rows[2]!.textContent).toMatch(/odd–-2not measured/);
});

test("a feature that the firmware lacks says what turns it on", () => {
  const given = answers(0);
  given.threads = { data: null, missing: "Build it with CONFIG_ZRI_THREADS=y." };
  show(receive(START, given, NOON), "#/threads");
  screen.getByText(/CONFIG_ZRI_THREADS=y/);
});
