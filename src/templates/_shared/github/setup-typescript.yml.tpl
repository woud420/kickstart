      - uses: oven-sh/setup-bun@v2
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        with:
          bun-version: "{{ bun_version }}"
