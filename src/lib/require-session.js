import "server-only";

import { cache } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { authHref } from "./auth-routes";
import { SessionCookie, verifyFirebaseSession } from "./firebase-session";

const readSession = cache(async () => {
  await connection();
  const jar = await cookies();
  return verifyFirebaseSession(jar.get(SessionCookie)?.value);
});

export async function requirePlatformSession() {
  const session = await readSession();
  if (!session) redirect(authHref());
  return session;
}

export async function platformSessionFromRequest(request) {
  return verifyFirebaseSession(request.cookies.get(SessionCookie)?.value);
}
