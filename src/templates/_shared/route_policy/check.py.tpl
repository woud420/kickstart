"""Validate a route policy v1 declaration or a deployment report, without network access."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ORIGIN = re.compile(
    r"{{ origin_pattern }}"
)
SEGMENT = r"(?:[A-Za-z0-9._~-]+|\{[A-Za-z_]\w*\})"
ROUTE = re.compile(rf"(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS) /(?:{SEGMENT}/)*(?:{SEGMENT})?")
DENIED = (401, 403)
CHECKS = {
    "public": {"anonymous": range(200, 300)},
    "protected": {"anonymous": DENIED, "invalid_bearer": (401,)},
    "admin": {"anonymous": DENIED},
    "service": {"anonymous": DENIED},
    "webhook": {"anonymous": DENIED, "unsigned": DENIED},
    "local-only": {"publicly_routed": (False,)},
}


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON property")
        result[name] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def inventory(document):
    if not isinstance(document, dict) or set(document) != {"version", "base_url", "routes"}:
        raise ValueError("expected version, base_url and routes")
    if type(document["version"]) is not int or document["version"] != 1:
        raise ValueError("expected version 1")
    origin = document["base_url"]
    if not isinstance(origin, str) or not ORIGIN.fullmatch(origin) or urlsplit(origin).port == 0:
        raise ValueError("expected an HTTPS origin without a path")
    routes = document["routes"]
    if not isinstance(routes, dict) or not routes:
        raise ValueError("expected a nonempty route table")
    return routes


def validate_policy(policy):
    routes = inventory(policy)
    seen = set()
    for route, tier in routes.items():
        if not ROUTE.fullmatch(route) or any(part in (".", "..") for part in route.split("/")):
            raise ValueError("invalid route method or pattern")
        shape = re.sub(r"\{[^}]+\}", "{}", route)
        if shape in seen:
            raise ValueError(f"duplicate route shape for {route}")
        seen.add(shape)
        if not isinstance(tier, str) or tier not in CHECKS:
            raise ValueError(f"{route} requires one known tier")


def validate_report(policy, report, deployment_id):
    if not deployment_id.strip() or deployment_id != deployment_id.strip():
        raise ValueError("expected a nonempty deployment ID without surrounding whitespace")
    if not isinstance(report, dict) or set(report) != {"deployment_id", "results"}:
        raise ValueError("expected a deployment report with deployment_id and results")
    if report["deployment_id"] != deployment_id:
        raise ValueError("report belongs to a different deployment")
    results = report["results"]
    actual = inventory(results)
    if results["base_url"] != policy["base_url"] or actual.keys() != policy["routes"].keys():
        raise ValueError("report origin or route inventory differs from the policy")
    for route, tier in policy["routes"].items():
        cases = actual[route]
        checks = CHECKS[tier]
        if not isinstance(cases, dict) or cases.keys() != checks.keys():
            raise ValueError(f"{route} requires {sorted(checks)}")
        for case, accepted in checks.items():
            value = cases[case]
            if type(value) is not type(accepted[0]) or value not in accepted:
                raise ValueError(f"{route} failed {case}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("policy", type=Path)
    parser.add_argument("--results", type=Path, help="service-owned deployment report")
    parser.add_argument("--deployment-id", help="independent ID from the release job")
    args = parser.parse_args()
    if (args.results is None) != (args.deployment_id is None):
        parser.error("supply --results and --deployment-id together")
    try:
        policy = read(args.policy)
        validate_policy(policy)
        if args.results is not None:
            validate_report(policy, read(args.results), args.deployment_id)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(
        "Deployment report matches route policy" if args.results else "Route declaration is valid"
    )


if __name__ == "__main__":
    main()
