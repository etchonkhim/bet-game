import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import type { Auth, LobbySnapshot } from "../types";

interface HomeProps {
  auth: Auth;
  error: string | null;
  busy: boolean;
  onCreate: (share: number) => Promise<void>;
  onJoin: (code: string) => Promise<void>;
  onLogout: () => Promise<void>;
}

export function Home({ auth, error, busy, onCreate, onJoin, onLogout }: HomeProps) {
  const [share, setShare] = useState("10");
  const [code, setCode] = useState("");

  function join(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void onJoin(code.trim().toUpperCase());
  }

  return (
    <main className="home-page">
      <header className="topbar">
        <a className="wordmark" href="/">Table Stakes</a>
        <span className="welcome">Welcome, {auth.username}</span>
        <button className="text-button" onClick={() => void onLogout()} type="button">Log out</button>
      </header>
      <section className="home-hero">
        <p className="section-kicker">A seat at the table</p>
        <h1>Keep the game<br />in good company.</h1>
        <p className="muted">Track the pot, bets and votes together. Settle up away from the screen.</p>
      </section>
      {error && <p className="error-message global-error" role="alert">{error}</p>}
      <section className="home-actions">
        <article className="action-card">
          <span className="action-number">01</span>
          <h2>Deal a new table</h2>
          <p>Start a lobby and invite players with a six-character code.</p>
          <label htmlFor="share">Seed share</label>
          <div className="inline-form">
            <input id="share" min="1" onChange={(event) => setShare(event.target.value)} type="number" value={share} />
            <button
              className="button button-gold"
              disabled={busy}
              onClick={() => void onCreate(Math.max(1, Math.trunc(Number(share))))}
              type="button"
            >
              Create lobby
            </button>
          </div>
        </article>
        <article className="action-card">
          <span className="action-number">02</span>
          <h2>Join the table</h2>
          <p>Enter the lobby code shared by the host.</p>
          <form className="inline-form" onSubmit={join}>
            <label className="visually-hidden" htmlFor="join-code">Lobby code</label>
            <input
              autoCapitalize="characters"
              id="join-code"
              maxLength={6}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
              placeholder="ABC123"
              required
              value={code}
            />
            <button className="button button-gold" disabled={busy || code.length !== 6} type="submit">Join</button>
          </form>
        </article>
      </section>
    </main>
  );
}

