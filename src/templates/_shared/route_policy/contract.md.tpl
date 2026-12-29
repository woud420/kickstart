# HTTP route policy

[route-policy.json](../../route-policy.json) declares the HTTP surface at
`{{ origin }}`. Kickstart set `base_url` from `--route-policy-origin`. Edit
that field to change the HTTPS origin. Omit credentials, path, trailing slash,
query and fragment. Keep the declaration with the revision being released.

Run `make route-policy` with Python 3.10 or later. CI runs it as part of
`make check`. The checker uses only the standard library and makes no requests.
It cannot discover undeclared routes. Update the table when handlers change.

## Record service-owned results

Use one uppercase method and absolute path per entry, such as `GET /items/{id}`.
Use whole segments for parameters. Each entry has exactly one tier. Starter
handlers are public. Adding a JWT helper alone does not protect a route.

The release job must supply a fresh ID for **each attempt**. Have the service's
own checks write a JSON object with two fields.

- `deployment_id` is that exact string.
- `results` has the same `version` (integer 1), `base_url` and `routes` keys as
  the declaration. Replace each tier with its observations. For example, a
  public route that returned 200 records `{"anonymous": 200}`.

| Tier           | Required observations                                               |
| -------------- | ------------------------------------------------------------------- |
| public         | `anonymous` in 200–299                                              |
| protected      | `anonymous` 401 or 403 and `invalid_bearer` 401                     |
| admin, service | `anonymous` 401 or 403                                              |
| webhook        | `anonymous` and `unsigned` each 401 or 403                          |
| local-only     | `publicly_routed` is the boolean `false` from the routing inventory |

Record integer status codes without bodies, credentials or headers. Record
the result at the intended enforcement point. Use a valid sample resource for
parameterized handlers and supply required inputs to the service's own tests.

## Check a deployment

Run this after deployment and report collection. Set `ROUTE_REPORT` to the
file path and `DEPLOYMENT_ID` from the release job, independently of the file.

```sh
python3 -I -B scripts/route-policy/check.py route-policy.json \
  --results="${ROUTE_REPORT:?missing report path}" \
  --deployment-id="${DEPLOYMENT_ID:?missing release ID}"
```

In GitHub Actions, check out the deployed revision and add this step after
the service writes the report. Here the release step is named `release` and
exports its ID as `deployment_id`. For a service inside a system, prefix
`./scripts` with the service directory relative to the repository root.

```yaml
- name: Verify this deployment
  uses: ./scripts/route-policy
  with:
    report: ${{ "{{" }} runner.temp {{ "}}" }}/route-results.json
    deployment-id: ${{ "{{" }} steps.release.outputs.deployment_id {{ "}}" }}
```

A bare example, missing report, stale ID, inventory mismatch or failing
observation fails the step. Never copy an ID out of the report or wrap
fixture data as release evidence. The ID detects stale results. The release
job must protect the report producer and file from untrusted writes.
