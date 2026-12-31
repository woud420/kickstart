{% set kind_label = kind_label | default("service") %}
{% set dev_command = dev_command | default("cargo run") %}
{% set package_label = "Rust" if kind_label == "service" else "Rust " ~ kind_label %}
.PHONY: install{{ " dev" if dev_command }} test typecheck check build lint fmt format-check clean{% if has_docker %} docker-build{% endif %}

{% include "_shared/make_logging.mk.tpl" %}
{% if has_docker %}{% include "_shared/make_docker.mk.tpl" %}{% endif %}

install:
	@$(call log,Fetching Rust dependencies)
	@cargo fetch

{% if dev_command %}
dev: install
	@$(call log,Running Rust {{ kind_label }})
	@{{ dev_command }}

{% endif %}
test: install
	@$(call log,Running Rust tests)
	@cargo test

typecheck: install
	@$(call log,Running Rust typecheck)
	@cargo check

{% include "_shared/make_check.mk.tpl" %}

build: install
	@$(call log,Building {{ package_label }} release)
	@cargo build --release

fmt:
	@$(call log,Formatting Rust sources)
	@cargo fmt --all

format-check:
	@$(call log,Checking Rust formatting)
	@cargo fmt --all -- --check

lint:
	@$(call log,Checking Rust formatting)
	@cargo fmt --all -- --check
	@$(call log,Running Clippy)
	@cargo clippy --all-targets --all-features -- -D warnings

clean:
	@$(call log,Cleaning Rust build artifacts)
	@cargo clean
