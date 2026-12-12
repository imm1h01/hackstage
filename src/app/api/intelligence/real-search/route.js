import { intelligenceRequest } from "@/lib/intelligence-api";
import { platformSessionFromRequest } from "@/lib/require-session";

export async function GET(request) {
  const headers = { "Cache-Control": "private, no-store" };
  if (!await platformSessionFromRequest(request)) {
    return Response.json({ reason: "Sign in to search real artists." }, { status: 401, headers });
  }
  const params = request.nextUrl.searchParams;
  const query = params.get("q")?.trim() ?? "";
  const offset = params.get("offset") ?? "0";
  if (query.length < 2 || query.length > 100) {
    return Response.json({ reason: "Enter between 2 and 100 characters." }, { status: 400, headers });
  }
  if (!/^\d{1,5}$/.test(offset) || Number(offset) > 20000) {
    return Response.json({ reason: "The result page is out of range." }, { status: 400, headers });
  }
  const result = await intelligenceRequest("/real/artists/search", {
    q: query, live: params.get("live") === "true", limit: 12, offset,
  }, { signal: request.signal });
  if (result.retryAfter) headers["Retry-After"] = result.retryAfter;
  return Response.json(result.data ?? { reason: result.reason }, { status: result.code ?? 200, headers });
}
