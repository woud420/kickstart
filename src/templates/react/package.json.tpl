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
    "dev": "vite --host 0.0.0.0",
    "build": "tsc -b && vite build",
    "preview": "vite preview --host 0.0.0.0",
    "test": "bun --bun vitest run --dir tests --globals --environment=node",
    "typecheck": "tsc -b --noEmit",
    "lint": "bun --bun oxlint . --deny-warnings",
    "lint:fix": "bun --bun oxlint . --fix",
    "format": "prettier --write .",
    "format:check": "prettier --check ."
  },
  "dependencies": {
    "react": "^18.0.0",
    "react-dom": "^18.0.0"
  },
  "devDependencies": {
    "@cloudflare/oxlint-config": "{{ oxlint_config_version }}",
    "@typescript/native": "npm:typescript@{{ typescript_version }}",
    "@types/bun": "^1.3.0",
    "@types/react": "^18.0.0",
    "@types/react-dom": "^18.0.0",
    "@vitejs/plugin-react": "^6.0.0",
    "oxlint": "{{ oxlint_version }}",
    "prettier": "^3.4.2",
    "typescript": "npm:@typescript/typescript6@{{ typescript_compat_version }}",
    "tsrs": "{{ tsrs_version }}",
    "vite": "^8.0.0",
    "vitest": "^{{ vitest_version }}"
  }
}
