# Scaffold Metadata Architecture Review

Date: 2026-07-07

Scope: evaluate the proposal to evolve `.kickstart/scaffold.json` from scaffold
metadata into a generalized "capability contract" describing runtime
operations, effects, policies, adapters, approvals, and retry semantics.

## Vocabulary

Four terms carry this review; each is bounded here and used in no other sense.

- **Generated set**: every file kickstart emits at scaffold time, from
  `AGENTS.md` down to starter source files.
- **Managed envelope**: the subset of the generated set kickstart keeps
  aligned with the current standard over time: `.kickstart/scaffold.json`
  itself, `AGENTS.md`, the `docs/` skeleton (architecture/contracts/
  operations/decisions), the CI workflow file(s), the Makefile's standard
  targets, and the directory layout conventions.
- **Seeds**: the rest of the generated set: starter source code, extension
  wiring (database clients, auth handlers), migrations, example tests, README
  prose. Generated once, owned by the user from the first commit, never
  re-aligned.
- **Co-owned file**: a file that mixes envelope content with user content
  (the Makefile carries kickstart's standard targets and the user's own; a CI
  workflow carries the standard check job and the user's added jobs).

## Bottom Line

The capability-contract proposal is narrowed and renamed, not implemented
(§7). Every manifest field is judged by one question:

> **Can the generated set be re-derived purely from `scaffold.json`?**

Reconciliation means re-deriving what the current standard would generate for
the project and re-aligning the managed envelope against it, leaving seeds and
user files untouched; `execution`, `artifacts`, `provider` and `extensions`
are its input. The test is necessary, not sufficient: it admits any field a
template varies on, including a runtime-semantics field shipped with a new
template, so a second, non-mechanical gate (§4) does the excluding. It also
yields a floor, not a unique field set: redundancy is permitted where a named
reader benefits, as the CLI profile fields do for agents orienting in a
generated repo.

Sections 1 to 3 and 5 proposed the field changes schema 4.0 made, and are not
repeated here: `project.language` and `project.framework`, `generated_by` as
`kickstart@<version>`, `extensions` in place of
`capabilities.service_extensions`, `docs` and `semantics` dropped, Workers as a
`service` execution profile, and a JSON Schema as the structural authority
([scaffold schema 4.0](../contracts/scaffold-schema-4.md)).

## 4. Architectural Boundary: What Kickstart Owns

**Kickstart owns the managed envelope of a repository and its conformance to
the current standard.** Everything else it generates once, as seeds, and then
treats as the user's.

| Kickstart OWNS | Kickstart does NOT own |
|---|---|
| The managed envelope (see Vocabulary) | Seeds after first commit; product/domain code; any user-added file |
| Re-deriving the generated set from `scaffold.json` | Runtime behavior / execution |
| Standard target *existence* and marker-fenced standard recipe bodies | Recipe content users have customized; what any target does at runtime |
| Generation-time extensions, as a closed allowlist | API contracts (→ OpenAPI/AsyncAPI) |
| Conformance: adopt, drift, audit, repair, upgrade | Effect systems / idempotency / retry semantics |
| **Exports** to existing ecosystems | Authorization / policy (→ OPA); workflow (→ Temporal); tool registries (→ MCP) |

### Two gates

The regeneration test cannot police this boundary alone:
`extensions.auth: "jwt"` makes a template emit JWT verification code, which is
runtime behavior, and passes it, and an `idempotent: true` shipped with an
idempotency-middleware template would be indistinguishable. So:

1. **The regeneration test (mechanical).** A field earns manifest presence
   only by determining which generated file exists or what its generated
   content is. `retry_safe: true` with no template behind it selects nothing
   and fails here.
2. **The mission gate (policy).** Among fields that pass gate 1, kickstart
   blesses a deliberately closed allowlist of generated behaviors:
   database/cache/auth wiring with a validated support matrix
   (`src/generator/planning/service_capabilities.py`), emitted as seeds: generated
   once, never reconciled, never enforced. Extending the allowlist is a scope
   decision argued against the mission statement, not something any test
   grants.

An extension generates starter code the user owns from day one; a capability
contract asserts an ongoing property of runtime behavior that no scaffold can
keep true. Kickstart may do the former, narrowly, and never the latter.

For make and CI YAML, **a textually clean merge is not behavior-preserving**:
make resolves duplicate targets by last definition, variable effects depend on
ordering and `include`s, and a merged workflow can silently change the job
graph. The reconciler therefore never auto-applies into co-owned files outside
explicitly marker-fenced regions, and it resolves nothing by judgment: whole
fenced regions are kickstart's to replace, everything else goes to the human
(or to git, in the fallback posture). Reasoning about what a user's target
does in order to merge it would be the capability-contract mistake again.

## 6. Roadmap

The reconciler is the feature, and this sequence de-risks it. Its unproven
part is the co-owned file, where kickstart's content and the user's interleave
line by line.

1. **Complete the spec.** The schema 4.0 fields and the per-file `ownership`
   map ([scaffold ownership](../contracts/scaffold-ownership.md)) are done.
   Open: generators inject render inputs the manifest never records (toolchain
   pins, extension conditionals), so re-derivation still needs a
   manifest-to-generator-arguments driver and persisted render inputs or
   hashes of rendered envelope files.
2. **Read-only drift report.** Done: `kickstart drift` compares managed
   regions with the current render and reports only structural facts for
   co-owned files ([scaffold drift](../contracts/scaffold-drift.md)).
3. **Ownership markers and a merge prototype on one file type.** Fences exist
   for managed docs, which `kickstart adopt --apply` and `kickstart amend`
   replace whole; no Makefile or CI template has one. Open: prototype on the
   CI workflow first, where YAML parses into nodes and kickstart's job is
   separable, before Makefiles, which have no structure, no in-repo parser and
   last-definition-wins semantics. Templates would also need to be retrievable
   per release; the binary ships only the current generation.
4. **Go/no-go.** Only if the prototype shows acceptable conflict rates does
   `repair`/`upgrade` become a flagship commitment. Otherwise the fallback is
   read-only drift reporting plus regenerate-into-a-branch, letting git and
   the human do the merge.

Exporters (OpenAPI, MCP annotations, Backstage, AsyncAPI) derive from
`scaffold.json` plus generated code and never invent intermediate metadata.
They write out to ecosystems; they do not pull ecosystem concepts in.
Provider-specific runtime detail stays in deployment artifacts
(Terraform/Wrangler files), not repository metadata.

## 7. Recommendation On Capability Contracts

**Narrow + rename. Do not implement the proposed runtime-semantics layer.**

- **Abandon:** effects, policies, authorization, retry/idempotency/approval
  semantics, tool registries, workflow, generalized capability DSL. These
  belong to OpenAPI/AsyncAPI, OPA, Temporal, and MCP; kickstart exports to
  them.
- **Narrow:** the only "capability" with real backing is the extension set:
  code kickstart actually generates and validates, emitted as seeds. The
  allowlist is closed; additions are mission decisions, not schema decisions.
- **Rename:** `extensions`. The word "capability" is itself a scope-creep
  vector.

A `retry_safe: true` with no generator behind it fails gate 1: it is a claim
the repo cannot keep. The same declaration with a generator behind it fails
gate 2: it expands the blessed behavior set toward runtime semantics. Neither
gate alone rejects the proposal; the two together, with the seed/envelope
distinction (§4), do.
