import { readFileSync } from "node:fs";

import { defaultProjectMeta } from "../src/site/content";
import { nodeProcess } from "./node-process";

interface ReleaseConfig {
  domain: string;
  output: string;
  releaseUrl: string;
  repositoryUrl: string;
  serviceName: string;
  supportedFrom: string;
  version: string;
}

// No version or releaseUrl fallback literals here: the version comes from
// --version, pyproject.toml, or GITHUB_REF_NAME, and resolution fails
// loudly instead of silently deploying a stale hardcoded release. The
// remaining defaults come from content.ts (the test-enforced source of
// truth) or are deploy plumbing with no release-time meaning.
const defaultConfig = {
  domain: "kickstart-cli.org",
  output: "wrangler.release.toml",
  repositoryUrl: defaultProjectMeta.repositoryUrl,
  serviceName: "kickstart-site",
  supportedFrom: defaultProjectMeta.supportedFrom,
};

function argumentValue(args: Array<string>, name: string): string | undefined {
  const prefix = `${name}=`;
  const inline = args.find((arg) => arg.startsWith(prefix));

  if (inline !== undefined) {
    return inline.slice(prefix.length);
  }

  const index = args.indexOf(name);
  if (index === -1) {
    return undefined;
  }

  return args[index + 1];
}

function trimVersionPrefix(version: string): string {
  return version.startsWith("v") ? version.slice(1) : version;
}

function repositoryUrlFromEnv(env: Record<string, string | undefined>): string | undefined {
  return env.GITHUB_REPOSITORY === undefined ? undefined : `https://github.com/${env.GITHUB_REPOSITORY}`;
}

export function versionFromPyproject(path: string): string | undefined {
  try {
    const pyproject = readFileSync(path, "utf8");
    const match = pyproject.match(/^version = "([^"]+)"$/m);
    return match?.[1];
  } catch {
    return undefined;
  }
}

function tomlString(value: string): string {
  return JSON.stringify(value);
}

export function resolveReleaseConfig(
  args: Array<string>,
  env: Record<string, string | undefined>,
): ReleaseConfig {
  const repositoryUrl =
    argumentValue(args, "--repository-url") ?? repositoryUrlFromEnv(env) ?? defaultConfig.repositoryUrl;
  const versionFile = argumentValue(args, "--version-file") ?? "../pyproject.toml";
  const resolvedVersion =
    argumentValue(args, "--version") ?? versionFromPyproject(versionFile) ?? env.GITHUB_REF_NAME;
  if (resolvedVersion === undefined) {
    throw new Error(
      `cannot resolve the release version: pass --version, make ${versionFile} readable, or set GITHUB_REF_NAME`,
    );
  }
  const version = trimVersionPrefix(resolvedVersion);
  const releaseUrl =
    argumentValue(args, "--release-url") ?? `${repositoryUrl}/releases/tag/v${version}`;

  return {
    domain: argumentValue(args, "--domain") ?? env.WEBSITE_DOMAIN ?? defaultConfig.domain,
    output: argumentValue(args, "--output") ?? defaultConfig.output,
    releaseUrl,
    repositoryUrl,
    serviceName: argumentValue(args, "--service-name") ?? defaultConfig.serviceName,
    supportedFrom: trimVersionPrefix(argumentValue(args, "--supported-from") ?? defaultConfig.supportedFrom),
    version,
  };
}

export function renderWranglerConfig(config: ReleaseConfig): string {
  return `name = ${tomlString(config.serviceName)}
main = "src/index.ts"
compatibility_date = "2026-05-02"

[vars]
SERVICE_NAME = ${tomlString(config.serviceName)}
PROJECT_VERSION = ${tomlString(config.version)}
SUPPORTED_FROM_VERSION = ${tomlString(config.supportedFrom)}
REPOSITORY_URL = ${tomlString(config.repositoryUrl)}
RELEASE_URL = ${tomlString(config.releaseUrl)}
`;
}

if (import.meta.main) {
  const config = resolveReleaseConfig(Bun.argv.slice(2), nodeProcess.env);
  await Bun.write(config.output, renderWranglerConfig(config));
  console.log(`Wrote ${config.output} for v${config.version}`);
}
