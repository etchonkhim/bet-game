import type { CandidateType, RoundState, Seat } from "../types";
import { ChipStack } from "./ChipStack";

interface VoteCardsProps {
  seats: Seat[];
  round: RoundState;
  currentUserId: number;
  onVote: (candidateType: CandidateType, candidateUserId?: number) => Promise<void>;
}

export function VoteCards({ seats, round, currentUserId, onVote }: VoteCardsProps) {
  const currentVote = round.votes.find((vote) => vote.voter_id === currentUserId);
  const voters = new Set(round.votes.map((vote) => vote.voter_id)).size;
  const winningBet = (userId: number) =>
    round.bets.find((bet) => bet.user_id === userId)?.amount ?? 0;

  return (
    <section className="vote-panel" aria-label="Vote for the result">
      <div className="vote-banner">
        {round.state === "COMPLETED" ? "The table has reached a result." : "Waiting for unanimous vote"}
      </div>
      <div className="vote-progress" role="progressbar" aria-valuenow={voters} aria-valuemax={seats.length}>
        <span style={{ width: `${seats.length ? (voters / seats.length) * 100 : 0}%` }} />
      </div>
      <p className="muted">{voters} of {seats.length} votes cast</p>
      <div className="vote-cards">
        {seats.map((seat) => {
          const votesFor = round.votes.filter(
            (vote) => vote.candidate_type === "PLAYER" && vote.candidate_user_id === seat.id,
          );
          const selected =
            currentVote?.candidate_type === "PLAYER" &&
            currentVote.candidate_user_id === seat.id;
          return (
            <button
              aria-pressed={selected}
              className={`vote-card ${selected ? "vote-card-selected" : ""}`}
              key={seat.id}
              onClick={() => void onVote("PLAYER", seat.id)}
              type="button"
            >
              <span className="candidate-name">{seat.username}</span>
              <ChipStack amount={winningBet(seat.id)} compact />
              <span className="voters">{votesFor.map((vote) => vote.voter).join(", ") || "No votes"}</span>
            </button>
          );
        })}
        <button
          aria-pressed={currentVote?.candidate_type === "BANKER"}
          className={`vote-card banker-card ${currentVote?.candidate_type === "BANKER" ? "vote-card-selected" : ""}`}
          onClick={() => void onVote("BANKER")}
          type="button"
        >
          <span className="candidate-name">Banker</span>
          <span className="banker-mark">♠</span>
          <span className="voters">
            {round.votes.filter((vote) => vote.candidate_type === "BANKER").map((vote) => vote.voter).join(", ") || "No votes"}
          </span>
        </button>
      </div>
    </section>
  );
}
