// Takes the pictures of the documents from a running zri serve. README.md in this folder says how.

import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const SERVER = "http://127.0.0.1:8243/";
const SCREENS = [
  { name: "overview", path: "#/", ready: "Busiest threads" },
  { name: "threads", path: "#/threads", ready: "zri_agent" },
  { name: "boot", path: "#/boot", ready: "Boot of the running firmware", prepare: (page) => page.getByLabel("Slowest first").check() },
  {
    name: "history",
    path: "#/history",
    ready: "Runs of the target",
    finish: async (page) => {
      await page.getByRole("combobox").selectOption({ label: "demo: wakeups" });
      await page.getByRole("button", { name: "Load the latest data" }).click();
      await page.waitForTimeout(1000);
    },
  },
];
const PERSONAL = /\/home\/|\/Users\/|\\Users\\/; // folders with the name of a user
const WAIT_MS = 45_000; // so that the lines have a shape

const folder = fileURLToPath(new URL("../docs/images/", import.meta.url));
await mkdir(folder, { recursive: true });
const browser = await chromium.launch();
try {
  const pages = await Promise.all(
    SCREENS.map(async (screen) => {
      // Low, as the picture is as high as the page, but not lower than the window.
      const page = await browser.newPage({ colorScheme: "light", viewport: { width: 1100, height: 400 } });
      await page.goto(SERVER + screen.path);
      await page.getByText(screen.ready, { exact: true }).first().waitFor();
      await screen.prepare?.(page);
      return { ...screen, page };
    }),
  );
  await new Promise((resolve) => setTimeout(resolve, WAIT_MS));
  for (const { name, page, finish } of pages) {
    await finish?.(page);
    const personal = PERSONAL.exec(await page.locator("body").innerText());
    if (personal) throw new Error(`the ${name} screen shows a folder with a user name (${personal[0]})`);
    await page.screenshot({ path: `${folder}dashboard-${name}.png`, fullPage: true });
    console.log(`docs/images/dashboard-${name}.png`);
  }
} finally {
  await browser.close();
}
