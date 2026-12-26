import type { Memory } from "./api.ts";

const NUMBER = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const COMPACT = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const MOMENT = new Intl.DateTimeFormat("sv-SE", { dateStyle: "short", timeStyle: "medium" });
const TIME = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });

export const UNKNOWN = "–";

export function number(value: number | null | undefined): string {
  return value === null || value === undefined ? UNKNOWN : NUMBER.format(value);
}

export function percent(value: number | null | undefined): string {
  return value === null || value === undefined ? UNKNOWN : `${value.toFixed(1)}%`;
}

export function change(value: number | null): string {
  return value !== null && value > 0 ? `+${number(value)}` : number(value);
}

export function bytes(value: number | null | undefined): string {
  return value === null || value === undefined ? UNKNOWN : `${number(value)} B`;
}

export function compact(value: number): string {
  return Math.abs(value) < 10_000 ? number(value) : COMPACT.format(value);
}

export function ms(value: number | null): string {
  return value === null ? "not measurable" : `${value.toFixed(3)} ms`;
}

/** Local time of day. */
export function clock(time: number | string): string {
  return TIME.format(new Date(time));
}

/** Local date and time, such as 2026-12-26 14:05:09. */
export function moment(time: number | string): string {
  return MOMENT.format(new Date(time));
}

export function megabytes(value: number): string {
  return `${NUMBER.format(Number((value / 1e6).toFixed(1)))} MB`;
}

export function uptime(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  const parts = [Math.floor(seconds / 86400), Math.floor(seconds / 3600) % 24, Math.floor(seconds / 60) % 60];
  const units = ["d", "h", "min"];
  const first = parts.findIndex((part) => part > 0);
  if (first < 0) return `${seconds} s`;
  return [...parts.map((part, i) => `${part} ${units[i]}`).slice(first), `${seconds % 60} s`].slice(0, 2).join(" ");
}

export function sizeOf({ used, free }: Memory): number | null {
  return used === null || free === null ? null : used + free;
}

export function shareOf(used: number | null, size: number | null): number | null {
  return used === null || !size ? null : (used * 100) / size;
}
