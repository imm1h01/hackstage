const reasons = {
  emerging: "Growth needs a second collection at least 6 hours after the first.",
  breakout: "The breakout index needs a measured growth score.",
};

/** Public payload for one ranked list of a scope summary. */
export function scopeResponse(summary, ranking, limit = 25) {
  const items = (summary?.[ranking] ?? []).slice(0, limit);
  let status = summary?.status ?? "unavailable";
  let reason = summary?.reason ?? null;
  let message = summary?.message ?? null;
  if (status === "available" && !items.length && reasons[ranking]) {
    status = "insufficient_history";
    reason = "growth_needs_baseline";
    message = reasons[ranking];
  }
  return {
    scope: summary?.scope ?? null,
    label: summary?.label ?? null,
    ranking,
    status,
    reason,
    message,
    asOf: summary?.asOf ?? null,
    generatedAt: summary?.generatedAt ?? null,
    scoringVersion: summary?.scoringVersion ?? null,
    methodology: summary?.methodology ?? null,
    coverage: summary?.coverage ?? null,
    sources: (summary?.sources ?? []).map(({ target, sourceLabel, regionLabel, status: sourceStatus, fetchedAt, entryCount, baselineAt, error }) =>
      ({ target, sourceLabel, regionLabel, status: sourceStatus, fetchedAt, entryCount, baselineAt, error })),
    items,
    ...(ranking === "emerging" ? { niche: (summary?.niche ?? []).slice(0, limit) } : {}),
  };
}
