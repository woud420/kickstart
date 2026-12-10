      - uses: actions/setup-node@v7
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        with:
          node-version: "{{ typescript_node_version }}"

      - uses: oven-sh/setup-bun@v2
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        with:
          bun-version: "{{ bun_version }}"
