import { describe, expect, it } from "vitest";

import { compactId, formatUsd, humanizeToken } from "./format";

describe("format helpers", () => {
  it("formats USD without cents", () => {
    expect(formatUsd(245)).toBe("$245");
  });

  it("compacts long ids", () => {
    expect(compactId("1234567890abcdef")).toBe("12345678...cdef");
  });

  it("humanizes backend tokens", () => {
    expect(humanizeToken("plan_only")).toBe("Plan Only");
  });
});
