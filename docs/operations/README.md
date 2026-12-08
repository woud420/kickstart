# Operations

This directory collects development, validation, release, and maintenance runbooks for kickstart.

- [Local Evals](evals.md): scaffold matrix and generated-project validation commands.
- [Install Binaries](install-binaries.md): release assets, installation and upgrade commands, and first-run telemetry controls.
- [Homebrew Distribution](homebrew.md): the custom tap, package ownership, release updates, and recovery.
- [Pre-commit Ownership Hook](pre-commit-hook.md): a git hook that lets in-sync kickstart-managed files through and blocks edits inside ownership fences.
- [Telemetry Deletion](telemetry-deletion.md): delete one installation's CLI telemetry events in PostHog and verify the erasure.

Move or add runbooks here when they become operational procedures rather than general guides.
