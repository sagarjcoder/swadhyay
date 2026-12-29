import type { NextConfig } from "next";

if (process.env.VERCEL_ENV === "production") {
  for (const key of ["API_BASE_URL", "ALLOWED_ORIGINS", "VOICE_PUBLIC_URL"]) {
    if (!process.env[key]?.trim()) throw new Error(`Missing ${key} in Vercel Production`);
  }
  if (!/^[a-f0-9]{64}$/.test(process.env.API_SHARED_SECRET ?? ""))
    throw new Error("Set API_SHARED_SECRET to the 64 lowercase hex characters from the VPS");
  for (const origin of [process.env.API_BASE_URL!, ...process.env.ALLOWED_ORIGINS!.split(",")]) {
    const url = new URL(origin);
    if (url.protocol !== "https:" || url.origin !== origin)
      throw new Error("Use exact HTTPS origins without paths or trailing slashes");
  }
  const voice = new URL(process.env.VOICE_PUBLIC_URL!);
  if (voice.protocol !== "wss:" || voice.origin + "/voice" !== process.env.VOICE_PUBLIC_URL)
    throw new Error("VOICE_PUBLIC_URL must be wss://your-host/voice");
}

const config: NextConfig = {
  output: process.env.VERCEL ? undefined : "standalone",
  devIndicators: false,
  // Keep the browser and route handler below Vercel's default 4.5 MB limit.
  env: {
    NEXT_PUBLIC_UPLOAD_MIB:
      process.env.VERCEL && process.env.VERCEL_SUPPORT_LARGE_REQUEST_BODY !== "1"
        ? "4"
        : "10",
  },
};

export default config;
