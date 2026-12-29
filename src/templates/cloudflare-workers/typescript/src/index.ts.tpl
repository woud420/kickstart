interface Env {
  SERVICE_NAME?: string;
}

function jsonResponse(body: unknown): Response {
  return Response.json(body, {
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

export default {
  async fetch(request: Pick<Request, {{ '"url" | "method"' if route_policy else '"url"' }}>, env: Env) {
    const url = new URL(request.url);
{% if route_policy %}
    if (request.method !== "GET" || !["/", "/healthz"].includes(url.pathname)) {
      return new Response("Not found", { status: 404 });
    }
{% endif %}
    const service = env.SERVICE_NAME ?? "{{ service_name }}";

    if (url.pathname === "/healthz") {
      return jsonResponse({ status: "ok", service });
    }

    return jsonResponse({ message: "Hello from " + service });
  },
} satisfies ExportedHandler<Env>;
