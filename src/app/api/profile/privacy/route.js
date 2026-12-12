import { platformSessionFromRequest } from "@/lib/require-session";

function reply(privacy, status = 200) {
  return Response.json({ privacy }, { status, headers: { "Cache-Control": "private, no-store" } });
}

export async function GET(request) {
  const session = await platformSessionFromRequest(request);
  if (!session) return reply("session", 401);

  try {
    const database = new URL(process.env.NEXT_PUBLIC_FIREBASE_DATABASE_URL);
    const emulator = process.env.NODE_ENV === "development" && database.protocol === "http:" &&
      ["localhost", "127.0.0.1", "[::1]"].includes(database.hostname);
    if ((!emulator && database.protocol !== "https:") || database.username || database.password) return reply("unavailable");

    database.searchParams.set("shallow", "true");
    const signal = AbortSignal.timeout(5500);
    const checks = await Promise.all(["/profiles.json", `/profiles/${encodeURIComponent(session.uid)}.json`].map(async (path) => {
      const url = new URL(database);
      url.pathname = path;
      const response = await fetch(url, { cache: "no-store", redirect: "error", signal });
      void response.body?.cancel().catch(() => {});
      if (response.ok) return "public";
      if (response.status === 401 || response.status === 403) return "private";
      return "unavailable";
    }));
    return reply(checks.includes("public") ? "public" : checks.every((value) => value === "private") ? "private" : "unavailable");
  } catch {
    return reply("unavailable");
  }
}
