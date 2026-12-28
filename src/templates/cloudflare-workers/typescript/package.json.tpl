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
    "dev": "wrangler dev",
    "deploy": "bun --bun wrangler deploy",
    "test": "bun --bun vitest run --dir tests",
    "typecheck": "bun --bun tsc -p tsconfig.json --noEmit",
    "lint": "bun --bun oxlint . --deny-warnings",
    "lint:fix": "bun --bun oxlint . --fix",
    "format": "bun --bun prettier --write .",
    "format:check": "bun --bun prettier --check ."
  },
  "devDependencies": {
    "@cloudflare/workers-types": "^4.20260405.1",
    "@cloudflare/oxlint-config": "{{ oxlint_config_version }}",
    "@typescript/native": "npm:typescript@{{ typescript_version }}",
    "@types/bun": "^1.3.0",
    "oxlint": "{{ oxlint_version }}",
    "prettier": "^3.4.2",
    "typescript": "npm:@typescript/typescript6@{{ typescript_compat_version }}",
    "tsrs": "{{ tsrs_version }}",
    "vitest": "^{{ vitest_version }}",
    "wrangler": "^4.80.0"
  }
}
