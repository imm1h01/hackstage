"use client";

import { useEffect } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { SCOPES } from "@/lib/music-charts/config";
import { preferredMarket } from "@/lib/market-preference";
import { useWorkspaceProfile } from "./profile-provider";

/**
 * Opens chart pages on the profile's primary market when VYBE collects charts there and the URL names no scope.
 * Links that set `scope` keep the reader's choice.
 */
export function ScopePreference() {
  const pathname = usePathname();
  const query = useSearchParams();
  const router = useRouter();
  const { profile } = useWorkspaceProfile();
  const preferred = preferredMarket(profile?.primaryMarket)?.toLowerCase();
  const serialized = query.toString();

  useEffect(() => {
    const parameters = new URLSearchParams(serialized);
    if (parameters.has("scope") || !preferred || !Object.hasOwn(SCOPES, preferred)) return;
    parameters.set("scope", preferred);
    parameters.delete("offset");
    router.replace(pathname + "?" + parameters.toString(), { scroll: false });
  }, [pathname, preferred, router, serialized]);

  return null;
}
