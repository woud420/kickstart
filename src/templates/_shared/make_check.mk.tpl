check: lint typecheck test{{ " route-policy" if route_policy else "" }}
{% if route_policy %}

.PHONY: route-policy
route-policy:
	@python3 -I -B scripts/route-policy/check.py route-policy.json
{% endif %}
