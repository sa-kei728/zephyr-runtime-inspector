// The dashboard with a firmware that has 500 values and 64 threads, when the page has ten minutes of them.
//
// Without ZRI_LARGE_MINUTES, the ten minutes are filled up faster, and the limits are loose, because the computers of
// GitHub Actions are not always equally fast. ZRI_LARGE_MINUTES=10 waits for real, and applies those of the requirements.

import type { Page } from "@playwright/test";
import { expect, test } from "./backend.ts";

const MINUTES = Number(process.env.ZRI_LARGE_MINUTES ?? 0);
const LONGEST_MS = MINUTES ? 200 : 1000; // REQ-044
const LONGEST_INTERVAL_MS = MINUTES ? 1500 : 3000; // REQ-042: each second, and half of one for what varies
const FASTER = 20;
const LOOKS = 600; // in ten minutes

declare global {
  interface Window {
    faster: number;
    updates: number[]; // when the last value on the Metrics screen changed
    act: (action: () => void, isDone: () => boolean) => Promise<number>;
  }
}

test.use({ mode: "large" });

/** Runs in the page before its own scripts. */
function prepare() {
  window.faster = 1;
  const original = window.setTimeout;
  window.setTimeout = ((run: TimerHandler, ms = 0, ...rest: unknown[]) =>
    original(run, ms / window.faster, ...rest)) as typeof setTimeout;

  window.updates = [];
  let last: string | null | undefined;
  new MutationObserver(() => {
    const value = document.querySelector("section[aria-label^=Statistics] tr:last-child td")?.textContent;
    if (value && last && value !== last) window.updates.push(performance.now());
    last = value;
  }).observe(document, { subtree: true, childList: true, characterData: true });

  /** Return the milliseconds until the browser has drawn what the action changes. */
  window.act = async (action, isDone) => {
    const start = performance.now();
    action();
    while (!isDone()) await new Promise(requestAnimationFrame);
    await new Promise(requestAnimationFrame);
    await new Promise((resolve) => original(resolve));
    return performance.now() - start;
  };
}

const goTo = (page: Page, screen: string, ready: string) =>
  page.evaluate(
    ([screen, ready]) => {
      const link = [...document.querySelectorAll<HTMLElement>("nav a")].find((a) => a.textContent === screen)!;
      const isDone = () => link.ariaCurrent === "page" && document.querySelector(ready!) !== null;
      return window.act(() => link.click(), isDone);
    },
    [screen, ready],
  );

const chooseValue = (page: Page, i: number) =>
  page.evaluate((i) => {
    const button = document.querySelectorAll<HTMLElement>("section[aria-label^=Statistics] th button")[i]!;
    const title = () => document.querySelector("section[aria-label=Trend] figcaption span")?.textContent;
    return window.act(
      () => button.click(),
      () => title() === button.textContent,
    );
  }, i);

const choosePastValue = (page: Page, i: number) =>
  page.evaluate((i) => {
    const select = document.querySelector<HTMLSelectElement>("section[aria-label=Run] select")!;
    const option = select.querySelectorAll<HTMLOptionElement>("optgroup[label^=Stat] option")[i]!;
    const title = () => document.querySelector("section[aria-label=Run] figcaption span")?.textContent;
    return window.act(
      () => {
        select.value = option.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      },
      () => title() === option.textContent && !document.querySelector("[aria-busy=true]"),
    );
  }, i);

test("F12-1, F12-2: many values are updated each second, and the page answers at once", async ({ page, backend }) => {
  test.setTimeout((MINUTES + 4) * 60_000);
  await page.addInitScript(prepare);
  await page.goto(backend.url);
  await expect(page.getByText("Connected")).toBeVisible();

  if (!MINUTES) {
    await backend.tell("fast");
    await page.evaluate((faster) => (window.faster = faster), FASTER);
    const looks = async () => (await page.getByTestId("line").getAttribute("d"))?.split("L").length ?? 0;
    await expect.poll(looks, { timeout: 180_000, intervals: [1000] }).toBeGreaterThan(LOOKS);
    await page.evaluate(() => (window.faster = 1));
    await backend.tell("normal");
  }
  await page.getByRole("link", { name: "Metrics" }).click();
  await expect(page.getByRole("region", { name: /^Statistics/ }).getByRole("row")).toHaveCount(1 + 475);
  await page.waitForTimeout(3000);
  await page.evaluate(() => (window.updates = []));
  await page.waitForTimeout(MINUTES ? MINUTES * 60_000 : 10_000);
  const updates = await page.evaluate(() => window.updates);
  const intervals = updates.slice(1).map((time, i) => time - updates[i]!);

  const times: Record<string, number[]> = {};
  const note = async (name: string, action: Promise<number>) => {
    (times[name] ??= []).push(await action);
    await page.waitForTimeout(130); // so that the actions come at different times between two updates
  };
  for (let i = 0; i < 10; i++) {
    await note("choose a value", chooseValue(page, 20 + i * 40));
    await note("to Threads", goTo(page, "Threads", "section[aria-label=Threads] tr:nth-child(64)"));
    await note("to Overview", goTo(page, "Overview", "[data-testid=line]"));
    await note("to History", goTo(page, "History", "section[aria-label=Run] [data-testid=line]"));
    await note("choose a past value", choosePastValue(page, 20 + i * 40));
    await note("to Boot", goTo(page, "Boot", "section[aria-label=Boot] table"));
    await note("to Trace", goTo(page, "Trace", "section[aria-label=Trace]"));
    await note("to Metrics", goTo(page, "Metrics", "section[aria-label=Trend] [data-testid=line]"));
  }

  const longest = (all: number[]) => Math.round(Math.max(...all));
  console.log(`${updates.length} updates, at most ${longest(intervals)} ms apart. The longest times in ms:`);
  console.log(Object.fromEntries(Object.entries(times).map(([name, all]) => [name, longest(all)])));
  expect(intervals.length).toBeGreaterThan(MINUTES ? MINUTES * 60 * 0.95 : 5);
  expect(longest(intervals)).toBeLessThan(LONGEST_INTERVAL_MS);
  expect(longest(Object.values(times).flat())).toBeLessThan(LONGEST_MS);
});
