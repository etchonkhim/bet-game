import type { RoundState, Seat } from "../types";

interface RoundResultProps {
  round: RoundState | undefined;
  seats: Seat[];
}

export function RoundResult({ round, seats }: RoundResultProps) {
  if (!round || !["COMPLETED", "VOIDED", "SKIPPED"].includes(round.state)) return null;
  const winner = seats.find((seat) => seat.id === round.winner_id);
  const title =
    round.state === "VOIDED"
      ? "Round voided"
      : round.state === "SKIPPED"
        ? "Round skipped"
        : round.result === "BANKER"
          ? "Banker takes the round"
          : `${winner?.username ?? "Player"} wins the vote`;
  return (
    <aside className="round-result" aria-live="polite">
      <span className="section-kicker">Round {round.number} result</span>
      <strong>{title}</strong>
      <span className="muted">
        {round.state === "COMPLETED" ? "The pot carries forward to the next hand." : "The pot remains with the table."}
      </span>
    </aside>
  );
}
