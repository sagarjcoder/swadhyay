"use server";

export async function getQuestion(language: "en" | "hi", answer: string) {
  const api = process.env.API_BASE_URL || "http://127.0.0.1:8000";
  const response = await fetch(api + "/v1/lessons/forces/prediction", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language, answer }),
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error("Lesson unavailable");
  return (await response.json()).question as string;
}
