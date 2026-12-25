import type worker from "../src/index";

type IncomingRequest = Parameters<typeof worker.fetch>[0];

export function incomingRequest(input: RequestInfo | URL, init?: RequestInit): IncomingRequest {
  // oxlint-disable-next-line typescript/no-unsafe-type-assertion -- the Worker reads no Cloudflare request properties.
  return new Request(input, init) as IncomingRequest;
}
