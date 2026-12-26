// The built dashboard in a real browser, with zri serve and a stand-in for the Target.

import { spawn } from "node:child_process";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { expect, test as base, type Page } from "@playwright/test";

// The command that starts Python. On Windows with Python only in WSL2: wsl -d Ubuntu-24.04 -- python3
const [command, ...options] = (process.env.ZRI_PYTHON ?? "python3").split(" ");

interface Backend {
  url: string;
  tell: (command: "stop" | "start") => Promise<void>;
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

test("values are updated without a click", async ({ page, backend }) => {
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

test("any value can be followed", async ({ page, backend }) => {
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

test("a target that stops and starts again", async ({ page, backend }) => {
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
