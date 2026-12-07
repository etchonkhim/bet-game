import { describe, expect, it } from "vitest";

import { clampBet, splitIntoChips } from "./chips";

describe("chip amounts", () => {
  it("breaks custom amounts into descending 20, 10, 5 and 1 chips", () => {
    expect(splitIntoChips(47)).toEqual([20, 20, 5, 1, 1]);
  });

  it("clamps whole-number bets to the pot", () => {
    expect(clampBet(19.8, 15)).toBe(15);
    expect(clampBet(0, 15)).toBe(1);
    expect(clampBet(7, 0)).toBe(0);
  });

  it("rejects amounts that cannot be represented as safe integer chips", () => {
    expect(splitIntoChips(Number.POSITIVE_INFINITY)).toEqual([]);
    expect(splitIntoChips(-1)).toEqual([]);
  });
});
