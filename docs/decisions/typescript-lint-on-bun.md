# TypeScript Lint Runs on Bun

Date: 2026-12-09

Status: accepted. [TypeScript Tooling Runs on Bun](typescript-tooling-on-bun.md)
extends it to every other tool and replaces its Node.js requirement.

## Decision

Generated TypeScript projects run Oxlint on Bun. The `lint` and `lint:fix`
scripts call `bun --bun oxlint`. Generated projects declare Node.js 24 or
later for development, and CI sets up both Node.js 24 and Bun.

## Why

Oxlint's rules run in native code. The only JavaScript step is loading
`oxlint.config.ts`, which the `oxlint` launcher does with a dynamic `import()`.
The launcher starts with `#!/usr/bin/env node`, so a plain `bun run lint`
loads the config with the first `node` on `PATH`. Oxlint reports "TypeScript config files
require Node.js >=22.18.0" when that Node version cannot load the TypeScript
config.

`bun --bun` puts Bun in place of `node` for that command, and Bun imports
TypeScript natively. With an older Node on `PATH`, and with no Node at all,
`bun --bun oxlint` reports the same diagnostics as Node 22.18+, type-aware
rules included.

## Alternatives rejected

- **Require Node 22.18+ for lint.** This was the first Oxlint setup. It added a
  Node dependency to lint for one config import.
- **Use a JSON config.** `.oxlintrc.json` needs no runtime, but it cannot
  extend `@cloudflare/oxlint-config`, which is a JavaScript module.

## What still runs on Node

Vitest and `tsc` start through their own `#!/usr/bin/env node` launchers.
The generated TypeScript CLI also runs on Node, and the TypeScript SQLite
extension uses `node:sqlite`
([SQLite extension](../contracts/sqlite-extension.md#typescript)).

Editor integrations load `oxlint.config.ts` with their own runtime, not the
project's scripts, so they are outside this decision.