export function LobbyRoom({
  lobby,
  auth,
  error,
  busy,
  onStart,
  onRefresh,
  onSettings,
  onSeats,
  onLeave,
  onForce,
  onVoid,
  onSkip,
  onEnd,
}: {
  lobby: LobbySnapshot;
  auth: Auth;
  error: string | null;
  busy: boolean;
  onStart: (userIds: number[], dealerId: number | null) => Promise<void>;
  onRefresh: () => Promise<void>;
  onSettings: (share: number, direction: "CCW" | "CW") => Promise<void>;
  onSeats: (userIds: number[], dealerId: number | null) => Promise<void>;
  onLeave: () => void;
  onForce: (candidateType: "PLAYER" | "BANKER", candidateUserId?: number) => Promise<void>;
  onVoid: () => Promise<void>;
  onSkip: () => Promise<void>;
  onEnd: () => Promise<void>;
}) {
  const isHost = auth.id === lobby.admin_id;
  const currentRound = lobby.round;
  const [share, setShare] = useState(String(lobby.share));
  const [direction, setDirection] = useState<"CCW" | "CW">(lobby.direction);
  const [seats, setSeats] = useState(lobby.seats.filter((seat) => seat.is_active));
  const [dealerId, setDealerId] = useState<number | null>(lobby.dealer_id);
  const [winner, setWinner] = useState("BANKER");
  const [candidate, setCandidate] = useState("");

  useEffect(() => {
    const activeSeats = lobby.seats.filter((seat) => seat.is_active);
    const activeIds = new Set(activeSeats.map((seat) => seat.id));
    setSeats((current) => {
      const currentIds = new Set(current.map((seat) => seat.id));
      const retained = current.filter((seat) => activeIds.has(seat.id));
      const added = activeSeats.filter((seat) => !currentIds.has(seat.id));
      if (retained.length === current.length && added.length === 0) return current;
      return [...retained, ...added];
    });
  }, [lobby.seats]);

  function moveSeat(index: number, offset: number) {
    const reordered = [...seats];
    const target = index + offset;
    if (target < 0 || target >= reordered.length) return;
    [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
    setSeats(reordered);
  }

  return (
    <main className="lobby-page">
      <header className="topbar">
        <button className="wordmark wordmark-button" onClick={onLeave} type="button">Table Stakes</button>
        <div className="lobby-code"><span>TABLE CODE</span><strong>{lobby.code}</strong></div>
        <button className="text-button" onClick={() => void onRefresh()} type="button">Refresh</button>
      </header>
      <section className="lobby-heading">
        <p className="section-kicker">{lobby.status === "WAITING" ? "Gather around" : `Round ${currentRound?.number ?? "—"}`}</p>
        <h1>{lobby.status === "ENDED" ? "Game summary" : lobby.status === "WAITING" ? "The players" : "The table"}</h1>
        {error && <p className="error-message" role="alert">{error}</p>}
      </section>
      {lobby.status === "WAITING" && (
        <section className="lobby-card">
          <div className="player-list">
            {seats.map((seat, index) => (
              <div className="lobby-player" key={seat.id}>
                <span className="seat-number">{String(index + 1).padStart(2, "0")}</span>
                <strong>{seat.username}{seat.id === lobby.admin_id ? " · Host" : ""}</strong>
                {isHost && <span className="reorder-controls">
                  <button aria-label={`Move ${seat.username} up`} disabled={index === 0} onClick={() => moveSeat(index, -1)} type="button">↑</button>
                  <button aria-label={`Move ${seat.username} down`} disabled={index === seats.length - 1} onClick={() => moveSeat(index, 1)} type="button">↓</button>
                </span>}
              </div>
            ))}
          </div>
          {isHost && (
            <div className="host-settings">
              <label>Share <input min="1" onChange={(event) => setShare(event.target.value)} type="number" value={share} /></label>
              <label>Direction
                <select onChange={(event) => setDirection(event.target.value as "CCW" | "CW")} value={direction}>
                  <option value="CCW">Counter-clockwise</option>
                  <option value="CW">Clockwise</option>
                </select>
              </label>
              <button className="button button-outline" disabled={busy} onClick={() => void onSettings(Math.max(1, Number(share)), direction)} type="button">Save settings</button>
              <button className="button button-outline" disabled={busy} onClick={() => void onSeats(seats.map((seat) => seat.id), dealerId)} type="button">Save seat order</button>
              <label>First dealer
                <select onChange={(event) => setDealerId(Number(event.target.value))} value={dealerId ?? ""}>
                  {seats.map((seat) => <option key={seat.id} value={seat.id}>{seat.username}</option>)}
                </select>
              </label>
              <button className="button button-gold" disabled={busy || lobby.seats.length < 2} onClick={() => void onStart(seats.map((seat) => seat.id), dealerId)} type="button">Start game</button>
            </div>
          )}
          <p className="muted">The host can share this code with up to the whole table.</p>
        </section>
      )}
      {lobby.status === "ACTIVE" && currentRound && (
        <>
          <section className="table-summary">
            <span>Pot <strong>{lobby.pool}</strong></span>
            <span>Dealer <strong>{lobby.seats.find((seat) => seat.id === currentRound.dealer_id)?.username}</strong></span>
            <span>Direction <strong>{lobby.direction}</strong></span>
          </section>
          {isHost && (
            <section className="host-tools">
              <h2>Host tools</h2>
              {currentRound.state === "VOTING" && (
                <div className="inline-form">
                  <select onChange={(event) => setWinner(event.target.value)} value={winner}>
                    <option value="BANKER">Banker</option>
                    <option value="PLAYER">Player</option>
                  </select>
                  {winner === "PLAYER" && (
                    <select onChange={(event) => setCandidate(event.target.value)} value={candidate}>
                      <option value="">Choose winner</option>
                      {lobby.seats.map((seat) => <option key={seat.id} value={seat.id}>{seat.username}</option>)}
                    </select>
                  )}
                  <button className="button button-outline" disabled={busy || (winner === "PLAYER" && !candidate)} onClick={() => void onForce(winner as "PLAYER" | "BANKER", candidate ? Number(candidate) : undefined)} type="button">Force result</button>
                </div>
              )}
              {["FIRST_BET", "BETTING", "VOTING"].includes(currentRound.state) && (
                <div className="inline-form">
                  <button className="button button-outline" disabled={busy} onClick={() => void onVoid()} type="button">Void round</button>
                  <button className="button button-outline" disabled={busy || currentRound.bets.some((bet) => bet.amount > 0)} onClick={() => void onSkip()} type="button">Skip (no bets)</button>
                </div>
              )}
            </section>
          )}
        </>
      )}
      {lobby.status === "ENDED" && (
        <section className="lobby-card">
          <h2>Final net totals</h2>
          <div className="player-list">
            {[...lobby.seats].sort((a, b) => b.net_total - a.net_total).map((seat) => (
              <div className="lobby-player" key={seat.id}>
                <strong>{seat.username}</strong>
                <strong className={seat.net_total > 0 ? "positive" : seat.net_total < 0 ? "negative" : ""}>{seat.net_total > 0 ? "+" : ""}{seat.net_total}</strong>
              </div>
            ))}
          </div>
        </section>
      )}
      {isHost && lobby.status !== "ENDED" && (
        <button className="end-game" disabled={busy} onClick={() => void onEnd()} type="button">End game</button>
      )}
    </main>
  );
}
