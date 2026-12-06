      - uses: actions/setup-python@v5
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        with:
          python-version: {{ setup_python_version }}

      - name: Install Poetry
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        run: pipx install "poetry=={{ poetry_version }}"
