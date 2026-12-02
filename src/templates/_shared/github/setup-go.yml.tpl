      - uses: actions/setup-go@v5
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        with:
          go-version: "{{ go_version }}"
