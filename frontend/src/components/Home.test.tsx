import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Auth, LobbySnapshot, Seat } from "../types";
import { LobbyRoom } from "./Home";

const host: Auth = { id: 1, username: "Host" };
const firstSeat: Seat = {
  id: 1,
  username: "Host",
  seat_index: 0,
  net_total: 0,
  is_active: true,
};
const secondSeat: Seat = {
  id: 2,
  username: "Player",
  seat_index: 1,
  net_total: 0,
  is_active: true,
};

function lobbyWithSeats(seats: Seat[]): LobbySnapshot {
  return {
    id: 10,
    code: "ABC123",
    admin_id: host.id,
    share: 10,
    direction: "CCW",
    status: "WAITING",
    pool: 0,
    seats,
    dealer_id: null,
    round: null,
    round_history: [],
    log: [],
  };
}

describe("LobbyRoom seat order", () => {
  it("includes a player who joined after the host loaded the lobby", async () => {
    const onSeats = vi.fn().mockResolvedValue(undefined);
    const props = {
      auth: host,
      error: null,
      busy: false,
      onStart: vi.fn().mockResolvedValue(undefined),
      onRefresh: vi.fn().mockResolvedValue(undefined),
      onSettings: vi.fn().mockResolvedValue(undefined),
      onSeats,
      onLeave: vi.fn(),
      onForce: vi.fn().mockResolvedValue(undefined),
      onVoid: vi.fn().mockResolvedValue(undefined),
      onSkip: vi.fn().mockResolvedValue(undefined),
      onEnd: vi.fn().mockResolvedValue(undefined),
    };
    const { rerender } = render(
      <LobbyRoom {...props} lobby={lobbyWithSeats([firstSeat])} />,
    );

    rerender(
      <LobbyRoom {...props} lobby={lobbyWithSeats([firstSeat, secondSeat])} />,
    );

    expect(await screen.findByRole("button", { name: "Move Player up" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save seat order" }));

    expect(onSeats).toHaveBeenCalledWith([firstSeat.id, secondSeat.id], null);
  });
});
