// Where the marks of a chart go.

import type { Point } from "./history.ts";

export type Range = readonly [low: number, high: number];

/** Return clean numbers that enclose the values, at most about five steps apart. */
export function ticks([low, high]: Range): number[] {
  const span = high - low || Math.abs(high) || 1;
  const magnitude = 10 ** Math.floor(Math.log10(span / 4));
  const step = [1, 2, 5, 10].map((factor) => factor * magnitude).find((size) => span / size <= 4.5)!;
  const first = Math.floor(low / step);
  const last = Math.max(Math.ceil(high / step), first + 1);
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}

export function rangeOf(points: readonly Point[]): Range {
  let low = Infinity;
  let high = -Infinity;
  for (const { value, extent = [value, value] } of points) {
    low = Math.min(low, extent[0]);
    high = Math.max(high, extent[1]);
  }
  return points.length ? [low, high] : [0, 1];
}

export function scale([from, to]: Range, [start, end]: Range): (value: number) => number {
  return (value) => start + ((value - from) / (to - from || 1)) * (end - start);
}

/** Return the line, which has a hole wherever data is missing. */
export function linePath(points: readonly Point[], x: (time: number) => number, y: (value: number) => number): string {
  return points
    .map((point, i) => {
      const place = `${x(point.time).toFixed(1)},${y(point.value).toFixed(1)}`;
      if (i > 0 && !point.startsSegment) return `L${place}`;
      // A point without neighbors is a line of no length, which the round cap makes visible.
      return `M${place}L${place}`;
    })
    .join("");
}

/** Return the area between the lowest and the highest values, with the same holes as the line. */
export function bandPath(points: readonly Point[], x: (time: number) => number, y: (value: number) => number): string {
  const segments: Point[][] = [];
  for (const point of points) {
    if (point.startsSegment || segments.length === 0) segments.push([]);
    segments.at(-1)!.push(point);
  }
  return segments
    .map((segment) => {
      const edge = (side: 0 | 1) => (point: Point) =>
        `${x(point.time).toFixed(1)},${y((point.extent ?? [point.value, point.value])[side]).toFixed(1)}`;
      return `M${[...segment.map(edge(1)), ...segment.toReversed().map(edge(0))].join("L")}Z`;
    })
    .join("");
}

export function nearest(points: readonly Point[], time: number): number {
  let best = 0;
  points.forEach((point, i) => {
    if (Math.abs(point.time - time) < Math.abs(points[best]!.time - time)) best = i;
  });
  return best;
}
