/** Convert validated whole percentages into exact minor-unit allocations. */
export function calculateBudget(allocations, budget, currency, allowedChannels) {
  if (!Array.isArray(allocations) || !allocations.length) throw new Error('Empty allocation.');
  const seen = new Set();
  for (const { channel, percentage } of allocations) {
    if (!allowedChannels.includes(channel) || seen.has(channel) || !Number.isInteger(percentage) ||
        percentage < 0 || percentage > 100) throw new Error('Invalid channel or percentage.');
    seen.add(channel);
  }
  if (allocations.reduce((sum, item) => sum + item.percentage, 0) !== 100) {
    throw new Error('Percentages must total 100.');
  }
  const digits = new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits;
  const scale = 10 ** digits;
  const amounts = allocateUnits(allocations, Math.round(budget * scale));
  return allocations.map((item, index) => ({ ...item, amount: amounts[index] / scale }));
}

export function allocateUnits(allocations, units) {
  if (!Number.isSafeInteger(units) || units < 0 || !allocations.length
    || allocations.some(({ percentage }) => !Number.isInteger(percentage) || percentage < 0 || percentage > 100)
    || allocations.reduce((sum, item) => sum + item.percentage, 0) !== 100) throw new Error('Invalid allocation total.');
  const total = BigInt(units);
  const parts = allocations.map(({ percentage }, index) => {
    const product = total * BigInt(percentage);
    return { index, units: product / 100n, remainder: Number(product % 100n) };
  });
  const unassigned = Number(total - parts.reduce((sum, part) => sum + part.units, 0n));
  const largest = [...parts].sort((a, b) => b.remainder - a.remainder || a.index - b.index);
  for (const part of largest.slice(0, unassigned)) part.units += 1n;
  return parts.map((part) => Number(part.units));
}
