export const stages = ["emerging", "rising", "accelerating", "viral", "peak", "stable", "declining", "dormant", "recovery"];

const formatter = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });

export function displayValue(value, unit = "") {
  if (value === undefined || value === null || value === "" || (typeof value === "number" && !Number.isFinite(value))) return "N/A";
  return `${typeof value === "number" ? formatter.format(value) : value}${unit}`;
}

// Why VYBE leaves an artist out of its evaluations (vybe-eligibility-1).
export const exclusionLabels = {
  deceased: "Deceased", disbanded: "Disbanded", signed: "Signed to a label", known_locally: "Already known in their country",
  established: "Established for 15 years or more", no_streaming_profile: "No public streaming profile to verify",
};

export const percent = (fraction) => displayValue(Number.isFinite(fraction) ? fraction * 100 : null, "%");
export const readable = (value) => typeof value === "string" ? value.replace(/^[a-z0-9]+(?:_[a-z0-9]+)+$/g, (label) => label.replaceAll("_", " ")) : "";

export function selectedArtistHref(path, artist) {
  if (!artist?.artistId) return path;
  if (artist.dataMode !== "synthetic") {
    if (path === "/studio") {
      const query = new URLSearchParams({ artist: artist.artistId });
      if (artist.asOf) query.set("asOf", artist.asOf);
      return `/studio?${query}`;
    }
    if (path !== "/forecast" || artist.dataMode === "real_metadata") return path;
    const query = new URLSearchParams({ mode: artist.dataMode, horizon: String(artist.forecastHorizon ?? 14) });
    if (artist.asOf) query.set("asOf", artist.asOf);
    return `/discover/${encodeURIComponent(artist.artistId)}?${query}`;
  }
  if (!["/forecast", "/recommendations", "/studio", "/label", "/recruitment"].includes(path)) return path;
  const query = new URLSearchParams({ artist: artist.artistId });
  if (artist.asOf) query.set("asOf", artist.asOf);
  if (path === "/forecast") {
    query.set("horizon", String(artist.forecastHorizon ?? 14));
    if (artist.intervalLevel) query.set("interval", String(artist.intervalLevel));
  }
  return `${path}?${query}`;
}
