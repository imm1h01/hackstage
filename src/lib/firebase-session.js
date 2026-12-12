import { createRemoteJWKSet, jwtVerify } from "jose";

const signingKeys = createRemoteJWKSet(new URL(
  "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com",
), { timeoutDuration: 4000 });

export const SessionCookie = process.env.NODE_ENV === "production" ? "__Host-vybe_session" : "vybe_session";
export const sessionCookieOptions = {
  httpOnly: true,
  secure: process.env.NODE_ENV === "production",
  sameSite: "lax",
  path: "/",
};

export async function verifyFirebaseSession(token) {
  const projectId = process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID;
  if (!projectId || typeof token !== "string" || !token || token.length > 3600) return null;

  try {
    const { payload } = await jwtVerify(token, signingKeys, {
      algorithms: ["RS256"],
      audience: projectId,
      issuer: `https://securetoken.google.com/${projectId}`,
      requiredClaims: ["sub", "exp", "iat", "auth_time"],
    });
    const now = Math.floor(Date.now() / 1000);
    if (typeof payload.sub !== "string" || !payload.sub || payload.sub.length > 128
      || payload.aud !== projectId || payload.firebase?.sign_in_provider === "anonymous"
      || !Number.isSafeInteger(payload.auth_time)
      || payload.auth_time > now || payload.auth_time < 1
      || !Number.isSafeInteger(payload.iat) || payload.iat > now
      || !Number.isSafeInteger(payload.exp) || payload.exp > now + 3600) return null;
    return { uid: payload.sub, expiresAt: payload.exp };
  } catch {
    return null;
  }
}
