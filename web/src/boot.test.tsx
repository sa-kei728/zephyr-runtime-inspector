import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { BootCard, CompareCard, ComparisonView } from "./boot.tsx";
import { BOOT, COMPARISON } from "./samples.ts";
import { TraceCard } from "./trace.tsx";

afterEach(cleanup);

const rows = () =>
  screen
    .getAllByRole("row")
    .slice(1)
    .map((row) => row.textContent);

test("the steps are in the order of the boot, or the slowest first", () => {
  render(<BootCard boot={BOOT} />);
  const inOrder = [
    "1PRE_KERNEL_1not measurableuart_init (uart@40)",
    "2POST_KERNEL1.000 msfast_init",
    "3POST_KERNEL5.000 msslow_initFailed (-5)",
  ];
  expect(rows()).toEqual(inOrder);
  fireEvent.click(screen.getByLabelText("Slowest first"));
  expect(rows()).toEqual(inOrder.toReversed());
});

test("a time that is not there says why", () => {
  render(<BootCard boot={BOOT} />);
  screen.getByText("10.000 ms");
  screen.getByText("zri_app_ready() has not been called");
  screen.getByText(/Counted from the start of step 2 \(fast_init\), not from power-on/);
  cleanup();
  render(<BootCard boot={{ ...BOOT, main_ms: null, counted_from_step: null }} />);
  expect(screen.getAllByText("unknown")).toHaveLength(2);
});

test("a boot without names cannot be saved or compared", () => {
  const boot = { ...BOOT, result: null };
  render(<BootCard boot={boot} />);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: /Save/ }).disabled).toBe(true);
  screen.getByText(/--elf/);
  cleanup();
  render(<CompareCard running={boot} />);
  screen.getByLabelText("New result");
});

test("a comparison without the files says what is missing", async () => {
  render(<CompareCard running={BOOT} />);
  fireEvent.submit(screen.getByRole("button", { name: "Compare" }).closest("form")!);
  expect((await screen.findByRole("alert")).textContent).toBe("Cannot compare: Choose the old result.");
});

test("the verdict of a comparison", () => {
  const slow = { name: "slow_init", old_ms: 4, new_ms: 6, increase_ms: 2, slower: true };
  const fast = { name: "fast_init", old_ms: 0, new_ms: 0.5, increase_ms: 0.5, slower: false };
  const verdict = () => screen.getByRole("status").textContent;

  render(<ComparisonView comparison={COMPARISON} />);
  expect(verdict()).toBe("Nothing got slower by more than allowed.");
  expect(screen.queryByText(/simulator/)).toBeNull();
  expect(rows()).toEqual(["main()10.000 ms10.000 ms0.000 ms (0%)", "ready–20.000 ms–"]);
  cleanup();

  render(<ComparisonView comparison={{ ...COMPARISON, worse: true, changed: [slow, fast] }} />);
  expect(verdict()).toBe("Slower: slow_init");
  expect(rows().slice(0, 2)).toEqual([
    "slow_init4.000 ms6.000 ms+2.000 ms (+50%)Slower",
    "fast_init0.000 ms0.500 ms+0.500 ms",
  ]);
  cleanup();

  render(<ComparisonView comparison={{ ...COMPARISON, worse: true, no_longer_ready: true }} />);
  expect(verdict()).toMatch(/^Not ready/);
  cleanup();

  const old = { ...COMPARISON.old, board: "native_sim" };
  render(<ComparisonView comparison={{ ...COMPARISON, old, warnings: ["the boards differ"] }} />);
  screen.getByText(/do not represent the performance of real hardware/);
  screen.getByText("the boards differ");
});

test("a trace that cannot be recorded says why", () => {
  const start = () => screen.getByRole<HTMLButtonElement>("button", { name: "Start" });
  render(<TraceCard trace={{ state: "none", cannot_start: "start zri serve with --zephyr" }} />);
  expect(start().disabled).toBe(true);
  screen.getByText(/--zephyr/);
  cleanup();
  render(<TraceCard trace={{ state: "none", cannot_start: null }} />);
  expect(start().disabled).toBe(false);
  cleanup();
  render(<TraceCard trace={{ state: "recording", cannot_start: "another trace is not finished yet", ms: 500 }} />);
  expect(start().disabled).toBe(true);
  expect(within(screen.getByRole("status")).getByText("Recording for 500 ms")).toBeTruthy();
  expect(screen.queryByText(/Cannot record/)).toBeNull();
  cleanup();
  render(<TraceCard trace={{ state: "failed", cannot_start: null, ms: 500, error: "connection lost" }} />);
  screen.getByText(/failed: connection lost/);
});
