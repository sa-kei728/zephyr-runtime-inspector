import { expect, test } from "vitest";
import { shareOf, uptime } from "./format.ts";
import { bandPath, linePath, nearest, rangeOf, ticks } from "./plot.ts";

test("ticks are clean numbers around the values", () => {
  expect(ticks([0, 100])).toEqual([0, 50, 100]);
  expect(ticks([3, 47])).toEqual([0, 10, 20, 30, 40, 50]);
  expect(ticks([1000, 1003])).toEqual([1000, 1001, 1002, 1003]);
  expect(ticks([0.1, 0.3])).toEqual([0.1, 0.15, 0.2, 0.25, 0.3]);
  expect(ticks([-5, 5])).toEqual([-5, 0, 5]);
});

test("ticks never stand on one number only", () => {
  for (const value of [0, 7, -3, 2 ** 53, 1e-9]) {
    const found = ticks([value, value]);
    expect(found.length).toBeGreaterThan(1);
    expect(found.length).toBeLessThan(8);
    expect(found[0]).toBeLessThanOrEqual(value);
    expect(found.at(-1)).toBeGreaterThanOrEqual(value);
  }
});

test("the line has a hole where data is missing", () => {
  const point = (time: number, startsSegment = false) => ({ time, value: time, startsSegment });
  const same = (value: number) => value;
  expect(linePath([point(1, true), point(2), point(5, true), point(6)], same, same)).toBe(
    "M1.0,1.0L1.0,1.0L2.0,2.0M5.0,5.0L5.0,5.0L6.0,6.0",
  );
  expect(nearest([point(1), point(2), point(5)], 3)).toBe(1);
});

test("the band goes along the highest values and back along the lowest ones", () => {
  const point = (time: number, low: number, high: number, startsSegment = false) => ({
    time,
    value: (low + high) / 2,
    extent: [low, high] as const,
    startsSegment,
  });
  const same = (value: number) => value;
  const points = [point(1, 0, 4, true), point(2, 1, 9), point(5, 3, 3, true)];
  expect(bandPath(points, same, same)).toBe("M1.0,4.0L2.0,9.0L2.0,1.0L1.0,0.0ZM5.0,3.0L5.0,3.0Z");
  expect(bandPath([], same, same)).toBe("");
  expect(rangeOf(points)).toEqual([0, 9]);
});

test("numbers for people", () => {
  expect([999, 61_000, 3_600_000, 90_000_000].map(uptime)).toEqual(["0 s", "1 min 1 s", "1 h 0 min", "1 d 1 h"]);
  expect([shareOf(1, 4), shareOf(null, 4), shareOf(0, 0), shareOf(1, null)]).toEqual([25, null, null, null]);
});
