import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";
import { NextRequest } from "next/server.js";

// Resolve the route's TypeScript imports and Next's server-only marker in Node.
const hooks = registerHooks({
  resolve(name, context, next) {
    if (name === "server-only")
      return next("next/dist/compiled/server-only/empty.js", context);
    if (name === "next/server") return next("next/server.js", context);
    if (name.startsWith("../../") && context.parentURL.endsWith("/route.ts"))
      return next(name + ".ts", context);
    return next(name, context);
  },
});
const { POST } = await import("../app/v1/[...path]/route.ts");
hooks.deregister();

const alias = "swadhyay-woad.vercel.app";
const domain = "swadhyay.gosagar.com";
process.env.ALLOWED_ORIGINS = "https://" + domain;
process.env.API_BASE_URL = "https://api.example.test";
process.env.API_SHARED_SECRET = "0".repeat(64);

function signup(host, origin, marker = "1") {
  return POST(new NextRequest(`https://${host}/v1/signup`, {
    method: "POST",
    headers: { host, origin, "x-swadhyay": marker, "content-type": "application/json" },
    body: "{}",
  }));
}

test("signup reaches the API from both production addresses", async (t) => {
  const upstream = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ ok: true }, { status: 201 }),
  );
  for (const host of [domain, alias]) {
    const response = await signup(host, "https://" + host);
    assert.equal(response.status, 201, host);
  }
  assert.equal(upstream.mock.callCount(), 2);
});

test("signup rejects unrelated origins and still requires the client header", async (t) => {
  const upstream = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  for (const request of [
    [alias, "https://other.vercel.app"],
    [domain, "https://" + alias],
    [alias, "http://" + alias],
    [alias, "https://" + alias, ""],
  ]) {
    assert.equal((await signup(...request)).status, 403);
  }
  assert.equal(upstream.mock.callCount(), 0);
});
