import { SignJWT, importPKCS8 } from "jose";
import { StoreError, storeKey } from "./store.js";

const SCOPES = "https://www.googleapis.com/auth/firebase.database https://www.googleapis.com/auth/userinfo.email";
const GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token";

export function firebaseDatabaseUrl(value) {
  let url;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  const host = url.hostname;
  if (url.protocol !== "https:" || url.username || url.password || url.port || url.search || url.hash
    || !["", "/"].includes(url.pathname) || !(host.endsWith(".firebaseio.com") || host.endsWith(".firebasedatabase.app"))) return null;
  return url.origin;
}

function serviceAccount(value) {
  let account;
  try {
    account = typeof value === "string" ? JSON.parse(value) : value;
  } catch {
    account = null;
  }
  if (account?.type !== "service_account" || typeof account.client_email !== "string" || typeof account.private_key !== "string") {
    throw new StoreError("VYBE_CHARTS_FIREBASE_CREDENTIALS must contain a Firebase service account key in JSON.");
  }
  const tokenUri = account.token_uri ?? GOOGLE_TOKEN_URI;
  if (tokenUri !== GOOGLE_TOKEN_URI) throw new StoreError("The service account must use the Google OAuth token endpoint.");
  return { ...account, token_uri: tokenUri };
}

/**
 * Store each chart document as a JSON string in Firebase Realtime Database through the REST API.
 * Requests act as the uid vybe-music-charts-<environment> so database.rules.json limits them to musicCharts/<environment>.
 */
export function createFirebaseStore({ databaseUrl, credentials, environment, fetchImpl = globalThis.fetch, timeoutMs = 8000 }) {
  const origin = firebaseDatabaseUrl(databaseUrl);
  if (!origin) throw new StoreError("Set a Firebase Realtime Database URL in NEXT_PUBLIC_FIREBASE_DATABASE_URL or VYBE_CHARTS_FIREBASE_DATABASE_URL.");
  const account = serviceAccount(credentials);
  const override = JSON.stringify({ uid: `vybe-music-charts-${environment}` });
  let token = null;

  async function accessToken() {
    if (token && token.expiresAt - 60_000 > Date.now()) return token.value;
    const now = Math.floor(Date.now() / 1000);
    let assertion;
    try {
      const key = await importPKCS8(account.private_key, "RS256");
      assertion = await new SignJWT({ scope: SCOPES })
        .setProtectedHeader({ alg: "RS256", typ: "JWT", ...(account.private_key_id ? { kid: account.private_key_id } : {}) })
        .setIssuer(account.client_email).setAudience(account.token_uri).setIssuedAt(now).setExpirationTime(now + 3600)
        .sign(key);
    } catch (error) {
      throw new StoreError("The Firebase service account key could not sign a token request.", error);
    }
    const response = await call(account.token_uri, {
      method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion }).toString(),
    });
    const body = await response.json().catch(() => null);
    if (!response.ok || typeof body?.access_token !== "string") throw new StoreError(`Google OAuth rejected the service account (HTTP ${response.status}).`);
    token = { value: body.access_token, expiresAt: Date.now() + (Number(body.expires_in) || 3600) * 1000 };
    return token.value;
  }

  async function call(url, init) {
    try {
      return await fetchImpl(url, { ...init, signal: AbortSignal.timeout(timeoutMs), cache: "no-store", redirect: "error" });
    } catch (error) {
      throw new StoreError("Firebase Realtime Database could not be reached.", error);
    }
  }

  function documentUrl(key) {
    const url = new URL(`${origin}/musicCharts/${environment}/${storeKey(key)}.json`);
    url.searchParams.set("auth_variable_override", override);
    return url;
  }

  async function request(key, { method = "GET", body, etag, wantEtag = false } = {}) {
    const headers = { Authorization: `Bearer ${await accessToken()}` };
    if (wantEtag) headers["X-Firebase-ETag"] = "true";
    if (etag) headers["if-match"] = etag;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const response = await call(documentUrl(key), { method, headers, body: body === undefined ? undefined : JSON.stringify(JSON.stringify(body)) });
    if (response.status === 412) return { conflict: true };
    if (!response.ok) throw new StoreError(`Firebase Realtime Database answered HTTP ${response.status} for ${key}.`);
    const raw = await response.json().catch(() => undefined);
    if (raw === undefined) throw new StoreError(`Firebase returned an unreadable document for ${key}.`);
    let value = null;
    if (typeof raw === "string") {
      try {
        value = JSON.parse(raw);
      } catch (error) {
        throw new StoreError(`Stored document ${key} is not valid JSON.`, error);
      }
    } else if (raw !== null) {
      throw new StoreError(`Stored document ${key} has an unexpected shape.`);
    }
    return { value, etag: response.headers.get("etag") };
  }

  return {
    kind: "firebase",
    durable: true,
    read: async (key) => (await request(key)).value,
    write: async (key, value) => {
      await request(key, { method: "PUT", body: value });
    },
    async update(key, change) {
      for (let index = 0; index < 5; index += 1) {
        const current = await request(key, { wantEtag: true });
        const next = await change(current.value);
        const result = await request(key, { method: "PUT", body: next, etag: current.etag });
        if (!result.conflict) return next;
      }
      throw new StoreError(`${key} changed too often to update. Retry the collection run.`);
    },
    describe: () => ({ kind: "firebase", durable: true, path: `musicCharts/${environment}` }),
  };
}
