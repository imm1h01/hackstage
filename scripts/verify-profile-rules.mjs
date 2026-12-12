import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

const host = process.env.FIREBASE_DATABASE_EMULATOR_HOST;
if (!/^127\.0\.0\.1:\d+$/.test(host ?? "")) throw new Error("Run this check against a local Firebase Database Emulator.");
const project = "demo-vybe-profile";
const alice = randomUUID();
const bob = randomUUID();
const timestamp = { ".sv": "timestamp" };
const encode = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
const profile = {
  displayName: "Ada VYBE", workspaceRole: "manager", organization: "Signal Records", primaryMarket: "România",
  createdAt: timestamp, updatedAt: timestamp,
};

function token(uid, provider = "password") {
  const now = Math.floor(Date.now() / 1000);
  return `${encode({ alg: "none", typ: "JWT" })}.${encode({
    iss: `https://securetoken.google.com/${project}`, aud: project, iat: now, exp: now + 3600,
    sub: uid, user_id: uid, auth_time: now, firebase: { sign_in_provider: provider },
  })}.`;
}

async function request(path, auth, method = "GET", data) {
  const url = new URL(`http://${host}/${path}.json`);
  url.searchParams.set("ns", `${project}-default-rtdb`);
  if (auth) url.searchParams.set("auth", auth);
  return fetch(url, {
    method, signal: AbortSignal.timeout(6000),
    headers: data === undefined ? undefined : { "Content-Type": "application/json" },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
}

async function denied(...args) {
  const response = await request(...args);
  assert.ok([401, 403].includes(response.status), `Expected access denied for ${args[0]} (${args[2] ?? "GET"}), got ${response.status}.`);
  await response.body?.cancel();
}

const owner = token(alice);
const other = token(bob);
const ownPath = `profiles/${alice}`;
await denied("profiles");
await denied(ownPath);
await denied(ownPath, undefined, "PUT", profile);
await denied(ownPath, token(alice, "anonymous"));
await denied(ownPath, token(alice, "anonymous"), "PUT", profile);
await denied("profiles", owner);
await denied(ownPath, other, "PUT", profile);
assert.equal((await request(ownPath, owner)).status, 200);
for (const field of ["displayName", "workspaceRole", "organization", "primaryMarket"]) {
  const incomplete = { ...profile };
  delete incomplete[field];
  await denied(ownPath, owner, "PUT", incomplete);
}

const created = await request(ownPath, owner, "PUT", profile);
assert.equal(created.status, 200);
const saved = await (await request(ownPath, owner)).json();
assert.equal(saved.displayName, profile.displayName);
assert.ok(Number.isSafeInteger(saved.createdAt));
assert.ok(Number.isSafeInteger(saved.updatedAt));
await denied(ownPath, other);
await denied(ownPath, owner, "PATCH", { workspaceRole: "admin", updatedAt: timestamp });
await denied(ownPath, owner, "PATCH", { admin: true, updatedAt: timestamp });
await denied(ownPath, owner, "PATCH", { displayName: " ", updatedAt: timestamp });
await denied(ownPath, owner, "PATCH", { displayName: "A".repeat(61), updatedAt: timestamp });
await denied(ownPath, owner, "PATCH", { createdAt: saved.createdAt - 1000, updatedAt: timestamp });
await denied(ownPath, owner, "PATCH", { organization: "No timestamp", updatedAt: 1 });
await denied(ownPath, owner, "PATCH", { organization: null, updatedAt: timestamp });
await denied(ownPath, owner, "PATCH", { primaryMarket: null, updatedAt: timestamp });
await denied(ownPath, owner, "DELETE");

assert.equal((await request(ownPath, owner, "PATCH", { primaryMarket: "Romania", updatedAt: timestamp })).status, 200);
const edited = await (await request(ownPath, owner)).json();
assert.equal(edited.primaryMarket, "Romania");
assert.equal(edited.createdAt, saved.createdAt);
assert.ok(edited.updatedAt >= saved.updatedAt);
console.log("Passed: owner-only access, browser isolation, validated fields, timestamps and profile lifecycle.");
