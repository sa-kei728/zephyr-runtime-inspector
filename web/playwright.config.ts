import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
  timeout: 30_000,
  projects: [
    { name: "dashboard", testIgnore: "large.spec.ts" },
    { name: "large", testMatch: "large.spec.ts", dependencies: ["dashboard"] }, // alone, because it measures times
  ],
  use: { browserName: "chromium", viewport: { width: 1280, height: 900 } },
});
