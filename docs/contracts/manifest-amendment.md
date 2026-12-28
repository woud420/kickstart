# Manifest amendment

`kickstart amend [repo] (--set FACT=VALUE | --unset FACT)` plans a change to one
fact recorded in a schema-4.0 `.kickstart/scaffold.json` and prints the manifest
diff together with the diff of every managed region rendered from that fact. It
writes nothing. `--apply` writes the manifest and re-renders those regions. Use
it when the repository no longer supports a recorded fact, for example after
replacing a generated extension or dropping Kubernetes scaffolding, instead of
editing the manifest or a fenced region by hand.

```bash
kickstart amend ./api --unset extensions.auth
kickstart amend ./api --unset extensions.auth --json
kickstart amend ./api --unset extensions.auth --apply --expected-sha256 <reviewed-source-sha256>
kickstart amend ./platform --set execution.platforms=local --apply
```

Pass exactly one `--set` or `--unset` per invocation. The decision and its
boundaries are recorded in [Manifest Amendment](../decisions/manifest-amendment.md).

## Amendable facts

The list is closed. Every other manifest field is fixed at generation or
[migration](manifest-migration.md). Values are the ones the generators record
for the project's kind and language; the amended manifest must also pass the
[schema-4.0 validator](scaffold-schema-4.md).

| Fact | `--set` values | `--unset` |
| --- | --- | --- |
| `extensions.database` | Container services, per the [extension support matrix](../scaffold-contract.md#option-vocabulary): Python/FastAPI `postgres`, `sqlite` or `mysql`, Rust `sqlite` or `mysql`, TypeScript `postgres`, `sqlite` or `mysql` | Any project; removes the key |
| `extensions.cache` | Python/FastAPI and Rust container services: `redis` | Any project; removes the key |
| `extensions.auth` | Python/FastAPI, Rust and TypeScript container services: `jwt` | Any project; removes the key |
| `execution.platforms` | Container service: exactly one of `local`, `kubernetes`. System: one or more of `kubernetes`, `cloudflare-workers`, `local` | Not accepted |
| `artifacts.kubernetes` | Container service: `helm`. System: `kustomize` or `helm` | Any project; removes the key |
| `provider.targets` | System: one or more of `aws`, `gcp`, `cloudflare` | System only; records `[]` |

List facts take comma-separated values and are recorded in the order of this
table, so `--set execution.platforms=local,kubernetes` records
`["kubernetes", "local"]`. A system records `local` when it runs through its
Compose files only. Cloudflare Worker services, libraries, CLIs and frontends
have no `execution.platforms` or `provider.targets` values to choose: their
schema or generator fixes them. Facts are checked one at a time, so a system
that dropped Kubernetes runs `--set execution.platforms=local` and
`--unset artifacts.kubernetes` as two amendments.

## Which regions are re-rendered

Every managed doc is a pure render of the manifest
([architecture map ownership](../decisions/architecture-map-ownership.md)). A
region depends on the amended fact exactly when its render from the amended
manifest differs from its render from the current one. Today the extensions
feed the architecture README's Selected Capabilities section; the other facts
feed no managed doc, so amending them writes only the manifest.

Only dependent regions are considered. Each one is replaced whole inside its
existing fence; bytes outside the fence are preserved. A dependent region that
had drifted is overwritten, and the plan's diff for that file shows everything
that will be replaced. Regions that do not depend on the fact are never
touched, even when they have drifted.

Recorded ownership is respected. A dependent doc that the `ownership` map
records as `seed`, or does not record, is reported `not-managed` and left alone.
A manifest without ownership (a migrated one) keeps the legacy scope
`adopt --check` uses, in which every managed doc is in scope. Seeds
are never written, so unsetting an extension leaves its generated client,
handler and tests in place.

Each dependent region reports a status:

| Status | Meaning |
| --- | --- |
| `rerender` | The region will be replaced with the amended render. |
| `current` | The region already holds the amended render, for example after an interrupted apply; nothing to write. |
| `not-managed` | Ownership records the file as a seed or does not record it; not re-rendered. |
| `missing` | The managed file does not exist. Blocks the plan: `amend` never creates a file. |
| `unfenced` | The file has no fence for this region. Blocks the plan: `amend` never inserts a fence. |
| `malformed-markers` | Fail-closed marker parsing rejected the file. Blocks the plan. |
| `unreadable` | The file cannot be read as UTF-8, is not a regular file, or is reached through a symlink. Blocks the plan. |

## Apply contract

Apply reuses the [migration apply contract](manifest-migration.md#apply-contract):
the plan captures each file's bytes and identity, every snapshot is checked
before the first write and again before each atomic replacement, symlinked
manifests, `.kickstart` directories and docs are refused, and permissions are
preserved. Regions are written first and the manifest last. If a replacement
still fails partway, the regions already written hold the new value while the
manifest keeps the old one; the error says so, and rerunning the same command
converges.

The JSON report's `source_sha256` is a digest of the manifest and every
dependent doc as the plan read them. Pass it as `--expected-sha256` to bind a
later `--apply` to the reviewed plan; a change to the manifest or a dependent
doc since then refuses the apply.

The manifest is written as kickstart writes it: two-space indented JSON with
sorted keys. A manifest kickstart generated or migrated changes only in the
amended lines.

## Actions and exit codes

| Action | Exit | Meaning |
| --- | --- | --- |
| `planned` | 0 | Plan mode; the human report prints the diffs and `Ready; pass --apply to write the manifest and re-render the dependent regions.` |
| `already-current` | 0 | Plan mode; the manifest already records the requested value. Nothing to apply. |
| `applied` | 0 | `--apply` wrote the re-rendered regions and the manifest. |
| `unchanged` | 0 | `--apply` found the requested value already recorded and wrote nothing. |
| `blocked` | 1 | A dependent region is `missing`, `unfenced`, `malformed-markers` or `unreadable`. Nothing was written, with or without `--apply`. |

Exit 2, with no report and no write, covers an unknown fact, a value the
project cannot record, a value the schema rejects, a request without exactly
one `--set` or `--unset`, a missing target, a schema 3.x manifest (run
`kickstart migrate` first), an invalid or symlinked manifest, a stale
`--expected-sha256`, and a failed apply. A failed apply writes nothing unless a
replacement fails after the pre-write checks, as described above.

JSON reports include `root`, `fact`, `current`, `requested`, `ready`, `action`,
`source_sha256`, `writes` (the files apply replaces, in order), `regions`
(`artifact`, `target`, `status`, `detail`) and `diff`.

After applying an amendment to a project that was in sync, `kickstart plan` and
`kickstart drift` report it in sync.
