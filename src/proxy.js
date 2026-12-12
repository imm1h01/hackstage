import { NextResponse } from "next/server";
import { authHref, isPlatformPath } from "./lib/auth-routes";
import { SessionCookie, sessionCookieOptions, verifyFirebaseSession } from "./lib/firebase-session";
import { appOrigin } from "./lib/request-origin";

export async function proxy(request) {
  const { pathname, search } = request.nextUrl;
  if (!isPlatformPath(pathname)) return NextResponse.next();

  const token = request.cookies.get(SessionCookie)?.value;
  const session = await verifyFirebaseSession(token);
  if (session) {
    const response = NextResponse.next();
    response.headers.set("Cache-Control", "private, no-store");
    return response;
  }

  const target = new URL(authHref({ next: pathname + search }), appOrigin(request));
  const response = NextResponse.redirect(target);
  response.headers.set("Cache-Control", "private, no-store");
  if (token) response.cookies.set(SessionCookie, "", { ...sessionCookieOptions, maxAge: 0 });
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|vybe.svg).*)"],
};
