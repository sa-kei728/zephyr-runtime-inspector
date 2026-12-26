import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // zri serve answers with what it finds there.
  build: { outDir: "../host/zri/web", emptyOutDir: true },
  server: { proxy: { "/api": { target: "http://127.0.0.1:8243", changeOrigin: true } } },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
