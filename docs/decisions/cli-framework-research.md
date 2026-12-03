# CLI Framework Research

Checked: 2026-05-07

## Bottom Line

TypeScript CLIs follow oclif by default.

Python has similar pieces, but not one exact oclif-equivalent that should be the default for every project. The practical default is Typer, because it gives agents a type-hint-driven command surface, subcommands, generated help, completion support, packaging guidance, and direct CLI test helpers while staying close to normal Python functions. Click is the mature lower-level layer underneath Typer and remains the fallback when a project needs lower-level command loading or custom behavior. Python plugin application frameworks such as cliff and Cement are real analogues to oclif's app/plugin model, but they are heavier and should be explicit profiles, not the default.

Rust uses clap derive rather than a custom parser. clap is the ecosystem standard for production Rust CLIs, and `assert_cmd` gives the generated project the CLI smoke test shape agents expect.

The same conceptual boundaries hold across Rust, Python, and TypeScript, but the command layer is framework-backed and idiomatic per language.

## Evidence From Official Docs

### TypeScript: Use oclif

oclif describes itself as a Node.js framework for CLIs, with a generator that creates a TypeScript project and command files under `src/commands`. It supports command classes, flags, arguments, hooks, plugins, command discovery strategies, a base command class, JSON output, autocompletion, installers, and testing helpers.

Sources: [introduction](https://oclif.io/docs/introduction/), [commands](https://oclif.io/docs/commands/), [features](https://oclif.io/docs/features/), [command discovery strategies](https://oclif.io/docs/command_discovery_strategies/), [custom base class](https://oclif.io/docs/base_class/), [ESM guide](https://oclif.io/docs/esm/), [testing](https://oclif.io/docs/testing/).

- Use `src/commands/**` as the TypeScript command adapter layer instead of forcing those files into `src/cli`.
- Generated oclif commands parse framework flags/args and call operations. They do not contain product logic.
- Use an oclif base command for global flags, config loading, output mode, and shared error handling.

### Python: Use Typer By Default, Keep Click Close

Typer is built around Python type hints and supports command functions, command groups, automatic help, terminal completion, packaging, and tests with `typer.testing.CliRunner`. It is based on Click. Click's own docs emphasize composable command groups, arbitrary nesting, automatic help generation, lazy subcommand loading, and direct test helpers.

Sources: [Typer](https://typer.tiangolo.com/), [Typer subcommands](https://typer.tiangolo.com/tutorial/subcommands/), [Typer testing](https://typer.tiangolo.com/tutorial/testing/), [Typer packaging](https://typer.tiangolo.com/tutorial/package/), [Click](https://click.palletsprojects.com/en/stable/), [Click complex applications](https://click.palletsprojects.com/en/stable/complex/), [Click testing](https://click.palletsprojects.com/en/stable/testing/).

- Use `src/cli/app.py` and `src/cli/commands/*.py` for the command adapter layer, and `typer.testing.CliRunner` for generated smoke tests.
- Keep Click as the lower-level option when a CLI needs custom command loading or sharper control over contexts.
- Do not default to a fully plugin-oriented Python framework unless the user requests plugin distribution, interactive shells, or command packs.

### Python App/Plugin Profiles: cliff And Cement

cliff is a Python framework for multi-level command programs, with plugin-loaded subcommands, output formatters, command managers, command hooks, and entry-point registration. Cement is a broader Python application framework focused on CLIs, with handlers for config, arguments, logging, plugins, output, templates, controllers, hooks, and extensions.

Sources: [cliff](https://docs.openstack.org/cliff/latest/), [cliff introduction](https://docs.openstack.org/cliff/latest/user/introduction.html), [cliff demo application](https://docs.openstack.org/cliff/latest/user/demoapp.html), [Cement developer guide](https://docs.builtoncement.com/), [Cement plugins](https://docs.builtoncement.com/core-foundation/plugins).

- Add these only as later explicit profiles, for example `--cli-framework cliff` or `--profile plugin-app`.
- Use cliff when Python command plugins and output formatters are first-class requirements; use Cement only for larger Python CLI applications that need a full app framework.

### Rust: Use clap Derive

clap's official docs describe it as a command-line argument parser for Rust with derive and builder APIs, and call out polished CLI behavior, help generation, suggested fixes, colored output, shell completions, and parse performance. `assert_cmd` exists to simplify integration testing of CLIs by finding a crate binary and asserting on exit status, stdout, and stderr.

Sources: [clap](https://docs.rs/clap/latest/clap/), [assert_cmd](https://docs.rs/assert_cmd/latest/assert_cmd/).

- Keep `src/main.rs` thin.
- Put `#[derive(Parser, Subcommand, Args)]` types in `src/cli/args.rs` and command-to-operation routing in `src/cli/dispatch.rs`.
- Add generated `assert_cmd` tests for `--help`, `--version`, and `check`.

## Cross-Language Scaffold Shape

The same architecture with language-native command surfaces, not the same files in every language:

| Language | Default framework | Command adapter root | Why |
| --- | --- | --- | --- |
| Rust | clap derive | `src/cli/args.rs`, `src/cli/dispatch.rs` | Best delivery target, fast binary, standard Rust CLI parser. |
| TypeScript | oclif | `src/commands/**`, plus optional `src/base-command.ts` | Standard TypeScript CLI app framework with generator, plugins, hooks, JSON, testing, and packaging conventions. |
| Python | Typer | `src/cli/app.py`, `src/cli/commands/*.py` | Type-hint-based, agent-readable, Click-backed, easy to test and package. |

The shared boundaries and the manifest fields that record the choice are defined in the [scaffold contract](../scaffold-contract.md).

## Decision

Rust remains the preferred delivery language when performance, single-binary distribution, and long-term operator experience matter. That preference does not force TypeScript and Python to imitate Rust's file layout. TypeScript looks like a professional oclif CLI, Python like a professional Typer CLI, and Rust like a professional clap CLI.

The shared contract is architectural, not textual: commands are adapters, operations own behavior, clients own transport, models own data boundaries, output owns presentation, and errors own exit behavior. Generated command files are thin framework adapters that call `src/operations`; they do not reintroduce custom argv parsing as the default path.
