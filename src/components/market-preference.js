"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { SCOPES } from "@/lib/music-charts/config";
import { marketName, preferredMarket } from "@/lib/market-preference";
import { useWorkspaceProfile } from "./profile-provider";

const countries = Object.values(SCOPES).filter(({ local }) => local);

/** The chart scope of the profile's primary market, when VYBE collects charts there. */
function useRegionScope() {
  const { profile } = useWorkspaceProfile();
  const code = preferredMarket(profile?.primaryMarket);
  const scope = code?.toLowerCase();
  return { code, scope: scope && SCOPES[scope]?.local ? scope : null };
}

/** Opens the page on the profile's region when the URL names no scope. Links that set `scope` keep the choice. */
function useRegionDefault(regionScope) {
  const router = useRouter();
  const pathname = usePathname();
  const serialized = useSearchParams().toString();
  useEffect(() => {
    const parameters = new URLSearchParams(serialized);
    if (parameters.has("scope") || !regionScope) return;
    parameters.set("scope", regionScope);
    parameters.delete("offset");
    router.replace(pathname + "?" + parameters.toString(), { scroll: false });
  }, [pathname, regionScope, router, serialized]);
}

/** For pages without a market selector, such as the dashboard. */
export function ScopePreference() {
  useRegionDefault(useRegionScope().scope);
  return null;
}

/** Global, the reader's region from their profile in Firebase, or a country they pick. */
export function ScopeSelector({ path, scope, query = {} }) {
  const router = useRouter();
  const region = useRegionScope();
  useRegionDefault(region.scope);
  const href = (id) => `${path}?${new URLSearchParams(Object.entries({ ...query, scope: id })
    .filter(([, value]) => value != null && value !== ""))}`;

  const mode = scope === "global" ? "global" : scope === region.scope ? "region" : "country";
  const regionHint = region.code ? `VYBE does not collect charts for ${marketName(region.code)} yet.`
    : "Set your primary market in your account to use your region.";
  return <nav className="discover-modes scope-selector" aria-label="Chart market">
    <Link href={href("global")} aria-current={mode === "global" ? "page" : undefined}>Global</Link>
    {region.scope ? <Link href={href(region.scope)} aria-current={mode === "region" ? "page" : undefined}>
      Your region · {SCOPES[region.scope].label}
    </Link> : <span className="scope-disabled" aria-disabled="true" title={regionHint}>Your region</span>}
    <label className="scope-country" data-active={mode === "country" || undefined}>
      <span>Specific country</span>
      <select value={mode === "country" ? scope : ""} aria-label="Specific country"
        onChange={(event) => event.target.value && router.push(href(event.target.value))}>
        <option value="">Choose…</option>
        {countries.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
      </select>
    </label>
  </nav>;
}
