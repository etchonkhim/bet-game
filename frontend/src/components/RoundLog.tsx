import type { LogEntry } from "../types";

interface RoundLogProps {
  entries: LogEntry[];
}

export function RoundLog({ entries }: RoundLogProps) {
  return (
    <section className="round-log">
      <h2>Round log</h2>
      <div className="log-entries" aria-live="polite">
        {entries.length === 0 ? (
          <p className="muted">Actions at the table will appear here.</p>
        ) : (
          [...entries].reverse().map((entry, index) => (
            <p className={`log-entry log-${entry.kind}`} key={`${entry.at}-${index}`}>
              <span>{entry.round ? `R${entry.round} · ` : ""}</span>
              {entry.message}
            </p>
          ))
        )}
      </div>
    </section>
  );
}
