import "server-only";

import { cookies } from "next/headers";
import { LABEL_COUNTRY_COOKIE } from "./label-market.js";
import { marketCode } from "./market-preference.js";

/** The country whose artists the signed-in label can sign, from the cookie the profile provider keeps current. */
export async function labelCountry() {
  const store = await cookies();
  return marketCode(store.get(LABEL_COUNTRY_COOKIE)?.value) ?? null;
}

/** The same value read from a route handler's request. */
export function labelCountryFromRequest(request) {
  return marketCode(request.cookies.get(LABEL_COUNTRY_COOKIE)?.value) ?? null;
}
