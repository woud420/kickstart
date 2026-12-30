import * as Alchemy from "alchemy";
import * as Cloudflare from "@alchemy.run/cloudflare";
import { Stack } from "alchemy/Stack";
import { localState } from "alchemy/State";
import * as Effect from "effect/Effect";

import { resolveReleaseConfig } from "./scripts/render-release-config";
import { nodeProcess } from "./scripts/node-process";

const config = resolveReleaseConfig(nodeProcess.argv.slice(2), nodeProcess.env);

function workerNameForStage(serviceName: string, stage: string): string {
  if (stage === "prod") {
    return serviceName;
  }

  const suffix = stage
    .toLowerCase()
    .replaceAll(/[^a-z0-9-]+/g, "-")
    .replaceAll(/^-+|-+$/g, "");

  return `${serviceName}-${suffix || "dev"}`;
}

// A deploy whose release links 404 is a defect, so a missing GitHub release aborts it.
const releaseUrlResolves = (releaseUrl: string) =>
  Effect.tryPromise(() => fetch(releaseUrl, {
    method: "HEAD",
    redirect: "follow",
    signal: AbortSignal.timeout(10_000),
  })).pipe(
    Effect.flatMap((response) =>
      response.ok
        ? Effect.void
        : Effect.fail(
            new Error(
              `release URL does not resolve (HTTP ${response.status}): ${releaseUrl} — ` +
                "publish the release (tag + release workflow) before deploying the website.",
            ),
          ),
    ),
    Effect.orDie,
  );

export default Alchemy.Stack(
  "kickstart-site",
  {
    providers: Cloudflare.providers(),
    // CI runners start empty: state is a local file and each deploy adopts the existing Worker and domains by name.
    state: localState(),
  },
  Effect.gen(function* () {
    const { stage } = yield* Stack;
    const isProd = stage === "prod";

    if (isProd) {
      yield* releaseUrlResolves(config.releaseUrl);
    }

    const worker = yield* Cloudflare.Worker("website", {
      name: workerNameForStage(config.serviceName, stage),
      main: "./src/index.ts",
      compatibility: { date: "2026-05-02" },
      workersDev: { enabled: true, previewsEnabled: false },
      // www is bound so Cloudflare creates its DNS record; the Worker redirects it to the apex.
      domain:
        isProd && config.domain !== ""
          ? { name: config.domain, aliases: [`www.${config.domain}`] }
          : undefined,
      env: {
        SERVICE_NAME: config.serviceName,
        PROJECT_VERSION: config.version,
        SUPPORTED_FROM_VERSION: config.supportedFrom,
        REPOSITORY_URL: config.repositoryUrl,
        RELEASE_URL: config.releaseUrl,
        DEPLOY_PROBE_SHA256: nodeProcess.env.DEPLOY_PROBE_SHA256 ?? "",
        DEPLOY_PROBE_EXPIRES_AT: nodeProcess.env.DEPLOY_PROBE_EXPIRES_AT ?? "",
      },
    });

    return { version: config.version, url: worker.url, urls: worker.urls };
  }),
);
