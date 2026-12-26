import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // zri serve answers with what it finds there.
  build: { outDir: "../host/zri/web", emptyOutDir: true, license: { fileName: "licenses.md" } },
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8243",
        changeOrigin: true,
        // zri serve refuses requests from the pages of another server, which this one is.
        configure: (proxy) => proxy.on("proxyReq", (request) => request.removeHeader("origin")),
      },
    },
  },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
