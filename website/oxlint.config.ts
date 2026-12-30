import cloudflare from "@cloudflare/oxlint-config";
import { defineConfig } from "oxlint";

export default defineConfig({
  extends: [cloudflare],
  env: cloudflare.env,
  ignorePatterns: [...cloudflare.ignorePatterns, "dist/**", "coverage/**", ".alchemy/**", ".wrangler/**"],
  rules: {
    "no-console": "warn",
    "import/no-cycle": "error",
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
    {
      files: ["src/**/*.{ts,tsx,js,mjs}"],
      rules: {
        "no-restricted-globals": ["error", "fetch"],
        "no-restricted-properties": ["error", { object: "globalThis", property: "fetch" }],
        "no-restricted-imports": [
          "error",
          { patterns: ["alchemy", "alchemy/*", "@alchemy.run/*"] },
        ],
      },
    },
    { files: ["**/*.{ts,tsx,mts,cts}"], rules: { "typescript/no-explicit-any": "error" } },
    { files: ["scripts/**"], rules: { "no-console": "off" } },
    { files: ["alchemy.run.ts"], rules: { "import/no-namespace": "off" } },
  ],
});
