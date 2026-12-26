// The built dashboard in a real browser, with zri serve and a stand-in for the Target.

import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { expect, test as base, type Page } from "@playwright/test";

// The command that starts Python. On Windows with Python only in WSL2: wsl -d Ubuntu-24.04 -- python3
const [command, ...options] = (process.env.ZRI_PYTHON ?? "python3").split(" ");

interface Backend {
  url: string;
  tell: (command: "stop" | "start" | "rebuild") => Promise<void>;
}

const test = base.extend<{ backend: Backend }>({
  backend: async ({ page }, use) => {
    const process = spawn(command!, [...options, "e2e/backend.py"], {
      cwd: fileURLToPath(new URL("..", import.meta.url)),
      stdio: ["pipe", "pipe", "inherit"],
    });
    const lines = createInterface({ input: process.stdout })[Symbol.asyncIterator]();
    const { port } = JSON.parse((await lines.next()).value ?? "");
    const url = `http://127.0.0.1:${port}/`;
    // WSL2 takes a moment to open the port to Windows.
    await expect(async () => expect((await fetch(url)).ok).toBe(true)).toPass();
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(String(error)));
    page.on("console", (message) => {
      if (/Content Security Policy|Warning:/.test(message.text())) problems.push(message.text());
    });
    await use({
      url,
      tell: async (text) => {
        process.stdin.write(`${text}\n`);
        await lines.next();
      },
    });
    process.stdin.end();
    await once(process, "exit");
    expect(problems).toEqual([]);
  },
});

const row = (page: Page, name: string) => page.getByRole("row").filter({ has: page.getByText(name, { exact: true }) });

test("F09-1, F09-4: values are updated without a click", async ({ page, backend }) => {
  await page.goto(backend.url);
  await expect(page.getByText("Connected")).toBeVisible();
  await expect(page.getByText(/Firmware 0\.1\.0 on qemu_x86/)).toBeVisible();
  await expect(page.getByText(/do not represent the performance of real hardware/)).toBeVisible();
  await expect(page.getByText(/worker has used 90\.0% of its stack/)).toBeVisible();

  const load = page.locator("figcaption strong");
  await expect(load).toHaveText(/%$/);
  const before = await load.textContent();
  await expect(load).not.toHaveText(before!);

  await page.getByRole("link", { name: "Threads" }).click();
  await expect(row(page, "worker")).toContainText("Stack low");
  await expect(row(page, "<b>odd</b>")).toContainText("not measured");
});

test("F09-7: any value can be followed", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/metrics`);
  await expect(row(page, "demo_heap")).toContainText("200 B");
  await expect(page.getByRole("region", { name: "Network" })).toContainText("CONFIG_NET_STATISTICS=y");

  await page.getByRole("button", { name: "sensor: reads" }).click();
  const trend = page.getByRole("region", { name: "Trend" });
  await expect(trend.locator("figcaption").nth(1)).toContainText("+2");
  await trend.getByRole("img").first().hover();
  await expect(trend.getByRole("status")).toContainText(/\d+ \d\d:\d\d:\d\d/);
  await trend.getByText("Show as a table").first().click();
  await expect(trend.getByRole("row")).not.toHaveCount(0);
});

test("F09-2: a boot is saved and compared with that of the running firmware", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/boot`);
  await expect(row(page, "spi_init (spi@40008000)")).toContainText("5.000 msspi_init (spi@40008000)Failed (-5)");
  const saving = page.waitForEvent("download");
  await page.getByRole("button", { name: "Save this result" }).click();
  const saved = await saving;
  expect(saved.suggestedFilename()).toMatch(/^boot-0\.1\.0-.*\.json$/);

  // A firmware from before, in which this step was faster.
  const old = JSON.parse(await readFile(await saved.path(), "utf8"));
  old.steps[3].end = old.steps[3].start + 12_000; // 1 ms
  const file = { name: "old.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(old)) };
  await page.getByLabel("Old result").setInputFiles(file);
  await page.getByRole("button", { name: "Compare" }).click();
  const comparison = page.getByRole("region", { name: "Compare" });
  await expect(comparison.getByRole("status")).toHaveText("Slower: spi_init (spi@40008000)");
  await expect(comparison.getByRole("row").nth(1)).toContainText("1.000 ms5.000 ms+4.000 ms (+400%)Slower");

  await comparison.getByLabel(/Allow a time/).fill("500");
  await page.getByRole("button", { name: "Compare" }).click();
  await expect(comparison.getByRole("status")).toHaveText("Nothing got slower by more than allowed.");
});

