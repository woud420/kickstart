"""Plan optional HTTP policy assets before creating any service files."""

import re
from urllib.parse import urlsplit

from src.generator.planning.template_plan import TemplatePlan
from src.generator.specs import ServiceSpec
from src.stack.types import TemplateConfig
from src.utils.errors import UnsupportedOptionError

_LABEL = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
_ORIGIN = rf"https://(?:{_LABEL}(?:\.{_LABEL})*|\[[0-9a-fA-F:.]+\])(?::[0-9]{{1,5}})?"
_ASSETS = "_shared/route_policy"


def _get_and_head(*paths: str) -> list[str]:
    return [f"{method} {path}" for path in paths for method in ("GET", "HEAD")]


def _public_routes(spec: ServiceSpec) -> list[str]:
    # The optional JWT helpers do not change which handlers require a token.
    if spec.runtime == "cloudflare-workers":
        return ["GET /", "GET /healthz"]
    if spec.language == "python":
        if spec.framework == "minimal":
            return ["GET /", "GET /health"]
        # Policy-enabled templates explicitly register HEAD across supported FastAPI versions.
        routes = _get_and_head("/healthz", "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc")
        if spec.example:
            routes.extend(["POST /users", *_get_and_head("/users/{user_id}")])
        return routes
    if spec.language == "typescript":
        return _get_and_head("/healthz", "/readyz")
    if spec.language == "go":
        return _get_and_head("/", "/healthz")
    if spec.language == "rust":
        return ["GET /", "GET /healthz"]
    raise UnsupportedOptionError("--route-policy-origin requires a service with HTTP routes.")


def service_template_plan(spec: ServiceSpec, templates: tuple[TemplateConfig, ...]) -> TemplatePlan:
    """Include a self-contained check only when the caller supplies a deployment origin."""
    origin = spec.route_policy_origin
    if origin is None:
        return TemplatePlan.from_templates(templates)

    try:
        valid = re.fullmatch(_ORIGIN, origin) is not None and urlsplit(origin).port != 0
    except ValueError:
        valid = False
    if not valid:
        raise UnsupportedOptionError("--route-policy-origin must be an HTTPS origin without a path or trailing slash.")

    return TemplatePlan.from_templates(
        (
            *templates,
            TemplateConfig(
                "route-policy.json",
                f"{_ASSETS}/policy.json.tpl",
                {"origin": origin, "routes": _public_routes(spec)},
            ),
            TemplateConfig("scripts/route-policy/check.py", f"{_ASSETS}/check.py.tpl", {"origin_pattern": _ORIGIN}),
            TemplateConfig("scripts/route-policy/action.yml", f"{_ASSETS}/action.yml.tpl"),
            TemplateConfig("docs/contracts/route-policy.md", f"{_ASSETS}/contract.md.tpl", {"origin": origin}),
        ),
        base_vars={"route_policy": True},
    )
