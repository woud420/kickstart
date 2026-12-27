import { runCommand } from "@oclif/test";
import { afterEach, describe, expect, it, vi } from "vitest";

// oclif prints through console.log, which Bun does not route through
// process.stdout.write, so runCommand's own capture stays empty there.
async function output(args: string): Promise<string> {
  const log = vi.spyOn(console, "log").mockImplementation(() => {});
  const { error } = await runCommand(args);
  expect(error).toBeUndefined();
  return log.mock.calls.map((call) => call.join(" ")).join("\n");
}

describe("generated oclif CLI", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("runs the check command", async () => {
    expect((await output("check")).trim()).toBe("ok: local");
  });

  it("shows root help", async () => {
    const help = await output("--help");

    expect(help).toContain("COMMANDS");
    expect(help).toContain("check");
  });

  it("shows version", async () => {
    expect(await output("--version")).toContain("{{ package_name }}/0.1.0");
  });
});
