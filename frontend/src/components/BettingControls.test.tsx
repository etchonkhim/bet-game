import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { BettingControls } from "./BettingControls";

describe("BettingControls", () => {
  it("replaces the 15 preset with Bet all for the current pot", async () => {
    const onBet = vi.fn().mockResolvedValue(undefined);
    render(<BettingControls pot={37} onBet={onBet} onFold={vi.fn()} />);

    expect(screen.queryByRole("button", { name: "15" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Bet all" }));

    await waitFor(() => expect(onBet).toHaveBeenCalledWith(37));
  });

  it("disables Bet all when the pot is empty", () => {
    render(<BettingControls pot={0} onBet={vi.fn()} onFold={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Bet all" })).toBeDisabled();
  });
});