test("F09-6: a trace is recorded and saved", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/trace`);
  await page.getByLabel(/Record for/).fill("3000");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("Recording a trace")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start" })).toBeDisabled();
  await expect(page.getByText("Disconnected")).toBeHidden();

  await expect(page.getByText("2 events in 3,000 ms")).toBeVisible();
  await expect(page.getByText(/7 later events were not recorded/)).toBeVisible();
  const saving = page.waitForEvent("download");
  await page.getByRole("link", { name: "Save trace.json" }).click();
  const saved = await saving;
  expect(saved.suggestedFilename()).toBe("trace.json");
  expect(await readFile(await saved.path(), "utf8")).toBe("2 events for Perfetto");
  await expect(page.getByRole("button", { name: "Start" })).toBeEnabled();
});

test("F10-6: an old run can be looked at", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/history`);
  const runs = page.getByRole("region", { name: "Runs" });
  await expect(runs.getByRole("row")).toHaveCount(3); // with the heading
  await expect(runs.getByRole("row").nth(1)).toContainText("goes on");
  await runs.getByRole("row", { name: /0\.0\.9/ }).getByRole("button").click();

  const run = page.getByRole("region", { name: "Run", exact: true });
  await expect(run).toContainText("Firmware 0.0.9 on frdm_mcxn947");
  await expect(run.getByRole("row", { name: /There was no connection/ })).toContainText("1 h");
  const summary = run.locator("figcaption strong").first();
  await expect(summary).toHaveText("10.0% to 97.0%"); // one high value in a whole day
  await expect(run.getByTestId("line")).toHaveAttribute("d", /^M[^M]+M[^M]+$/); // one hole

  await run.getByRole("button", { name: "Last hour" }).click();
  await expect(summary).toHaveText("10.0% to 14.0%");
  await run.getByRole("button", { name: "Whole run" }).click();
  await expect(summary).toHaveText("10.0% to 97.0%");

  // The high value is five hours after the start. Zoom in from two hours to four hours.
  const chart = run.getByRole("img");
  const { x, y, width } = (await chart.boundingBox())!;
  const place = (hours: number) => x + 56 + ((width - 68) * hours) / 24;
  await page.mouse.move(place(2), y + 80);
  await page.mouse.down();
  await page.mouse.move(place(4), y + 90, { steps: 4 });
  await page.mouse.up();
  await expect(summary).toHaveText("10.0% to 14.0%");
  await expect(run.getByLabel("From")).not.toHaveValue("");

  await run.getByRole("combobox").selectOption({ label: "sensor: reads" });
  await expect(run.locator("figcaption").nth(1)).toContainText("+3");
  // The same value of the running firmware, although its address differs.
  await runs.getByRole("row", { name: /goes on/ }).getByRole("button").click();
  await expect(run).toContainText("Firmware 0.1.0 on qemu_x86");
  await expect(run.locator("figcaption").nth(1)).toContainText("+2");
});

test("F11-3, F11-4: what to check when the target or the ELF file is not right", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/boot`);
  await expect(row(page, "spi_init (spi@40008000)")).toBeVisible();

  await backend.tell("stop");
  await expect(page.getByText(/refused the connection to port \d+\. Check that the firmware is running/)).toBeVisible();

  await backend.tell("rebuild");
  await backend.tell("start");
  await expect(row(page, "0x2301 (spi@40008000)")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save this result" })).toBeDisabled();
  await expect(page.getByLabel("Compare it with the running firmware")).toBeDisabled();
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByText(/Names are not shown.*from another build than the running firmware/)).toBeVisible();
});

test("F09-3: a target that stops and starts again", async ({ page, backend }) => {
  await page.goto(backend.url);
  const line = page.getByTestId("line");
  // One segment: a move, a point, and at least two lines.
  await expect(line).toHaveAttribute("d", /^M[^ML]+(L[^ML]+){3,}$/);

  await backend.tell("stop");
  await expect(page.getByText("Disconnected")).toBeVisible();
  await expect(page.getByText(/The values below are from \d\d:\d\d:\d\d/)).toBeVisible();

  await backend.tell("start");
  await expect(page.getByText("Connected")).toBeVisible();
  await expect(page.getByText(/The values below are from/)).toBeHidden();
  await expect(page.getByText(/The target has started again once/)).toBeVisible();
  await expect(line).toHaveAttribute("d", /^M[^M]+M[^M]+$/);
});
