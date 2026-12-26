import { describe, expect, test } from "vitest";
import type { Answers } from "./api.ts";
import { hearNothing, isLive, receive, START, type Dashboard } from "./dashboard.ts";
import { KEPT_MS, keyOf, pointsOf } from "./history.ts";
import { answers, at, NOON } from "./samples.ts";

const LOAD = keyOf.load(0);

function follow(...steps: Array<[seconds: number, answers: Answers | null]>): Dashboard {
  return steps.reduce(
    (dashboard, [seconds, given]) =>
      given ? receive(dashboard, given, NOON + seconds * 1000) : hearNothing(dashboard),
    START,
  );
}

const loads = (dashboard: Dashboard) =>
  pointsOf(dashboard.history, LOAD).map(({ value, startsSegment }) => (startsSegment ? `|${value}` : `${value}`));

describe("the history", () => {
  test("has each report once", () => {
    expect(loads(follow([0, answers(0, 1)], [1, answers(1, 2)], [2, answers(1, 2)], [3, answers(2, 3)]))).toEqual([
      "|1",
      "2",
      "3",
    ]);
  });

  test("forgets what is older than ten minutes", () => {
    const kept = KEPT_MS / 1000;
    const steps = [0, 4, kept, kept + 2].map((s): [number, Answers] => [s, answers(s, s)]);
    expect(pointsOf(follow(...steps).history, LOAD).map((point) => point.value)).toEqual([4, kept, kept + 2]);
  });

  test("has a hole where the connection was lost", () => {
    const lost = { state: "disconnected", error: "gone" } as const;
    expect(loads(follow([0, answers(0, 1)], [1, answers(0, 1, lost)], [2, answers(2, 2)], [3, answers(3, 3)]))).toEqual(
      ["|1", "|2", "3"],
    );
  });

  test("has a hole for a gap that ended before the page asked again", () => {
    const gaps = [{ start: at(0.5), end: at(0.8), restarted: true }];
    expect(loads(follow([0, answers(0, 1)], [1, answers(1, 2, { gaps })], [2, answers(2, 3, { gaps })]))).toEqual([
      "|1",
      "|2",
      "3",
    ]);
  });

  test("has a hole where a trace was recorded", () => {
    const recording = { state: "recording" } as const;
    expect(loads(follow([0, answers(0, 1)], [1, answers(0, 1, recording)], [9, answers(9, 2)]))).toEqual(["|1", "|2"]);
  });

  test("has a hole where zri serve did not answer", () => {
    expect(loads(follow([0, answers(0, 1)], [1, null], [2, answers(2, 2)]))).toEqual(["|1", "|2"]);
  });

  test("has a hole where the browser let the page sleep", () => {
    expect(loads(follow([0, answers(0, 1)], [60, answers(60, 2)], [61, answers(61, 3)]))).toEqual(["|1", "|2", "3"]);
  });

  test("has a hole where only this value was missing", () => {
    const without = answers(1);
    without.metrics.data!.sources.cpu.items = [{ cpu: 0, percent: null }];
    expect(loads(follow([0, answers(0, 1)], [1, without], [2, answers(2, 0)]))).toEqual(["|1", "|0"]);
  });

  test("keeps threads with the same name apart", () => {
    expect(keyOf.thread("0x10", "worker")).not.toBe(keyOf.thread("0x20", "worker"));
  });
});

test("nothing of the target before remains", () => {
  const other = answers(2, 3, { address: "192.0.2.1:4243" });
  const changed = follow([0, answers(0, 1)], [1, answers(1, 2)], [2, other]);
  expect(loads(changed)).toEqual(["|3"]);
  expect(changed.changes).toBe(1);

  const waiting = answers(2, 0, { address: "192.0.2.1:4243", state: "disconnected" });
  waiting.threads = waiting.metrics = { data: null, missing: "the Target has not sent this yet" };
  expect(loads(follow([0, answers(0, 1)], [1, answers(1, 2)], [2, waiting], [3, answers(3, 9, other.target)]))).toEqual([
    "|9",
  ]);
});

test("values are live only while the target reports", () => {
  expect(isLive(START)).toBe(false);
  expect(isLive(follow([0, answers(0)]))).toBe(true);
  expect(isLive(follow([0, answers(0, 1, { state: "disconnected" })]))).toBe(false);
  expect(isLive(follow([0, answers(0, 1, { state: "recording" })]))).toBe(false);
  expect(isLive(follow([0, answers(0)], [1, null]))).toBe(false);
});
