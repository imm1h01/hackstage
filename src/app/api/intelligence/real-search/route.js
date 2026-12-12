import { intelligenceRequest } from "@/lib/intelligence-api";
import { platformSessionFromRequest } from "@/lib/require-session";

export async function GET(request) {
  const headers = { "Cache-Control": "private, no-store" };
  if (!await platformSessionFromRequest(request)) {
    return Response.json({ reason: "Sign in to search real artists." }, { status: 401, headers });
  }
  const params = request.nextUrl.searchParams;
  const query = params.get("q")?.trim() ?? "";
  if (query.length < 2 || query.length > 100) {
    return Response.json({ reason: "Enter between 2 and 100 characters." }, { status: 400, headers });
  }
  const result = await intelligenceRequest("/real/artists/search", {
    q: query, live: params.get("live") === "true", limit: 12,
  }, { signal: request.signal });
  if (result.retryAfter) headers["Retry-After"] = result.retryAfter;
  return Response.json(result.data ?? { reason: result.reason }, { status: result.code ?? 200, headers });
}
