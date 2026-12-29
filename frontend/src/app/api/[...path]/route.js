export const runtime = "nodejs";
export const dynamic = "force-dynamic";

import { clearAccessCookie, readAccessToken, setAccessCookie } from "../session.js";

const omittedRequestHeaders = new Set([
  "host", "connection", "content-length", "transfer-encoding", "accept-encoding",
]);
const omittedResponseHeaders = new Set([
  "connection", "content-length", "transfer-encoding", "content-encoding", "set-cookie",
]);

async function forward(request, { params }) {
  const { path } = await params;
  const route = path.join("/");
  if (!["GET", "HEAD"].includes(request.method) && request.headers.get("x-requested-with") !== "XMLHttpRequest") {
    return Response.json({ detail: "Invalid request" }, { status: 403 });
  }
  const isAuth = ["auth/login", "auth/register", "auth/refresh", "auth/logout"].includes(route);
  const isTokenResponse = route === "auth/login" || route === "auth/refresh";
  const accessToken = isAuth ? null : readAccessToken(request);
  if (!isAuth && !accessToken) {
    return Response.json({ detail: "Authentication required" }, { status: 401 });
  }
  const base = process.env.BACKEND_API_URL || "http://localhost:8000";
  const target = new URL(`/api/${path.map(encodeURIComponent).join("/")}${new URL(request.url).search}`, base);
  const headers = new Headers(request.headers);
  for (const name of omittedRequestHeaders) headers.delete(name);
  headers.delete("authorization");
  headers.delete("cookie");
  if (isAuth && (route === "auth/refresh" || route === "auth/logout")) {
    const refresh = request.headers.get("cookie")?.split(";")
      .map((part) => part.trim())
      .find((part) => part.startsWith("genai_refresh="));
    if (refresh) headers.set("cookie", refresh);
  } else if (!isAuth) {
    headers.set("authorization", `Bearer ${accessToken}`);
  }

  let response;
  try {
    response = await fetch(target, {
      method: request.method,
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
      duplex: "half",
      cache: "no-store",
    });
  } catch {
    return Response.json({ detail: "Backend unavailable" }, { status: 502 });
  }

  const responseHeaders = new Headers(response.headers);
  for (const name of omittedResponseHeaders) responseHeaders.delete(name);
  for (const cookie of response.headers.getSetCookie()) responseHeaders.append("set-cookie", cookie);
  responseHeaders.set("cache-control", "no-store");
  if (isTokenResponse && response.ok) {
    const payload = await response.json();
    if (typeof payload.access_token !== "string") {
      return Response.json({ detail: "Invalid authentication response" }, { status: 502 });
    }
    setAccessCookie(responseHeaders, payload.access_token);
    return Response.json({ token_type: "bearer" }, { status: response.status, headers: responseHeaders });
  }
  if (route === "auth/logout") clearAccessCookie(responseHeaders);
  return new Response(response.body, {
    status: response.status,
    headers: responseHeaders,
  });
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
