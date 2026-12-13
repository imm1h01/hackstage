const englishRegions = new Intl.DisplayNames(["en"], { type: "region", fallback: "none" });
const romanianRegions = new Intl.DisplayNames(["ro"], { type: "region", fallback: "none" });
const alphabet = Array.from("ABCDEFGHIJKLMNOPQRSTUVWXYZ");

export const defaultMarket = "global";
export const benchmarkRegions = [
  "Africa", "Asia", "Central America and Caribbean", "Europe", "North America", "Oceania", "South America",
];
export const marketOptions = alphabet.flatMap((first) => alphabet.flatMap((last) => {
  const code = first + last;
  const name = englishRegions.of(code);
  return name && /^(?!AA|EU|EZ|UN|XA|XB|ZZ)[A-Z]{2}$/.test(code) ? [{ code, name }] : [];
})).sort((first, second) => first.name.localeCompare(second.name, "en"));

const normalize = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").trim().toLowerCase();
const knownMarkets = new Map(marketOptions.map(({ code, name }) => [code, name]));
const preferenceNames = new Map(marketOptions.flatMap(({ code, name }) => [
  [normalize(name), code], [normalize(romanianRegions.of(code) ?? name), code],
]));

export function marketCode(value) {
  const code = typeof value === "string" ? value.trim().toUpperCase() : "";
  return knownMarkets.has(code) ? code : undefined;
}

export function preferredMarket(value) {
  if (typeof value !== "string") return undefined;
  const name = normalize(value);
  return marketCode(value) ?? preferenceNames.get(name) ?? (name === "uk" ? "GB" : undefined);
}

export function marketRegion(value) {
  if (typeof value !== "string") return undefined;
  const region = normalize(value);
  if (region === "europa") return "Europe";
  return benchmarkRegions.find((name) => normalize(name) === region);
}

export function marketName(code) {
  return code === defaultMarket ? "Worldwide" : knownMarkets.get(code) ?? code;
}
