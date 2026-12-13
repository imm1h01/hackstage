import { preferredMarket } from "./market-preference.js";

/**
 * A label signs only artists from its own market. The browser stores the country of the profile's primary market in
 * this cookie so that server-rendered pages can list only the artists the label can sign.
 */
export const LABEL_COUNTRY_COOKIE = "vybe_label_country";

/** ISO country code of the profile's primary market, or null when it names no country (for example a region). */
export function labelCountryOf(profile) {
  const code = preferredMarket(profile?.primaryMarket) ?? null;
  // The catalog stores the United Kingdom under its ISO code.
  return code === "UK" ? "GB" : code;
}
