import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// T010 config. The UI itself is implemented by T010 and only displays
// results returned by the local API; the independent BigInt Reference
// Oracle lives in web/oracle/ (T003) and is NOT bundled into the UI.
// The dev/preview proxy forwards same-origin /api/* calls to the Python
// loopback server (127.0.0.1:8765); the production build is served by
// that same server, so /api/* is same-origin there too. No other host
// is ever contacted.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8765",
    },
  },
  preview: {
    proxy: {
      "/api": "http://127.0.0.1:8765",
    },
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.ts"],
  },
});
