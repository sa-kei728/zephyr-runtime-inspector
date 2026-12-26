// Starts zri serve with a stand-in for the Target, for each test.

import { spawn } from "node:child_process";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { expect, test as base } from "@playwright/test";

export { expect };

// The command that starts Python. On Windows with Python only in WSL2: wsl -d Ubuntu-24.04 -- python3
const [command, ...options] = (process.env.ZRI_PYTHON ?? "python3").split(" ");

export interface Backend {
  url: string;
  target: string; // the address of the first target
  other: string;
  tell: (command: "stop" | "start" | "rebuild" | "fast" | "normal") => Promise<void>;
}

export const test = base.extend<{ backend: Backend; mode: "small" | "no-target" | "large" }>({
  mode: ["small", { option: true }], // as e2e/backend.py describes
  backend: async ({ page, mode }, use) => {
    const process = spawn(command!, [...options, "e2e/backend.py", mode], {
      cwd: fileURLToPath(new URL("..", import.meta.url)),
      stdio: ["pipe", "pipe", "inherit"],
    });
    const lines = createInterface({ input: process.stdout })[Symbol.asyncIterator]();
    const { port, target, other } = JSON.parse((await lines.next()).value ?? "");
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
      target: `127.0.0.1:${target}`,
      other: `127.0.0.1:${other}`,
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
