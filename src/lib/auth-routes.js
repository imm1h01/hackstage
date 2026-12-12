const platformRoots = new Set([
  "dashboard", "discover", "radar", "rankings", "compare", "forecast", "market",
  "recommendations", "lab", "label", "studio", "recruitment", "arena", "cont",
]);

export function isPlatformPath(pathname) {
  const first = pathname.split("/")[1];
  return platformRoots.has(first?.split(".")[0]);
}

export function platformDestination(value) {
  if (typeof value !== "string" || value.length > 1500 || !value.startsWith("/")
    || value.startsWith("//") || /[\\\u0000-\u0020\u007f]/.test(value)) return "/dashboard";
  const origin = "https://vybe.invalid";
  const url = new URL(value, origin);
  if (url.origin !== origin || !isPlatformPath(url.pathname)) return "/dashboard";
  return url.pathname + url.search + url.hash;
}

export function authHref({ mode = "login", next } = {}) {
  const params = new URLSearchParams();
  if (mode === "register" || mode === "reset") params.set("mode", mode);
  const destination = platformDestination(next);
  if (destination !== "/dashboard") params.set("next", destination);
  const query = params.toString();
  return `/autentificare${query ? `?${query}` : ""}`;
}
