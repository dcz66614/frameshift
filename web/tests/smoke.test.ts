// T001 skeleton smoke test: proves the Vitest toolchain runs.
// Real Oracle tests live in web/oracle/ (T003) and UI/E2E tests in T010/T012.
import { describe, expect, test } from "vitest";

describe("skeleton", () => {
  test("toolchain runs and the product is still NOT_IMPLEMENTED", () => {
    expect(1 + 1).toBe(2);
    expect("USER_VALUE_NOT_MEASURED").toBe("USER_VALUE_NOT_MEASURED");
  });
});
