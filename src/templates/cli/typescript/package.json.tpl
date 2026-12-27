{
  "name": "{{ package_name }}",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "packageManager": "bun@{{ bun_version }}",
  "bin": {
    "{{ package_name }}": "./bin/run.js"
  },
  "engines": {
    "node": "{{ typescript_node_requires }}",
    "bun": ">={{ bun_version }} <2"
  },
  "scripts": {
    "dev": "node ./bin/dev.js check",
    "build": "tsc -p tsconfig.build.json",
    "start": "node ./bin/run.js check",
    "test": "bun --bun vitest run --dir tests",
    "typecheck": "tsc -p tsconfig.json --noEmit",
    "lint": "bun --bun oxlint . --deny-warnings",
    "lint:fix": "bun --bun oxlint . --fix",
    "format": "prettier --write .",
    "format:check": "prettier --check ."
  },
  "dependencies": {
    "@oclif/core": "^4.0.0"
  },
  "devDependencies": {
    "@cloudflare/oxlint-config": "{{ oxlint_config_version }}",
    "@oclif/test": "^4.0.0",
    "@typescript/native": "npm:typescript@{{ typescript_version }}",
    "@types/bun": "^1.3.0",
    "@types/node": "^22.13.1",
    "oxlint": "{{ oxlint_version }}",
    "prettier": "^3.4.2",
    "tsx": "^4.20.0",
    "typescript": "npm:@typescript/typescript6@{{ typescript_compat_version }}",
    "tsrs": "{{ tsrs_version }}",
    "vitest": "^{{ vitest_version }}"
  },
  "oclif": {
    "bin": "{{ package_name }}",
    "dirname": "{{ package_name }}",
    "commands": "./dist/commands",
    "topicSeparator": " "
  }
}
