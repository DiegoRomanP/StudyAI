function buildOriginUrl(baseUrl, pathAndQuery) {
  const origin = new URL(baseUrl);
  const target = new URL(pathAndQuery, origin);
  target.protocol = origin.protocol;
  target.host = origin.host;
  return target;
}

export default {
  async fetch(request, env) {
    if (!env.LAMBDA_FUNCTION_URL || !env.ORIGIN_VERIFY_SECRET) {
      return new Response(JSON.stringify({ detail: "Proxy not configured" }), {
        status: 500,
        headers: { "content-type": "application/json" },
      });
    }

    const incomingUrl = new URL(request.url);
    const targetUrl = buildOriginUrl(
      env.LAMBDA_FUNCTION_URL,
      incomingUrl.pathname + incomingUrl.search,
    );

    const headers = new Headers(request.headers);
    headers.delete("host");
    headers.set("X-Origin-Verify", env.ORIGIN_VERIFY_SECRET);
    headers.delete("X-Edge-Client-IP");
    const clientIp = request.headers.get("CF-Connecting-IP");
    if (clientIp) {
      headers.set("X-Edge-Client-IP", clientIp);
    }

    const init = {
      method: request.method,
      headers,
      redirect: "manual",
    };

    if (request.method !== "GET" && request.method !== "HEAD") {
      init.body = request.body;
    }

    return fetch(targetUrl.toString(), init);
  },

  async scheduled(_event, env) {
    if (!env.LAMBDA_FUNCTION_URL || !env.ORIGIN_VERIFY_SECRET) {
      throw new Error("Proxy not configured for scheduled health check");
    }

    const healthUrl = buildOriginUrl(env.LAMBDA_FUNCTION_URL, "/health/db");
    const response = await fetch(healthUrl.toString(), {
      method: "GET",
      headers: {
        "X-Origin-Verify": env.ORIGIN_VERIFY_SECRET,
      },
    });

    if (!response.ok) {
      throw new Error(`Health check failed with status ${response.status}`);
    }
  },
};
