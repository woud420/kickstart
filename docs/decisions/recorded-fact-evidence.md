# Recorded Fact Evidence

Date: 2026-12-01

Status: accepted when the pull request that introduces it merges.

## Context

`.kickstart/scaffold.json` records facts such as `extensions.auth: jwt` or
`artifacts.iac: terraform`. Generated docs point readers to it, and
`kickstart export backstage` derives a catalog entry from it. Before this
decision, `kickstart drift` and `kickstart adopt --check` inspected only
recorded non-seed paths. The files that back these facts are seeds, so both
commands kept passing after a repository stopped matching its manifest. A clean
check on a false manifest misleads every reader.

The [metadata architecture review](scaffold-metadata-architecture-review.md)
draws the line this check must respect: seeds are generated once and owned by
the user. Kickstart never reconciles them and never enforces their content.

## Decision

The drift report gains a recorded-fact check, and `adopt --check` inherits it
because it embeds that report. The check is a narrow exception to the
seed exclusion, bounded by four rules:

1. **Existence only.** Evidence is a path that exists or a dependency name that
   a dependency manifest declares. The check never compares seed contents with a
   render, never judges behaviour, and never runs repository commands.
2. **Closed, typed rule table.** `src/generator/fact_rules.py` lists the
   accepted evidence for each recorded value. Adding a rule is a reviewed change
   to that table and to the [drift contract](../contracts/scaffold-drift.md),
   which documents every rule and every field that is not checked.
3. **No rule means no finding.** A recorded value without a rule is `unchecked`.
   So is a value whose absence cannot be established because a dependency
   manifest is unreadable or a path leaves the repository. A value is
   `unsupported` only when none of its accepted evidence exists.
4. **Read-only.** Nothing is written. The remedy is the user's choice: restore
   the evidence, or remove the fact from the manifest.

This is consistent with the review's boundary. The check validates the
manifest, which is kickstart-owned state, and uses seeds only as read-only
evidence. Users may rewrite or move a seed freely. A finding appears only when
every accepted trace of a recorded fact is gone, and clearing it never requires
restoring the original seed.

Facts do not depend on the ownership index, so they are checked for any valid
3.x or 4.0 manifest. An unsupported fact fails `adopt --check` even when
ownership is unrecorded. Unrecorded ownership otherwise keeps its earlier
behaviour.

## Alternatives rejected

- **A separate command.** Both existing checks would keep passing on a false
  manifest, which is the problem this decision addresses.
- **Content or behaviour checks** (for example, parsing a JWT handler). These
  would make kickstart responsible for application behaviour and would
  misread legitimate user rewrites as drift.
- **Recording seeds as owned.** Ownership would claim files the user owns from
  the first commit and would pull them into content comparison.

## Consequences

- Rules are conservative because a false positive breaks `adopt --check` in a
  user's CI. Each fact accepts several kinds of evidence, and dependency
  evidence is read from every dependency manifest at the repository root.
- `execution.platforms` values `local`, `none` and `static-host`, `project.*`,
  `execution.models`, `provider.targets`, `lifecycle`, `knowledge_adapter` and
  `composition` stay outside the check. The drift contract gives the reason for
  each.
- A repository that moves its evidence outside the accepted paths gets a
  finding. The fix is a reviewed rule change, not a local suppression.
