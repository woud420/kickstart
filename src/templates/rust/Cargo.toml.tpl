[package]
name = "{{ package_name }}"
version = "0.1.0"
rust-version = "{{ rust_toolchain }}"
edition = "2024"

[dependencies]
actix-web = "4"
# actix-web 4 depends on cookie 0.16, which fails to compile against
# time >= 0.3.48. Drop this pin once actix-web moves to cookie >= 0.17.
time = ">=0.3, <0.3.48"
{% if database == "sqlite" %}
rusqlite = { version = "0.43", features = ["bundled"] }
{% elif database == "mysql" %}
percent-encoding = "2"
sqlx = { version = "0.9", default-features = false, features = ["mysql", "runtime-tokio", "tls-rustls-ring-webpki"] }
url = "2"
{% endif %}
{% if cache == "redis" %}
redis = { version = "1.2", features = ["tokio-comp"] }
{% endif %}
{% if auth == "jwt" %}
jsonwebtoken = "9"
serde = { version = "1", features = ["derive"] }
{% endif %}
{% if database == "sqlite" %}

[dev-dependencies]
tempfile = "3"
{% endif %}
