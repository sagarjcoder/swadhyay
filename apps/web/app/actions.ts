"use server";

import { apiRequest } from "./api-server";

export async function getQuestion(language: "en" | "hi", answer: string) {
  const response = await apiRequest("/v1/lessons/forces/prediction", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language, answer }),
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error("Lesson unavailable");
  return (await response.json()).question as string;
}
