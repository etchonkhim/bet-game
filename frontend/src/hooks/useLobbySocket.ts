import { useEffect } from "react";

import { getLobby } from "../api";
import type { Auth, LobbySnapshot } from "../types";

interface UseLobbySocketProps {
  lobbyId: number;
  auth: Auth;
  onSnapshot: (snapshot: LobbySnapshot) => void;
  onError: (message: string) => void;
}

export function useLobbySocket({
  lobbyId,
  auth,
  onSnapshot,
  onError,
}: UseLobbySocketProps) {
  useEffect(() => {
    if (lobbyId < 1 || auth.id < 1) return;
    let active = true;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(`${protocol}//${window.location.host}/ws/lobby/${lobbyId}/`);

    socket.addEventListener("open", () => {
      void getLobby(lobbyId, auth)
        .then((snapshot) => {
          if (active) onSnapshot(snapshot);
        })
        .catch((error: unknown) => {
          if (active) onError(error instanceof Error ? error.message : "Could not reload the lobby.");
        });
    });
    socket.addEventListener("message", (event: MessageEvent<string>) => {
      try {
        const payload: unknown = JSON.parse(event.data);
        if (
          typeof payload === "object" &&
          payload !== null &&
          "snapshot" in payload &&
          typeof payload.snapshot === "object" &&
          payload.snapshot !== null
        ) {
          onSnapshot(payload.snapshot as LobbySnapshot);
        }
      } catch {
        onError("Received an invalid lobby update.");
      }
    });
    socket.addEventListener("error", () => {
      if (active) onError("Live updates are unavailable. Use Refresh to reload the latest state.");
    });
    return () => {
      active = false;
      socket.close();
    };
  }, [auth, lobbyId, onError, onSnapshot]);
}
