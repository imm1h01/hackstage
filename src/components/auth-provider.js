"use client";

import { createContext, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { onIdTokenChanged } from "firebase/auth";
import { getFirebaseAuth } from "@/lib/firebase";
import { authHref } from "@/lib/auth-routes";
import { clearServerSession, logoutPending, setServerSession } from "@/lib/auth-session-client";

const initialSession = { auth: null, user: null, status: "loading" };
const AuthContext = createContext(initialSession);
const hydrationSubscribe = () => () => {};
const browserSnapshot = () => true;
const serverSnapshot = () => false;

export function AuthProvider({ children, protectedWorkspace = false }) {
  const [session, setSession] = useState(initialSession);

  useEffect(() => {
    let active = true;
    let unsubscribe;
    let auth;
    let lastToken;
    let checking = false;
    const unavailable = () => {
      if (active) setSession({ auth: null, user: null, status: "unavailable" });
    };

    async function renew(user) {
      if (!protectedWorkspace || !active || checking || logoutPending()) return;
      if (!user) {
        await clearServerSession().catch(() => {});
        if (active && !auth.currentUser) window.location.replace(authHref({ next: location.pathname + location.search }));
        return;
      }

      checking = true;
      try {
        const token = await user.getIdToken();
        if (active && auth.currentUser?.uid === user.uid && token !== lastToken && !logoutPending()) {
          await setServerSession(token);
          lastToken = token;
        }
      } catch {
        // Keep the existing server session until expiry during a temporary network outage.
      } finally {
        checking = false;
        if (active && !auth.currentUser && !logoutPending()) void renew(null);
      }
    }

    function refreshVisible() {
      if (!document.hidden && auth?.currentUser) void renew(auth.currentUser);
    }

    function verifyRestoredPage(event) {
      if (event.persisted) window.location.reload();
    }

    try {
      auth = getFirebaseAuth();
      unsubscribe = onIdTokenChanged(auth, (user) => {
        if (!active) return;
        setSession({ auth, user, status: "ready" });
        if (protectedWorkspace) void renew(user);
      }, unavailable);
    } catch {
      unavailable();
    }

    const timer = protectedWorkspace ? window.setInterval(refreshVisible, 4 * 60 * 1000) : undefined;
    if (protectedWorkspace) {
      document.addEventListener("visibilitychange", refreshVisible);
      window.addEventListener("pageshow", verifyRestoredPage);
    }
    return () => {
      active = false;
      unsubscribe?.();
      if (timer !== undefined) window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisible);
      window.removeEventListener("pageshow", verifyRestoredPage);
    };
  }, [protectedWorkspace]);

  return <AuthContext.Provider value={session}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const session = useContext(AuthContext);
  // A streamed route can hydrate after Firebase has restored the browser session.
  const hydrated = useSyncExternalStore(hydrationSubscribe, browserSnapshot, serverSnapshot);
  return hydrated ? session : initialSession;
}
