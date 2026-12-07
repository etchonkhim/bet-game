import { useState } from "react";

import type { Auth, CandidateType, LobbySnapshot } from "../types";
import { BettingControls } from "./BettingControls";
import { ChipStack } from "./ChipStack";
import { RoundLog } from "./RoundLog";
import { RoundResult } from "./RoundResult";
import { Scoreboard } from "./Scoreboard";
import { VoteCards } from "./VoteCards";

interface TableViewProps {
  lobby: LobbySnapshot;
  auth: Auth;
  onBet: (amount: number, onBehalfOf?: number) => Promise<void>;
  onFold: (onBehalfOf?: number) => Promise<void>;
  onVote: (candidateType: CandidateType, candidateUserId?: number, onBehalfOf?: number) => Promise<void>;
}

export function TableView({ lobby, auth, onBet, onFold, onVote }: TableViewProps) {
  const [actingFor, setActingFor] = useState(String(auth.id));
  const round = lobby.round;
  const bets = round?.bets ?? [];
  const isHost = auth.id === lobby.admin_id;
  const targetId = isHost ? Number(actingFor) : auth.id;
  const myTurn =
    round !== null &&
    (round.state === "FIRST_BET" || round.state === "BETTING") &&
    round.turn_order[round.current_turn_index] === targetId;
  const canActForPlayer = myTurn && (targetId === auth.id || isHost);
  const firstBettorId = round?.turn_order[0];
  const waitingFor = lobby.seats.find((seat) => seat.id === firstBettorId)?.username;
  const isBettingState =
    round !== null && (round.state === "FIRST_BET" || round.state === "BETTING");
  const currentBettorId = isBettingState
    ? round.turn_order[round.current_turn_index]
    : undefined;
  const currentBettor = lobby.seats.find(
    (seat) => seat.id === currentBettorId && seat.is_active,
  );

  return (
    <main className="table-layout">
      <Scoreboard seats={lobby.seats} />
      <RoundResult round={lobby.round_history[0]} seats={lobby.seats} />
      {currentBettor && (
        <p className="turn-indicator" role="status">
          It's {currentBettor.username}'s turn to bet
        </p>
      )}
      <section className="felt-table">
        <div className="table-heading">
          <span>ROUND {round?.number ?? "—"}</span>
          <span>{round?.state?.replace("_", " ") ?? "WAITING"}</span>
        </div>
        <div className="seats-around">
          {lobby.seats.map((seat) => {
            const bet = bets.find((item) => item.user_id === seat.id);
            const isCurrentBettor = seat.id === currentBettorId;
            return (
              <article
                className={`player-seat ${bet?.folded ? "seat-folded" : ""} ${round?.dealer_id === seat.id ? "seat-dealer" : ""} ${isCurrentBettor ? "seat-current-turn" : ""}`}
                key={seat.id}
              >
                <span>{seat.username}</span>
                {round?.dealer_id === seat.id && <small>Dealer</small>}
                {isCurrentBettor && <small className="turn-label">Up to bet</small>}
                {bet?.folded ? <small>Folded</small> : bet && <ChipStack amount={bet.amount} compact />}
              </article>
            );
          })}
        </div>
        <div className="pot-display">
          <span>THE POT</span>
          <ChipStack amount={lobby.pool} />
        </div>
      </section>
      {round?.state === "VOTING" ? (
        <>
          {isHost && <label className="acting-for">Host voting for
            <select onChange={(event) => setActingFor(event.target.value)} value={actingFor}>
              {lobby.seats.filter((seat) => seat.is_active).map((seat) => <option key={seat.id} value={seat.id}>{seat.username}</option>)}
            </select>
          </label>}
          <VoteCards
            seats={lobby.seats}
            round={round}
            currentUserId={targetId}
            onVote={(candidateType, candidateId) =>
              onVote(candidateType, candidateId, isHost && targetId !== auth.id ? targetId : undefined)
            }
          />
        </>
      ) : round && (round.state === "FIRST_BET" || round.state === "BETTING") ? (
        <>
          {isHost && <label className="acting-for">Host acting for
            <select onChange={(event) => setActingFor(event.target.value)} value={actingFor}>
              {lobby.seats.filter((seat) => seat.is_active).map((seat) => <option key={seat.id} value={seat.id}>{seat.username}</option>)}
            </select>
          </label>}
          {canActForPlayer ? (
            <BettingControls
              pot={lobby.pool}
              onBet={(amount) => onBet(amount, isHost && targetId !== auth.id ? targetId : undefined)}
              onFold={() => onFold(isHost && targetId !== auth.id ? targetId : undefined)}
            />
          ) : (
            <p className="waiting-message">
              {round.state === "FIRST_BET" ? `Waiting for ${waitingFor ?? "the first bettor"}` : "Waiting for your turn"}
            </p>
          )}
        </>
      ) : (
        <p className="waiting-message">
          {round?.state === "FIRST_BET" ? `Waiting for ${waitingFor ?? "the first bettor"}` : "Waiting for your turn"}
        </p>
      )}
      <RoundLog entries={lobby.log} />
    </main>
  );
}
