import { useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { clock, compact, moment } from "./format.ts";
import type { Point } from "./history.ts";
import { bandPath, linePath, nearest, rangeOf, scale, ticks, type Range } from "./plot.ts";

const HEIGHT = 200;
const LEFT = 56;
const RIGHT = 12;
const TOP = 10;
const BOTTOM = 24;
const SHORTEST_SPAN_MS = 60_000;
const SHORTEST_DRAG = 5; // pixels. Less is a click

interface TrendProps {
  title: string;
  points: readonly Point[];
  now?: number; // the end of the time axis, so that missing data at the end shows as a hole
  show: (value: number) => string;
  range?: Range; // without it, the axis follows the values
  past?: { span: Range; zoom: (span: Range) => void }; // the time axis, instead of the last minutes
}

export function Trend({ title, points, now = 0, show, range, past }: TrendProps) {
  const [width, setWidth] = useState(640);
  const [chosen, setChosen] = useState<number | null>(null); // time of a point
  const [showsTable, setShowsTable] = useState(false);
  const [drag, setDrag] = useState<Range | null>(null); // from where to where, in pixels
  const box = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (!box.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(entry!.contentRect.width, 200)));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const last = points.at(-1);
  const recentEnd = Math.max(now, last?.time ?? 0);
  const [start, end] = past?.span ?? [Math.min(points[0]?.time ?? recentEnd, recentEnd - SHORTEST_SPAN_MS), recentEnd];
  const when = past ? moment : clock;
  const [lowest, highest] = rangeOf(points);
  const text = ({ value, extent }: Point) =>
    extent && extent[0] !== extent[1] ? `${show(extent[0])} to ${show(extent[1])}, ${show(value)} on average` : show(value);
  const marks = ticks(range ?? rangeOf(points));
  const x = scale([start, end], [LEFT, width - RIGHT]);
  const y = scale([marks[0]!, marks.at(-1)!], [HEIGHT - BOTTOM, TOP]);
  const at = chosen === null || !points.length ? null : nearest(points, chosen);
  const point = at === null ? null : points[at]!;

  const timeAt = scale([LEFT, width - RIGHT], [start, end]);
  const placeOf = (event: PointerEvent<SVGSVGElement>) =>
    Math.min(Math.max(event.clientX - event.currentTarget.getBoundingClientRect().left, LEFT), width - RIGHT);
  const follow = (event: PointerEvent<SVGSVGElement>) => {
    if (drag) setDrag([drag[0], placeOf(event)]);
    if (points.length) setChosen(points[nearest(points, timeAt(placeOf(event)))]!.time);
  };
  const startDrag = (event: PointerEvent<SVGSVGElement>) => {
    if (!past || event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId); // the drag may end beside the chart
    setDrag([placeOf(event), placeOf(event)]);
  };
  const endDrag = (event: PointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    const [from, to] = [drag[0], placeOf(event)].toSorted((a, b) => a - b) as [number, number];
    if (to - from >= SHORTEST_DRAG) past?.zoom([Math.floor(timeAt(from)), Math.ceil(timeAt(to))]);
    setDrag(null);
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
        <strong>
          {!last ? "no data" : !past ? show(last.value) : lowest === highest ? show(lowest) : `${show(lowest)} to ${show(highest)}`}
        </strong>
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
          onPointerDown={startDrag}
          onPointerUp={endDrag}
          onPointerCancel={() => setDrag(null)}
          className={past && "zoomable"}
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
            {when(start)}
          </text>
          <text x={width - RIGHT} y={HEIGHT - 6} textAnchor="end">
            {when(end)}
          </text>
          {past && <path className="band" d={bandPath(points, x, y)} data-testid="band" />}
          <path className="line" d={linePath(points, x, y)} data-testid="line" />
          {drag && (
            <rect
              className="selection"
              x={Math.min(...drag)}
              width={Math.abs(drag[1] - drag[0])}
              y={TOP}
              height={HEIGHT - BOTTOM - TOP}
            />
          )}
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
            <strong>{text(point)}</strong> {when(point.time)}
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
                {points.toReversed().map((point) => (
                  <tr key={point.time}>
                    <td>{when(point.time)}</td>
                    <td className="number">{text(point)}</td>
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
