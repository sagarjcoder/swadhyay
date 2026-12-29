import "server-only";

// Only call the configured backend, never a URL supplied by the browser.
export async function apiRequest(path: string, options: RequestInit) {
  const base = new URL(process.env.API_BASE_URL || "http://127.0.0.1:8000");
  const target = new URL(path, base);
  if (target.origin !== base.origin || !target.pathname.startsWith("/v1/"))
    throw new Error("Invalid API path");

  const headers = new Headers(options.headers);
  const id = process.env.CF_ACCESS_CLIENT_ID;
  const secret = process.env.CF_ACCESS_CLIENT_SECRET;
  if (process.env.VERCEL || id || secret) {
    if (!id || !secret || base.protocol !== "https:")
      throw new Error("Cloudflare Access requires HTTPS and both credentials");
    headers.set("CF-Access-Client-Id", id);
    headers.set("CF-Access-Client-Secret", secret);
  }
  return fetch(target, { ...options, headers, redirect: "error" });
}
