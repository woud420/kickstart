      - name: Install build tooling
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        run: |
          sudo apt-get update
          sudo apt-get install -y --no-install-recommends build-essential cmake clang-format
