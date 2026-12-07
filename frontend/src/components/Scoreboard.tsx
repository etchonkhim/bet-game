import type { Seat } from "../types";

interface ScoreboardProps {
  seats: Seat[];
}

export function Scoreboard({ seats }: ScoreboardProps) {
  return (
    <section className="scoreboard" aria-label="Scoreboard">
      {seats.map((seat) => (
        <div className="score-row" key={seat.id}>
          <span>{seat.username}</span>
          <strong className={seat.net_total > 0 ? "positive" : seat.net_total < 0 ? "negative" : ""}>
            {seat.net_total > 0 ? "+" : ""}
            {seat.net_total}
          </strong>
        </div>
      ))}
    </section>
  );
}
