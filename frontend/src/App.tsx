import { useCallback, useEffect, useState } from "react";

import { authenticate, getLobby, getSession, post, request } from "./api";
import { AuthScreen } from "./components/AuthScreen";
import { Home, LobbyRoom } from "./components/Home";
import { SeatEditor } from "./components/SeatEditor";
import { TableView } from "./components/TableView";
import { useLobbySocket } from "./hooks/useLobbySocket";
import type { Auth, CandidateType, LobbySnapshot } from "./types";

function lobbyStorageKey(userId: number): string {
  return `table-stakes:lobby:${userId}`;
}

export default function App() {
  const [auth, setAuth] = useState<Auth | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [lobby, setLobby] = useState<LobbySnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [forceWinner, setForceWinner] = useState("BANKER");
  const [forceCandidate, setForceCandidate] = useState("");

  const onSnapshot = useCallback((snapshot: LobbySnapshot) => {
    setLobby(snapshot);
    setError(null);
  }, []);
  const onSocketError = useCallback((message: string) => setError(message), []);

  useEffect(() => {
    let active = true;
    async function restoreApp() {
      try {
        const session = await getSession();
        let savedLobby: LobbySnapshot | null = null;
        if (session) {
          const savedLobbyId = sessionStorage.getItem(lobbyStorageKey(session.id));
          if (savedLobbyId) {
            const lobbyId = Number(savedLobbyId);
            if (Number.isSafeInteger(lobbyId) && lobbyId > 0) {
              try {
                savedLobby = await getLobby(lobbyId);
              } catch (reason: unknown) {
                if (active) {
                  setError(
                    reason instanceof Error
                      ? `Could not restore the lobby: ${reason.message}`
                      : "Could not restore the lobby.",
                  );
                }
              }
            } else {
              sessionStorage.removeItem(lobbyStorageKey(session.id));
            }
          }
        }
        if (active) {
          setAuth(session);
          setLobby(savedLobby);
        }
      } catch (reason: unknown) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Could not restore your session.");
        }
      } finally {
        if (active) setCheckingSession(false);
      }
    }
    void restoreApp();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (auth && lobby) {
      sessionStorage.setItem(lobbyStorageKey(auth.id), String(lobby.id));
    }
  }, [auth, lobby]);

  useLobbySocket({
    lobbyId: lobby?.id ?? -1,
    userId: auth?.id ?? -1,
    onSnapshot,
    onError: onSocketError,
  });

  async function perform<T>(action: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try {
      return await action();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Something went wrong. Please try again.");
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  async function signIn(mode: "login" | "register", username: string, password: string) {
    const result = await perform(() => authenticate(mode, username, password));
    if (result) setAuth(result);
  }

  async function createLobby(share: number) {
    const result = await perform(() =>
      post<LobbySnapshot>("/lobbies", { share }),
    );
    if (result) setLobby(result);
  }

  async function joinLobby(code: string) {
    const result = await perform(() =>
      post<LobbySnapshot>(`/lobbies/${encodeURIComponent(code)}/join`),
    );
    if (result) setLobby(result);
  }

  async function startGame(userIds: number[], dealerId: number | null) {
    if (!lobby) return;
    const result = await perform(() =>
      (async () => {
        await request<LobbySnapshot>(`/lobbies/${lobby.id}/seats`, {
          method: "PATCH",
          body: JSON.stringify({ user_ids: userIds, dealer_id: dealerId }),
        });
        return post<LobbySnapshot>(`/lobbies/${lobby.id}/start`, {
          dealer_id: dealerId,
        });
      })(),
    );
    if (result) setLobby(result);
  }

  async function refreshLobby() {
    if (!lobby || !auth) return;
    const result = await perform(() => getLobby(lobby.id));
    if (result) setLobby(result);
  }

  async function saveSettings(share: number, direction: "CCW" | "CW") {
    if (!lobby || !auth) return;
    const result = await perform(() =>
      request<LobbySnapshot>(`/lobbies/${lobby.id}/settings`, {
        method: "PATCH",
        body: JSON.stringify({ share, direction }),
      }),
    );
    if (result) setLobby(result);
  }

  async function saveSeats(userIds: number[], dealerId: number | null) {
    if (!lobby || !auth) return;
    const result = await perform(() =>
      request<LobbySnapshot>(`/lobbies/${lobby.id}/seats`, {
        method: "PATCH",
        body: JSON.stringify({ user_ids: userIds, dealer_id: dealerId }),
      }),
    );
    if (result) setLobby(result);
  }

  async function postRound(action: string, body: object = {}) {
    if (!lobby?.round || !auth) return;
    const result = await perform(() =>
      post<LobbySnapshot>(
        `/rounds/${lobby.round!.id}/${action}`,
        body,
      ),
    );
    if (result) setLobby(result);
  }

  async function placeBet(amount: number, onBehalfOf?: number) {
    await postRound("bet", {
      amount,
      request_id: crypto.randomUUID(),
      ...(onBehalfOf ? { on_behalf_of: onBehalfOf } : {}),
    });
  }

  async function fold(onBehalfOf?: number) {
    await postRound("fold", {
      request_id: crypto.randomUUID(),
      ...(onBehalfOf ? { on_behalf_of: onBehalfOf } : {}),
    });
  }

  async function castVote(
    candidateType: CandidateType,
    candidateUserId?: number,
    onBehalfOf?: number,
  ) {
    await postRound("vote", {
      candidate_type: candidateType,
      candidate_user_id: candidateUserId,
      request_id: crypto.randomUUID(),
      ...(onBehalfOf ? { on_behalf_of: onBehalfOf } : {}),
    });
  }

  async function forceResult(candidateType: CandidateType, candidateUserId?: number) {
    await postRound("force-result", {
      candidate_type: candidateType,
      candidate_user_id: candidateUserId,
    });
  }

  async function endGame() {
    if (!lobby || !auth) return;
    const result = await perform(() =>
      post<LobbySnapshot>(`/lobbies/${lobby.id}/end`),
    );
    if (result) setLobby(result);
  }

  async function logout() {
    if (auth) await perform(() => post("/auth/logout"));
    if (auth) sessionStorage.removeItem(lobbyStorageKey(auth.id));
    setAuth(null);
    setLobby(null);
  }

  function leaveLobby() {
    if (auth) sessionStorage.removeItem(lobbyStorageKey(auth.id));
    setLobby(null);
  }

  if (!auth) {
    return <AuthScreen busy={busy || checkingSession} error={error} onSubmit={signIn} />;
  }
  if (!lobby) {
    return (
      <Home
        auth={auth}
        busy={busy}
        error={error}
        onCreate={createLobby}
        onJoin={joinLobby}
        onLogout={logout}
      />
    );
  }
  if (lobby.status === "ACTIVE" && lobby.round) {
    return (
      <>
        <header className="topbar table-topbar">
          <button className="wordmark wordmark-button" onClick={leaveLobby} type="button">Table Stakes</button>
          <div className="lobby-code"><span>TABLE CODE</span><strong>{lobby.code}</strong></div>
          <button className="text-button" onClick={() => void refreshLobby()} type="button">Refresh</button>
        </header>
        {error && <p className="error-message global-error" role="alert">{error}</p>}
        <TableView
          auth={auth}
          lobby={lobby}
          onBet={placeBet}
          onFold={fold}
          onVote={castVote}
        />
        {auth.id === lobby.admin_id && (
          <SeatEditor
            disabled={
              !["FIRST_BET", "COMPLETED", "VOIDED", "SKIPPED"].includes(lobby.round.state) ||
              lobby.round.bets.length > 0
            }
            lobby={lobby}
            onSeats={saveSeats}
            onSettings={saveSettings}
          />
        )}
        {auth.id === lobby.admin_id && (
          <section className="host-tools host-tools-bottom">
            <button className="button button-outline" onClick={() => void endGame()} type="button">End game</button>
            <button className="text-button" onClick={() => void perform(() => postRound("void"))} type="button">Void round</button>
            {["FIRST_BET", "BETTING", "VOTING"].includes(lobby.round.state) && (
              <button
                className="text-button"
                disabled={lobby.round.bets.some((bet) => bet.amount > 0)}
                onClick={() => void perform(() => postRound("skip"))}
                type="button"
              >
                Skip round
              </button>
            )}
            {lobby.round.state === "VOTING" && (
              <>
                <select onChange={(event) => setForceWinner(event.target.value)} value={forceWinner}>
                  <option value="BANKER">Banker</option>
                  <option value="PLAYER">Player</option>
                </select>
                {forceWinner === "PLAYER" && (
                  <select onChange={(event) => setForceCandidate(event.target.value)} value={forceCandidate}>
                    <option value="">Choose player</option>
                    {lobby.seats.filter((seat) => seat.is_active).map((seat) => (
                      <option key={seat.id} value={seat.id}>{seat.username}</option>
                    ))}
                  </select>
                )}
                <button
                  className="text-button"
                  disabled={forceWinner === "PLAYER" && !forceCandidate}
                  onClick={() => void forceResult(
                    forceWinner as CandidateType,
                    forceCandidate ? Number(forceCandidate) : undefined,
                  )}
                  type="button"
                >
                  Force result
                </button>
              </>
            )}
          </section>
        )}
      </>
    );
  }

  return (
    <LobbyRoom
      auth={auth}
      busy={busy}
      error={error}
      lobby={lobby}
      onEnd={endGame}
      onForce={forceResult}
      onLeave={leaveLobby}
      onRefresh={refreshLobby}
      onSeats={saveSeats}
      onSettings={saveSettings}
      onSkip={() => postRound("skip")}
      onStart={startGame}
      onVoid={() => postRound("void")}
    />
  );
}
