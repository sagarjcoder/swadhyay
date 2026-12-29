import { NextRequest } from "next/server";
import { apiRequest } from "../../api-server";
import { uploadBytes, uploadMiB } from "../../upload-limit";

export const maxDuration = 120;

async function forward(req: NextRequest) {
  const method = req.method;
  const path = req.nextUrl.pathname;
  const origin = req.headers.get("origin");
  const allowed = (
    process.env.ALLOWED_ORIGINS || "http://localhost:3000,http://127.0.0.1:3000"
  ).split(",");
  if (origin && !allowed.includes(origin))
    return new Response(null, { status: 403 });
  if (!/^\/v1\/[a-z0-9/-]+$/.test(path))
    return new Response(null, { status: 404 });
  if (method !== "GET" && req.headers.get("x-swadhyay") !== "1")
    return new Response(null, { status: 403 });
  // Only this authenticated route accepts bytes. All other requests stay JSON.
  const upload = method === "POST" && path === "/v1/materials";
  const headersIn = new Headers({
    "Content-Type": "application/json",
    "x-swadhyay": "1",
  });
  let body: ArrayBuffer | string | undefined;
  if (upload) {
    const size = Number(req.headers.get("content-length"));
    if (!Number.isSafeInteger(size) || size <= 0)
      return Response.json(
        { detail: "A file with a known length is required." },
        { status: 411 },
      );
    if (size > uploadBytes)
      return Response.json(
        { detail: `Choose a file up to ${uploadMiB} MiB.` },
        { status: 413 },
      );
    for (const key of [
      "content-type",
      "x-file-name",
      "x-source-language",
      "x-content-type",
    ]) {
      const value = req.headers.get(key);
      if (value) headersIn.set(key, value);
    }
    body = await req.arrayBuffer();
    if (body.byteLength !== size) return new Response(null, { status: 400 });
  } else if (method !== "GET") {
    body = await req.text();
    if (body.length > 8000) return new Response(null, { status: 413 });
  }
  const session = req.cookies.get("swadhyay_session")?.value || "";
  headersIn.set("cookie", "swadhyay_session=" + session);
  const query = new URLSearchParams();
  if (method === "GET" && path.endsWith("/teaching")) {
    const skill = req.nextUrl.searchParams.get("skill");
    if (skill !== null) query.set("skill", skill);
  }
  const endpoint = query.size ? path + "?" + query.toString() : path;
  const response = await apiRequest(endpoint, {
    method,
    body,
    cache: "no-store",
    headers: headersIn,
    signal: AbortSignal.timeout(path === "/v1/courses" ? 100000 : 55000),
  }).catch(() => null);
  if (!response || !response.headers.get("content-type")?.includes("application/json"))
    return Response.json(
      { detail: "Service temporarily unavailable." },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  const headers = new Headers({
    "Content-Type": "application/json",
    "Cache-Control": "private, no-store",
  });
  const retry = response.headers.get("retry-after");
  if (retry) headers.set("retry-after", retry);
  if (path === "/v1/codes" && response.ok) {
    const json = await response.json();
    return Response.json(
      {
        ok: true,
        inbox: json.local_inbox
          ? "http://127.0.0.1:" + (process.env.INBOX_PORT || "8025")
          : "",
      },
      { headers },
    );
  }
  const cookie = response.headers
    .getSetCookie()
    .find((value) => value.startsWith("swadhyay_session="));
  if (cookie) headers.set("set-cookie", cookie);
  if (path.endsWith("/voice") && response.ok)
    return Response.json(
      { ...(await response.json()), url: process.env.VOICE_PUBLIC_URL },
      { headers },
    );
  return new Response(response.body, { headers, status: response.status });
}
export { forward as GET, forward as POST, forward as PATCH, forward as DELETE };
