"use client";

import { signOut } from "firebase/auth";

let writes = Promise.resolve();
let loggingOut = false;

function queue(operation) {
  const pending = writes.then(operation);
  writes = pending.catch(() => {});
  return pending;
}

export function setServerSession(token) {
  return queue(async () => {
    if (loggingOut) return;
    const result = await fetch("/api/session", { method: "POST", headers: { Authorization: `Bearer ${token}` } });
    if (!result.ok) throw new Error("session/unavailable");
  });
}

export function clearServerSession() {
  return queue(async () => {
    const result = await fetch("/api/session", { method: "DELETE" });
    if (!result.ok) throw new Error("session/unavailable");
  });
}

export function logoutPending() {
  return loggingOut;
}

export async function endSession(auth) {
  if (loggingOut) return;
  loggingOut = true;
  try {
    await clearServerSession();
    await signOut(auth);
  } catch (error) {
    loggingOut = false;
    throw error;
  }
}
