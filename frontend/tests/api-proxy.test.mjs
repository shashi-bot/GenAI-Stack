import assert from "node:assert/strict";
import http from "node:http";
import { after, before, test } from "node:test";
import { GET, POST } from "../src/app/api/[...path]/route.js";

let server;
let lastAuthorization;
let accessCookie;

before(async () => {
  server = http.createServer((request, response) => {
    if (request.url === "/api/auth/refresh") {
      response.writeHead(200, {
        "content-type": "application/json",
        "set-cookie": "genai_refresh=abc; HttpOnly; Path=/api/auth",
      });
      response.end('{"access_token":"test"}');
      return;
    }
    if (request.url === "/api/auth/logout") {
      response.writeHead(204, { "set-cookie": "genai_refresh=; HttpOnly; Path=/api/auth; Max-Age=0" });
      response.end();
      return;
    }
    lastAuthorization = request.headers.authorization;
    if (request.url === "/api/auth/me") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end('{"id":1,"email":"user@example.com"}');
      return;
    }
    response.writeHead(200, { "content-type": "application/x-ndjson" });
    response.write('{"type":"delta","text":"first"}\n');
    setTimeout(() => response.end('{"type":"delta","text":"second"}\n'), 20);
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  process.env.BACKEND_API_URL = `http://127.0.0.1:${server.address().port}`;
  process.env.BFF_SESSION_KEY = "test-only-bff-session-key-longer-than-32-chars";
});

after(async () => {
  delete process.env.BACKEND_API_URL;
  delete process.env.BFF_SESSION_KEY;
  await new Promise((resolve) => server.close(resolve));
});

test("stores the access token in an encrypted HttpOnly cookie and hides it from JSON", async () => {
  const request = new Request("http://localhost:3000/api/auth/refresh", {
    method: "POST",
    headers: {
      "x-requested-with": "XMLHttpRequest",
      cookie: "genai_refresh=old",
    },
  });
  const response = await POST(request, { params: Promise.resolve({ path: ["auth", "refresh"] }) });
  assert.equal(response.status, 200);
  const cookies = response.headers.getSetCookie();
  assert.equal(cookies.length, 2);
  assert.ok(cookies.every((cookie) => cookie.includes("HttpOnly")));
  accessCookie = cookies.find((cookie) => cookie.startsWith("genai_access=")).split(";")[0];
  assert.ok(!accessCookie.includes("test"));
  assert.equal((await response.json()).access_token, undefined);
  const profile = await GET(new Request("http://localhost:3000/api/auth/me", {
    headers: { cookie: accessCookie, authorization: "Bearer forged" },
  }), { params: Promise.resolve({ path: ["auth", "me"] }) });
  assert.equal(profile.status, 200);
  assert.equal(lastAuthorization, "Bearer test");
});

test("passes streamed answer chunks through to the browser", async () => {
  const request = new Request("http://localhost:3000/api/chat/stream", {
    method: "POST",
    headers: { cookie: accessCookie, "x-requested-with": "XMLHttpRequest" },
  });
  const response = await POST(request, { params: Promise.resolve({ path: ["chat", "stream"] }) });
  const reader = response.body.getReader();
  const first = await reader.read();
  assert.match(new TextDecoder().decode(first.value), /first/);
  let remainder = "";
  for (;;) {
    const part = await reader.read();
    if (part.done) break;
    remainder += new TextDecoder().decode(part.value);
  }
  assert.match(remainder, /second/);
});

test("rejects unauthenticated and cross-site style mutation requests", async () => {
  const unauthorized = await GET(new Request("http://localhost:3000/api/documents/"), {
    params: Promise.resolve({ path: ["documents"] }),
  });
  assert.equal(unauthorized.status, 401);
  const noHeader = await POST(new Request("http://localhost:3000/api/chat/stream", {
    method: "POST",
    headers: { cookie: accessCookie },
  }), { params: Promise.resolve({ path: ["chat", "stream"] }) });
  assert.equal(noHeader.status, 403);
});

test("logout clears the encrypted access cookie", async () => {
  const request = new Request("http://localhost:3000/api/auth/logout", {
    method: "POST",
    headers: { cookie: `${accessCookie}; genai_refresh=abc`, "x-requested-with": "XMLHttpRequest" },
  });
  const response = await POST(request, { params: Promise.resolve({ path: ["auth", "logout"] }) });
  assert.equal(response.status, 204);
  assert.ok(response.headers.getSetCookie().some((cookie) => cookie.startsWith("genai_access=;") && cookie.includes("Max-Age=0")));
});
