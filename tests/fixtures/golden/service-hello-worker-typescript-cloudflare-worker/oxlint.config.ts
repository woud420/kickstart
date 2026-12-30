import cloudflare from "@cloudflare/oxlint-config";
import { defineConfig } from "oxlint";

export default defineConfig({
  extends: [cloudflare],
  env: cloudflare.env,
  ignorePatterns: [...cloudflare.ignorePatterns, "dist/**", "build/**", "coverage/**", ".cache/**"],
  rules: {
    "no-console": "warn",
    "no-unassigned-vars": "error",
    "no-unused-vars": [
      "error",
      {
        args: "after-used",
        argsIgnorePattern: "^_",
        varsIgnorePattern: "^_",
        fix: { imports: "safe-fix", variables: "off" },
      },
    ],
    "typescript/no-namespace": "error",
    "typescript/no-this-alias": "error",
  },
  overrides: [
    { files: ["**/*.{ts,tsx,mts,cts}"], rules: { "typescript/no-explicit-any": "error" } },
  ],
});
