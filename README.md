# kickstart

[![CI](https://github.com/woud420/kickstart/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/woud420/kickstart/actions/workflows/ci.yml)
[![Release](https://github.com/woud420/kickstart/actions/workflows/release.yml/badge.svg)](https://github.com/woud420/kickstart/actions/workflows/release.yml)
[![Scheduled Evals](https://github.com/woud420/kickstart/actions/workflows/scheduled-evals.yml/badge.svg)](https://github.com/woud420/kickstart/actions/workflows/scheduled-evals.yml)
[![codecov](https://codecov.io/gh/woud420/kickstart/branch/master/graph/badge.svg)](https://codecov.io/gh/woud420/kickstart)
[![GitHub release](https://img.shields.io/github/v/release/woud420/kickstart)](https://github.com/woud420/kickstart/releases/latest)

kickstart generates starter repos for services, frontends, libraries, CLIs and
multi-project systems. Each one comes with its layout, typed language defaults,
Docker, Kubernetes or Cloudflare files, standard `make` targets, docs, and an
`AGENTS.md` that coding agents can follow.

It is not a product architect. It gives you a deterministic starting repo; the
domain model, APIs and tests are yours to add.

## Install

With Homebrew on macOS arm64 or Linux x64/arm64:

```bash
brew install woud420/tap/kickstart
```

Use `brew upgrade woud420/tap/kickstart` to update and
`brew uninstall woud420/tap/kickstart` to remove it. See the
[Homebrew runbook](docs/operations/homebrew.md) for platform requirements and
migrating an existing installation.

Or use the standalone installer:

```bash
curl -fsSL https://raw.githubusercontent.com/woud420/kickstart/master/scripts/install.sh | bash
```

This installs a SHA-256-verified binary to `~/.local/bin/kickstart` on Linux
(x64, arm64) and macOS (arm64). Elsewhere, use
`pipx install git+https://github.com/woud420/kickstart`; the PyPI package named
`kickstart` is an unrelated project. Update standalone installations with
`kickstart upgrade`.

Release builds send pseudonymous usage telemetry by default.
`kickstart telemetry disable` turns it off. The
[install runbook](docs/operations/install-binaries.md) covers custom paths and
uninstalling, and the [telemetry contract](docs/contracts/telemetry.md) lists
exactly what is sent.

## Quick start

```bash
kickstart create service api --lang python --database postgres --auth jwt
kickstart create service edge --lang typescript --runtime cloudflare-workers
kickstart create cli ops-tool --lang rust
kickstart create system platform --cloud aws --runtime kubernetes
kickstart create system platform --runtime local   # Docker Compose only
kickstart adopt path/to/repo --check   # check an existing repo against the standard
kickstart adopt path/to/repo --apply   # after upgrading kickstart, re-render its managed docs to the new standard
```

A Python service starts with a health route and its test, and its `.env.example`
lists only the settings its code reads. Add `--example` for sample `/users` routes
(in-memory), entities and a users migration. Postgres and JWT add independent
database and token/password helpers; signup, login, credential persistence, and
route protection are application work. See the
[Python Postgres/JWT contract](docs/contracts/python-postgres-jwt.md).

For an HTTP service, add `--route-policy-origin https://api.example.test`
to generate `route-policy.json` and include declaration validation in
`make check`. The generated `docs/contracts/route-policy.md` explains how
to check the service's own deployment report against an independent release
ID using the bundled Python checker or local GitHub action. The option
registers HEAD explicitly for FastAPI reads, limits Worker handlers to GET
on `/` and `/healthz`, and limits the Go root to GET and HEAD. Omit it to
keep the original routing and checks.

## What it generates

- `service`: Python, TypeScript, Rust, C++ or Go backend. TypeScript and Rust can also target Cloudflare Workers.
- `frontend`: React, TypeScript, Vite and Bun app.
- `lib`: Python or Rust library.
- `cli`: Python, Rust or TypeScript CLI.
- `system`: language-neutral repo for apps, services, libs, tools and infrastructure.
  `--runtime local` keeps it to Docker Compose, without Kubernetes, Terraform or a
  deploy workflow, until you know where it will run. `--cloud none` only removes
  provider targets. Create projects inside its `apps/`, `services/`, `libs/` or
  `tools/` directory (for example `--root platform/services`) and the system
  root's `make check` and CI run them. The root's Docker Compose file starts with
  no services; add one per contained project you want to run locally.

Every project also gets `AGENTS.md`, `CLAUDE.md`, `docs/` and
`.kickstart/scaffold.json`.

## Docs

- [Human guide](docs/human-guide.md): every option, and the inspection commands
  (`adopt`, `drift`, `plan`, `ownership`, `export`, `migrate`, `amend`).
- [Agent guide](docs/agent-guide.md): the compact generation contract for agents.
- [Scaffold contract](docs/scaffold-contract.md): what every project always gets.
- [Changelog](CHANGELOG.md), also on [kickstart-cli.org](https://kickstart-cli.org).

## Development

```bash
poetry install
make check
```

Supports Python 3.12 to 3.14. [AGENTS.md](AGENTS.md) maps the repo, and
[contributing](docs/contributing.md) covers how to change it.

### Local lint checks

Run `make lint-tools` once per checkout and after tool updates, then `make lint-all` for
the same checks as the Lint job. Use Python 3.14, Poetry, Node 26 and Bun 1.5.0. The
focused scaffold test checks generated CI workflows without running the generated
projects.
