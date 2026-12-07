import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { LobbySnapshot } from "./types";

const api = vi.hoisted(() => ({
  authenticate: vi.fn(),
  getLobby: vi.fn(),
  getSession: vi.fn(),
  post: vi.fn(),
  request: vi.fn(),
}));

vi.mock("./api", () => api);
vi.mock("./hooks/useLobbySocket", () => ({ useLobbySocket: () => undefined }));

import App from "./App";

const lobby: LobbySnapshot = {
  id: 25,
  code: "ABC123",
  admin_id: 7,
  share: 10,
  direction: "CCW",
  status: "WAITING",
  pool: 0,
  seats: [
    {
      id: 7,
      username: "Host",
      seat_index: 0,
      net_total: 0,
      is_active: true,
    },
  ],
  dealer_id: null,
  round: null,
  round_history: [],
  log: [],
};

describe("App session restoration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });

  it("reopens the signed-in user's last lobby after a reload", async () => {
    api.getSession.mockResolvedValue({ id: 7, username: "Host" });
    api.getLobby.mockResolvedValue(lobby);
    sessionStorage.setItem("table-stakes:lobby:7", "25");

    render(<App />);

    expect(await screen.findByText("ABC123")).toBeInTheDocument();
    expect(api.getLobby).toHaveBeenCalledWith(25);
  });
});
