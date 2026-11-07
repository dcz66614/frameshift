// Vitest config for the T003 Oracle tests only (web/oracle/).
// The default `npm test` config discovery is untouched: vitest only loads
// files named vitest.config.*, so this file is used solely by
// `npm run test:oracle` via --config.
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["oracle/**/*.test.ts"],
  },
});
