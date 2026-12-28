# TypeScript Tooling Runs on Bun

Date: 2026-12-27

Status: accepted.

## Decision

Generated TypeScript projects run on Bun without Node.js installed. Package
scripts start every tool with `bun --bun`, which puts Bun in place of the
`#!/usr/bin/env node` launchers that Vitest, `tsc`, Vite, Prettier and Wrangler
ship. Services listen with `Bun.serve`, the generated CLI's entrypoints use a
Bun shebang, and generated CI installs only Bun.

The service sets `idleTimeout` to 255 seconds, Bun's maximum. The default of 10
drops any request whose handler takes longer, which the previous
`@hono/node-server` adapter did not do.

`node:` imports stay: they are standard module names that Bun implements.

## Exception: `wrangler dev`

Workers projects still run `wrangler dev` on Node.js. Under Bun, Wrangler 4.177
starts but answers every request with 503, because Bun's `fetch()` ignores the
undici `dispatcher` Miniflare routes through
([oven-sh/bun#39247](https://github.com/oven-sh/bun/issues/39247)).
`wrangler deploy` works on Bun.

## Alternatives rejected

- **Cloudflare's `cf` CLI.** `cf` 1.4 does not support Bun: `cf build` and
  `cf dev` both stop at "cloudflare.config.ts loading is not supported on Bun".
  For a Worker without Vite it also runs Wrangler underneath.
- **Serve the Worker with `Bun.serve` in development.** It would not provide
  bindings or the Workers runtime.

Revisit the exception when the Bun issue closes or `cf` supports Bun.
