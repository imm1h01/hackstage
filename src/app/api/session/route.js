import { NextResponse } from "next/server";
import { SessionCookie, sessionCookieOptions, verifyFirebaseSession } from "@/lib/firebase-session";
import { isAppOrigin } from "@/lib/request-origin";

const responseHeaders = { "Cache-Control": "private, no-store" };

function reply(status) {
  return new NextResponse(null, { status, headers: responseHeaders });
}

export async function POST(request) {
  if (!isAppOrigin(request)) return reply(403);
  const authorization = request.headers.get("authorization") ?? "";
  const token = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  const session = await verifyFirebaseSession(token);
  if (!session) return reply(401);

  const response = reply(204);
  response.cookies.set(SessionCookie, token, { ...sessionCookieOptions, expires: new Date(session.expiresAt * 1000) });
  return response;
}

export function DELETE(request) {
  if (!isAppOrigin(request)) return reply(403);
  const response = reply(204);
  response.cookies.set(SessionCookie, "", { ...sessionCookieOptions, maxAge: 0 });
  return response;
}
