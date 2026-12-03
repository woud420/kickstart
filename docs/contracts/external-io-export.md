# External I/O exporter contract

`kickstart export external-io` reads a declared external I/O map, checks its
source citations against a repository, and prints it as JSON or Markdown. No
scaffold manifest is required: PATH may be an existing repository or another
source directory.

```bash
kickstart export external-io path/to/repo --input declaration.json
kickstart export external-io path/to/repo --input declaration.json --format markdown
```

JSON is the default; `--format` accepts `json` or `markdown`. The input file path
is relative to the caller's working directory, while citation paths are relative
to PATH. Both outputs go to stdout with one trailing newline. Success exits 0;
invalid input, source locations or CLI arguments exit 2. Diagnostics go to stderr.

The command writes nothing: repository content, owned fences, manifests and input
declarations are left unchanged. Observations do not become scaffold regeneration
inputs or `.kickstart/scaffold.json` fields. Automatic source discovery,
create/adopt activation and insertion into `docs/contracts/README.md` or
`docs/contracts/surface.json` are not implemented.

## Version 1 data

The declaration and the JSON output share one shape. The root contains
`schema_version: 1`, `project`, `coverage: "partial"`, an ordered `surfaces`
array and an explicit `unknowns` array. Coverage stays partial even when there
are no unknown entries; an empty unknowns list does not claim exhaustive
discovery. An empty observations list requires at least one unknown with a reason.

Each observation has a typed `surface` and a nonempty list of `evidence`
citations. The surface discriminator and data are:

| Kind | Fields |
|---|---|
| `http` | `method`, `path` (starting with `/`) |
| `cli` | `command` (nonempty argv array), optional `option` (starting with `-`) |
| `file` | `path`, `access` (`read`, `write`, `read-write`) |
| `config` | `name`, `source` (`env` or `config`), `required` (`true`, `false`, or `null` for unknown) |
| `network` | `protocol`, `endpoint`, `direction` (`inbound` or `outbound`) |

Configuration records describe names and requirements; they have no value field.
Surface text is supplied explicitly, never looked up in the process environment.
Text must be representable as UTF-8; escaped unpaired Unicode surrogates are
rejected before rendering.
File surface paths describe observed I/O and may be absolute. Evidence paths
are separately constrained to normalized, repository-relative POSIX file paths:
no absolute paths, parent traversal, drive/colon syntax, backslashes, trailing
slash or redundant components. Line numbers are positive integers (not booleans);
an optional end line is at or after the start.

An unknown records a category (`http`, `cli`, `file`, `config`, `network`, or
`all`) and a nonempty reason. A producer without evidence should declare an
unknown instead of fabricating an observation.

The reader rejects duplicate keys, unknown/missing fields, unsupported versions,
non-JSON numbers and invalid model values. All root fields are required. The
optional `end_line`, CLI `option` and config `required` fields may be absent or
null. No configuration value field is accepted or expanded. For example, an
observation without citations, a citation such as `../outside.py` that escapes
the repository, and a declaration with neither observations nor unknowns are
all rejected.

## Source checks

Cited sources must be UTF-8 files with existing one-based line ranges. Symlinks
within the selected root are allowed; a citation resolving outside it is rejected.
This checks locations and ranges, not whether the supplied claim follows from
the source. It does not infer protocol semantics, authentication, completeness,
or source facts.

## Output

JSON preserves observation and citation order, uses stable keys, UTF-8 text and
one trailing newline. Markdown uses the same observations, always includes
unknowns and keeps supplied text inside literal code spans, including embedded
backticks.

JSON:

```json
{
  "coverage": "partial",
  "project": "sample",
  "schema_version": 1,
  "surfaces": [
    {
      "evidence": [
        {
          "end_line": 7,
          "path": "src/app.py",
          "start_line": 4
        }
      ],
      "surface": {
        "kind": "http",
        "method": "GET",
        "path": "/health"
      }
    }
  ],
  "unknowns": [
    {
      "category": "http",
      "reason": "Authentication and error responses have not been inspected"
    }
  ]
}
```

Markdown:

```markdown
## External I/O

Project: ` sample `.
Schema: 1. Coverage: partial.

### Observed surfaces

- http: ` GET /health `; evidence: ` src/app.py:4-7 `.

### Unknowns

- http: ` Authentication and error responses have not been inspected `.
```
