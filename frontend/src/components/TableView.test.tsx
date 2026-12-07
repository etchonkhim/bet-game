import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Auth, LobbySnapshot } from "../types";
import { TableView } from "./TableView";

const host: Auth = { id: 1, username: "Host" };

const lobby: LobbySnapshot = {
  id: 10,
  code: "ABC123",
  admin_id: host.id,
  share: 10,
  direction: "CCW",
  status: "ACTIVE",
  pool: 30,
  seats: [
    {
      id: host.id,
      username: host.username,
      seat_index: 0,
      net_total: 0,
      is_active: true,
    },
    {
      id: 2,
      username: "Next player",
      seat_index: 1,
      net_total: 0,
      is_active: true,
    },
  ],
  dealer_id: host.id,
  round: {
    id: 12,
    number: 1,
    dealer_id: host.id,
    state: "FIRST_BET",
    turn_order: [2, host.id],
    current_turn_index: 0,
    result: null,
    winner_id: null,
    bets: [],
    votes: [],
  },
  round_history: [],
  log: [],
};

describe("TableView betting turn", () => {
  it("shows everyone which player is currently up to bet", () => {
    const { container } = render(
      <TableView
        auth={host}
        lobby={lobby}
        onBet={vi.fn().mockResolvedValue(undefined)}
        onFold={vi.fn().mockResolvedValue(undefined)}
        onVote={vi.fn().mockResolvedValue(undefined)}
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("It's Next player's turn to bet");
    expect(container.querySelector(".seat-current-turn")).toHaveTextContent("Next player");
  });
});
