# {{service_name}}

A Rust service with Actix-web.

## Development

```bash
{% if kind_label != "library" %}
# Run the service
make dev

{% endif %}
# Run tests
make test

# Build
make build

# Lint
make lint
```

## Project Structure

```
src/
├── api/          # API endpoints and routes
├── clients/      # Optional generated service clients
├── handler/      # Optional generated auth helpers
└── model/        # Data models and structures
tests/
├── api/          # API tests
└── model/        # Model tests
```
