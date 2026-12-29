import "server-only";

// Both the /v1 proxy and server actions authenticate here, never in the browser.
export async function apiRequest(path: string, options: RequestInit) {
  const base = new URL(process.env.API_BASE_URL || "http://127.0.0.1:8000");
  const target = new URL(path, base);
  if (target.origin !== base.origin || !target.pathname.startsWith("/v1/"))
    throw new Error("Invalid API path");

  const headers = new Headers(options.headers);
  headers.delete("Authorization");
  const secret = process.env.API_SHARED_SECRET;
  if (process.env.VERCEL || secret !== undefined) {
    if (!secret || !/^[a-f0-9]{64}$/.test(secret) || base.protocol !== "https:")
      throw new Error("The API requires HTTPS and a valid API_SHARED_SECRET");
    headers.set("Authorization", `Bearer ${secret}`);
  }
  return fetch(target, {
    ...options,
    headers,
    cache: "no-store",
    redirect: "error",
  });
}
