const DENOMINATIONS = [20, 10, 5, 1] as const;

export function splitIntoChips(amount: number): number[] {
  if (!Number.isSafeInteger(amount) || amount < 0) return [];
  let remaining = amount;
  const chips: number[] = [];
  for (const denomination of DENOMINATIONS) {
    const count = Math.floor(remaining / denomination);
    for (let index = 0; index < count; index += 1) chips.push(denomination);
    remaining %= denomination;
  }
  return chips;
}

export function clampBet(value: number, pot: number): number {
  if (!Number.isFinite(value) || !Number.isFinite(pot)) return 0;
  return Math.min(Math.max(Math.trunc(value), 1), Math.max(Math.trunc(pot), 0));
}
