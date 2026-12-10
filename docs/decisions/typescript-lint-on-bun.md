# TypeScript Lint Runs on Bun

Date: 2026-12-09

Status: accepted.

## Decision

Generated TypeScript projects run Oxlint on Bun. The `lint` and `lint:fix`
scripts call `bun --bun oxlint`, the generated `package.json` declares no Node
version for Oxlint, and generated CI sets up Bun only.

## Why

Oxlint's rules run in native code. The only JavaScript step is loading
`oxlint.config.ts`, which the `oxlint` launcher does with a dynamic `import()`.
The launcher starts with `#!/usr/bin/env node`, so a plain `bun run lint`
loads the config with the first `node` on `PATH`. Node can import a `.ts` file
only from 22.18, and an older Node stops lint with "TypeScript config files
require Node.js >=22.18.0".

`bun --bun` puts Bun in place of `node` for that command, and Bun imports
TypeScript natively. With an older Node on `PATH`, and with no Node at all,
`bun --bun oxlint` reports the same diagnostics as Node 22.18+, type-aware
rules included.

## Alternatives rejected

- **Require Node 22.18+ for lint.** This was the first Oxlint setup. It added a
  runtime constraint and a CI setup step for one config import.
- **Use a JSON config.** `.oxlintrc.json` needs no runtime, but it cannot
  extend `@cloudflare/oxlint-config`, which is a JavaScript module.

## What still runs on Node

This decision covers lint only. Vitest and `tsc` start through their own
`#!/usr/bin/env node` launchers, the generated TypeScript CLI runs on Node
(`engines.node` `>=20`), and SQLite service tests need Node 22.13 or later
([SQLite extension](../contracts/sqlite-extension.md#typescript)).

Editor integrations load `oxlint.config.ts` with their own runtime, not the
project's scripts, so they are outside this decision.
