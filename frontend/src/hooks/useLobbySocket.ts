import { useEffect } from "react";

import { getLobby } from "../api";
import type { LobbySnapshot } from "../types";

const INITIAL_RETRY_DELAY = 1000;
const MAX_RETRY_DELAY = 30000;

interface UseLobbySocketProps {
  lobbyId: number;
  userId: number;
  onSnapshot: (snapshot: LobbySnapshot) => void;
  onError: (message: string) => void;
}

export function useLobbySocket({
  lobbyId,
  userId,
  onSnapshot,
  onError,
}: UseLobbySocketProps) {
  useEffect(() => {
    if (lobbyId < 1 || userId < 1) return;
    let active = true;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${window.location.host}/ws/lobby/${lobbyId}/`;
    let socket: WebSocket | null = null;
    let retryTimer: number | undefined;
    let retryDelay = INITIAL_RETRY_DELAY;

    function connect() {
      if (!active) return;
      socket = new WebSocket(url);

      socket.addEventListener("open", () => {
        retryDelay = INITIAL_RETRY_DELAY;
        void getLobby(lobbyId)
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
        if (active) onError("Live updates are unavailable. Reconnecting…");
      });
      socket.addEventListener("close", () => {
        if (!active) return;
        retryTimer = window.setTimeout(connect, retryDelay);
        retryDelay = Math.min(retryDelay * 2, MAX_RETRY_DELAY);
      });
    }

    connect();
    return () => {
      active = false;
      if (retryTimer !== undefined) window.clearTimeout(retryTimer);
      socket?.close();
    };
  }, [lobbyId, onError, onSnapshot, userId]);
}
