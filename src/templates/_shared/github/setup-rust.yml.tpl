      - uses: dtolnay/rust-toolchain@stable
{% if setup_if %}
        if: {{ setup_if }}
{% endif %}
        with:
          toolchain: "{{ rust_toolchain }}"
          components: rustfmt, clippy
