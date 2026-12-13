"use client";

import { useEffect } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { benchmarkRegions, defaultMarket, marketCode, marketOptions, marketRegion, preferredMarket } from "@/lib/market-preference";
import { countrySelect } from "./market-intelligence.module.css";
import { useWorkspaceProfile } from "./profile-provider";

export function MarketPreference({ chartCountry, chartRegion, caption = "Chart market" }) {
  const pathname = usePathname();
  const query = useSearchParams();
  const router = useRouter();
  const { profile } = useWorkspaceProfile();
  const requested = query.get("country");
  const selected = requested === defaultMarket ? defaultMarket : marketCode(requested);
  const selectedRegion = marketRegion(query.get("region"));
  const preference = preferredMarket(profile?.primaryMarket);
  const region = marketRegion(profile?.primaryMarket);
  const active = selected ?? (selectedRegion ? "region:" + selectedRegion
    : chartCountry || (chartRegion ? "region:" + chartRegion : defaultMarket));
  const serialized = query.toString();

  useEffect(() => {
    if (selected || selectedRegion || (!preference && !region)) return;
    const parameters = new URLSearchParams(serialized);
    if (preference) parameters.set("country", preference);
    else parameters.set("region", region);
    parameters.delete("offset");
    router.replace(pathname + "?" + parameters.toString(), { scroll: false });
  }, [pathname, preference, region, router, selected, selectedRegion, serialized]);

  function changeMarket(event) {
    const parameters = new URLSearchParams(serialized);
    const value = event.target.value;
    parameters.delete("country");
    parameters.delete("region");
    if (value.startsWith("region:")) parameters.set("region", value.slice(7));
    else parameters.set("country", value);
    parameters.delete("offset");
    router.push(pathname + "?" + parameters.toString(), { scroll: false });
  }

  return <label className={countrySelect}>
    {caption}
    <select name="chart-country" value={active} onChange={changeMarket}>
      <option value={defaultMarket}>Worldwide</option>
      <optgroup label="Regions">
        {benchmarkRegions.map((name) => <option key={name} value={"region:" + name}>{name}</option>)}
      </optgroup>
      <optgroup label="Countries">
        {marketOptions.map(({ code, name }) => <option key={code} value={code}>{name}</option>)}
      </optgroup>
    </select>
  </label>;
}
