import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Page } from "./App.tsx";
import type { Target } from "./api.ts";
import { hearNothing, receive, START, type Dashboard } from "./dashboard.ts";
import { isSimulator } from "./simulator.ts";
import { answers, at, NOON, TARGET, THREADS } from "./samples.ts";

beforeEach(() => {
  window.location.hash = "";
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** Stand in for zri serve. Returns what the page has posted. */
function answer(status: number, body: object): object[] {
  const posted: object[] = [];
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url !== "/api/target") {
      return Response.json({ runs: ["192.0.2.1:4243", "192.0.2.9:4243", "192.0.2.1:4243"].map((address) => ({ address })) });
    }
    posted.push(JSON.parse(String(options.body)));
    return Response.json(body, { status });
  });
  return posted;
}

function enter(address: string) {
  fireEvent.change(screen.getByLabelText("Address of the target"), { target: { value: address } });
  fireEvent.click(screen.getByRole("button", { name: "Connect" }));
}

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

test("without a target, the page asks for one and shows no fault", async () => {
  const posted = answer(200, {});
  const none = answers(0, 0, { address: null, state: "no_target", firmware: null, updated: null, uptime_ms: null });
  none.threads = none.metrics = { data: null, missing: "no target has been chosen" };
  const { container } = show(receive(START, none, NOON));
  screen.getByText("No target");
  expect(screen.queryByText(/No connection/)).toBeNull();
  expect(container.querySelector(".stale")).toBeNull();
  await vi.waitFor(() => expect(container.querySelectorAll("option")).toHaveLength(2)); // each address once

  enter(" 192.0.2.1 ");
  await vi.waitFor(() => expect(posted).toEqual([{ host: "192.0.2.1" }]));
});

test("another target can be chosen on every screen", async () => {
  const posted = answer(400, { error: "port must be a whole number from 1 to 65535" });
  for (const path of ["#/", "#/metrics", "#/threads", "#/history", "#/boot", "#/trace"]) {
    show(dashboard(), path);
    screen.getByRole("button", { name: "Change target" });
    cleanup();
  }
  show(dashboard());
  expect(screen.queryByLabelText("Address of the target")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Change target" }));
  enter("192.0.2.1:99999");
  await screen.findByText(/^Not changed: port must be/);
  expect(posted).toEqual([{ host: "192.0.2.1", port: 99999 }]);

  for (const wrong of ["192.0.2.1:", "http://192.0.2.1", "a b", "fe80::1"]) {
    enter(wrong);
    await screen.findByText(/^Not changed: write a name or an IPv4 address/);
  }
  expect(posted).toHaveLength(1);

  answer(200, {});
  enter("board.local:4244");
  await vi.waitFor(() => expect(screen.queryByLabelText("Address of the target")).toBeNull()); // closed again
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
