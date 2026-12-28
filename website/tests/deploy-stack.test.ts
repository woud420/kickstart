import { describe, expect, it } from "vitest";

describe("release deploy stack", () => {
  it("loads with the installed Alchemy packages", async () => {
    const stack = await import("../alchemy.run");

    expect(stack.default).toBeDefined();
  }, 30_000);
});
