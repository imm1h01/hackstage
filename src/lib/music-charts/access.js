import "server-only";

import { createHash, timingSafeEqual } from "node:crypto";
import { platformSessionFromRequest } from "@/lib/require-session";

const headers = { "Cache-Control": "private, no-store" };

function digest(value) {
  return createHash("sha256").update(value).digest();
}

/** True when the request carries "Authorization: Bearer <CRON_SECRET>", the header Vercel Cron sends. */
export function hasCronSecret(request) {
  const secret = process.env.CRON_SECRET?.trim();
  const header = request.headers.get("authorization") ?? "";
  if (!secret || secret.length < 16 || !header.startsWith("Bearer ")) return false;
  return timingSafeEqual(digest(header.slice(7)), digest(secret));
}

/** Workspace users authenticate with the VYBE session; services and schedulers with CRON_SECRET. */
export async function chartAccess(request) {
  if (hasCronSecret(request)) return { kind: "service" };
  const session = await platformSessionFromRequest(request);
  return session ? { kind: "user", uid: session.uid } : null;
}

export function reply(data, status = 200, extra = {}) {
  return Response.json(data, { status, headers: { ...headers, ...extra } });
}

export function denied() {
  return reply({ error: "Sign in to VYBE or send the CRON_SECRET bearer token." }, 401, { "WWW-Authenticate": "Bearer" });
}

export function limitParameter(value, fallback = 25, maximum = 40) {
  if (value === null || value === undefined || value === "") return fallback;
  return /^\d{1,3}$/.test(value) && Number(value) >= 1 ? Math.min(maximum, Number(value)) : null;
}
