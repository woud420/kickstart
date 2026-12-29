import { describe, expect, it } from "vitest";

import worker from "../src/index";

describe("Cloudflare Worker", () => {
  it("returns health status", async () => {
    const request = new Request("https://example.test/healthz");

    const response = await worker.fetch(
      request,
      { SERVICE_NAME: "{{ service_name }}" },
    );

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({
      status: "ok",
      service: "{{ service_name }}",
    });
  });
{% if route_policy %}

  it.each([
    ["GET", "/", 200],
    ["GET", "/missing", 404],
    ["POST", "/", 404],
    ["HEAD", "/healthz", 404],
  ])("checks %s %s against the declared routes", async (method, path, status) => {
    const request = new Request(`https://example.test${path}`, { method });
    const response = await worker.fetch(request, {});

    expect(response.status).toBe(status);
  });
{% endif %}
});
