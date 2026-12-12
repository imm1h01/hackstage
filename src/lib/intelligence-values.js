export const stages = ["emerging", "rising", "accelerating", "viral", "peak", "stable", "declining", "dormant", "recovery"];

export function displayValue(value, unit = "") {
  return value === undefined || value === null || value === "" ? "N/A" : `${value}${unit}`;
}
