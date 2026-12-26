import { useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { clock, compact } from "./format.ts";
import type { Point } from "./history.ts";
import { linePath, nearest, rangeOf, scale, ticks, type Range } from "./plot.ts";

const HEIGHT = 200;
const LEFT = 56;
const RIGHT = 12;
const TOP = 10;
const BOTTOM = 24;
const SHORTEST_SPAN_MS = 60_000;

interface TrendProps {
  title: string;
  points: readonly Point[];
  now: number; // the end of the time axis, so that missing data at the end shows as a hole
  show: (value: number) => string;
  range?: Range; // without it, the axis follows the values
}

export function Trend({ title, points, now, show, range }: TrendProps) {
  const [width, setWidth] = useState(640);
  const [chosen, setChosen] = useState<number | null>(null); // time of a point
  const [showsTable, setShowsTable] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (!box.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(entry!.contentRect.width, 200)));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const last = points.at(-1);
  const end = Math.max(now, last?.time ?? 0);
  const start = Math.min(points[0]?.time ?? end, end - SHORTEST_SPAN_MS);
  const marks = ticks(range ?? rangeOf(points));
  const x = scale([start, end], [LEFT, width - RIGHT]);
  const y = scale([marks[0]!, marks.at(-1)!], [HEIGHT - BOTTOM, TOP]);
  const at = chosen === null || !points.length ? null : nearest(points, chosen);
  const point = at === null ? null : points[at]!;

  const follow = (event: PointerEvent<SVGSVGElement>) => {
    if (!points.length) return;
    const time = scale([LEFT, width - RIGHT], [start, end])(
      event.clientX - event.currentTarget.getBoundingClientRect().left,
    );
    setChosen(points[nearest(points, time)]!.time);
  };
  const step = (event: KeyboardEvent) => {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!by || !points.length) return;
    event.preventDefault();
    const next = (at ?? points.length - 1) + by;
    setChosen(points[Math.min(Math.max(next, 0), points.length - 1)]!.time);
  };

  return (
    <figure className="trend">
      <figcaption>
        <span>{title}</span>
        <strong>{last ? show(last.value) : "no data"}</strong>
      </figcaption>
      <div className="plot" ref={box}>
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          tabIndex={0}
          aria-label={`${title} over time. Use the left and right arrow keys to read the values.`}
          onPointerMove={follow}
          onPointerLeave={() => setChosen(null)}
          onKeyDown={step}
          onBlur={() => setChosen(null)}
        >
          {marks.map((mark) => (
            <g key={mark}>
              <line className="grid" x1={LEFT} x2={width - RIGHT} y1={y(mark)} y2={y(mark)} />
              <text x={LEFT - 8} y={y(mark)} dy="0.32em" textAnchor="end">
                {compact(mark)}
              </text>
            </g>
          ))}
          <text x={LEFT} y={HEIGHT - 6}>
            {clock(start)}
          </text>
          <text x={width - RIGHT} y={HEIGHT - 6} textAnchor="end">
            {clock(end)}
          </text>
          <path className="line" d={linePath(points, x, y)} data-testid="line" />
          {point && (
            <>
              <line className="crosshair" x1={x(point.time)} x2={x(point.time)} y1={TOP} y2={HEIGHT - BOTTOM} />
              <circle className="dot" cx={x(point.time)} cy={y(point.value)} r={5} />
            </>
          )}
        </svg>
        {point && (
          <div
            className={x(point.time) > width / 2 ? "tooltip before" : "tooltip"}
            style={{ left: x(point.time), top: TOP }}
            role="status"
          >
            <strong>{show(point.value)}</strong> {clock(point.time)}
          </div>
        )}
      </div>
      <details onToggle={(event) => setShowsTable(event.currentTarget.open)}>
        <summary>Show as a table</summary>
        {showsTable && (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th className="number">{title}</th>
                </tr>
              </thead>
              <tbody>
                {points.toReversed().map(({ time, value }) => (
                  <tr key={time}>
                    <td>{clock(time)}</td>
                    <td className="number">{show(value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </details>
    </figure>
  );
}

/** A small line without axes. The number beside it says what it is. */
export function Sparkline({ points, now, range }: { points: readonly Point[]; now: number; range?: Range }) {
  const [width, height] = [120, 24];
  const [low, high] = range ?? rangeOf(points);
  const end = Math.max(now, points.at(-1)?.time ?? 0);
  const start = Math.min(points[0]?.time ?? end, end - SHORTEST_SPAN_MS);
  const x = scale([start, end], [2, width - 2]);
  const y = low === high ? () => height / 2 : scale([low, high], [height - 3, 3]);
  return (
    <svg className="sparkline" width={width} height={height} aria-hidden="true">
      <path className="line" d={linePath(points, x, y)} />
    </svg>
  );
}

export function Meter({ share, isHigh = false }: { share: number | null; isHigh?: boolean }) {
  if (share === null) return null;
  return (
    <svg className={isHigh ? "meter high" : "meter"} width={80} height={8} aria-hidden="true">
      <rect className="track" width={80} height={8} rx={4} />
      <rect className="fill" width={Math.min(share, 100) * 0.8} height={8} rx={4} />
    </svg>
  );
}
