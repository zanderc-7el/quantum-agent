const root = "/api/surface-code/";
let pendingSession;

function getToken() {
  pendingSession ??= fetch("/api/session", { credentials: "same-origin", cache: "no-store" })
    .then(async response => {
      if (!response.ok) throw new Error("无法读取操作台会话，请刷新页面。");
      const session = await response.json();
      if (!session.token) throw new Error("操作台会话未就绪。");
      return session.token;
    })
    .catch(error => {
      pendingSession = undefined;
      throw error;
    });
  return pendingSession;
}

async function errorDetail(response) {
  const value = await response.json().catch(() => ({}));
  return value.error || {};
}

export async function surfaceFetch(route, options = {}) {
  if (!/^[a-z][a-z0-9-]*$/.test(route)) throw new Error("未知的表面码接口。");
  const method = (options.method || "GET").toUpperCase();
  const needsToken = method !== "GET" && method !== "HEAD";
  const send = token => {
    const headers = new Headers(options.headers);
    if (token) headers.set("X-Qcal-Token", token);
    return fetch(root + route, { ...options, method, headers, credentials: "same-origin" });
  };
  const usedSession = needsToken ? getToken() : undefined;
  let response = await send(await usedSession);
  if (response.ok) return response;
  let detail = await errorDetail(response);
  if (needsToken && response.status === 401 && detail.code === "INVALID_SESSION") {
    if (usedSession === pendingSession) pendingSession = undefined;
    response = await send(await getToken());
    if (response.ok) return response;
    detail = await errorDetail(response);
  }
  const message = detail.message || (typeof detail === "string" && detail) || `表面码服务请求失败（${response.status}）`;
  // Native views inspect status (including 429) and expect a readable error string.
  return new Response(JSON.stringify({ error: message }), {
    status: response.status, headers: { "Content-Type": "application/json" },
  });
}
