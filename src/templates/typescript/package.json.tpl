{
  "name": "{{ package_name }}",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "packageManager": "bun@{{ bun_version }}",
  "engines": {
    "node": "{{ typescript_node_requires }}",
    "bun": ">={{ bun_version }} <2"
  },
  "scripts": {
    "dev": "bun --watch src/main.ts",
    "build": "tsc -p tsconfig.build.json",
    "start": "bun dist/main.js",
    "test": "bun --bun vitest run --dir tests",
    "typecheck": "tsc -p tsconfig.json --noEmit",
    "lint": "bun --bun oxlint . --deny-warnings",
    "lint:fix": "bun --bun oxlint . --fix",
    "format": "prettier --write .",
    "format:check": "prettier --check ."
  },
  "dependencies": {
    "@hono/node-server": "^1.13.7",
    "@hono/zod-validator": "^0.4.2",
    "hono": "^4.6.13",
{% if auth == "jwt" %}
    "jose": "^6.2.12",
{% endif %}
{% if database == "mysql" %}
    "mysql2": "^3.26.0",
{% endif %}
{% if database == "postgres" %}
    "pg": "^8.13.1",
{% endif %}
    "pino": "^9.6.0",
    "zod": "^3.24.2"
  },
  "devDependencies": {
    "@cloudflare/oxlint-config": "{{ oxlint_config_version }}",
    "@typescript/native": "npm:typescript@{{ typescript_version }}",
    "@types/bun": "^1.3.0",
    "@types/node": "^22.13.1",
{% if database == "postgres" %}
    "@types/pg": "^8.11.11",
{% endif %}
    "oxlint": "{{ oxlint_version }}",
    "prettier": "^3.4.2",
    "typescript": "npm:@typescript/typescript6@{{ typescript_compat_version }}",
    "tsrs": "{{ tsrs_version }}",
    "vitest": "^{{ vitest_version }}"
  }
}
