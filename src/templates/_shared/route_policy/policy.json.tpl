{
  "version": 1,
  "base_url": {{ origin | tojson }},
  "routes": {
{% for route in routes %}
    {{ route | tojson }}: "public"{{ "," if not loop.last else "" }}
{% endfor %}
  }
}
