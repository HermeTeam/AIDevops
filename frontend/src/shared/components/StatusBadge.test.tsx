import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TokenBadge } from "./StatusBadge";

describe("TokenBadge", () => {
  it("renders readable token copy", () => {
    render(<TokenBadge value="dangerous_tool_hidden" tone="danger" />);
    expect(screen.getByText("Dangerous Tool Hidden")).toBeInTheDocument();
  });
});
