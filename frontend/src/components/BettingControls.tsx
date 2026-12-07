import { useState } from "react";

import { clampBet } from "../chips";

interface BettingControlsProps {
  pot: number;
  onBet: (amount: number) => Promise<void>;
  onFold: () => Promise<void>;
}

export function BettingControls({ pot, onBet, onFold }: BettingControlsProps) {
  const [custom, setCustom] = useState("1");
  const [busy, setBusy] = useState(false);

  async function submit(action: () => Promise<void>) {
    setBusy(true);
    try {
      await action();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="bet-controls" aria-label="Betting controls">
      <p className="section-kicker">Your move</p>
      <div className="bet-buttons">
        {[1, 5, 10, 20].map((amount) => (
          <button
            className="button button-chip"
            disabled={busy || amount > pot}
            key={amount}
            onClick={() => void submit(() => onBet(amount))}
            type="button"
          >
            {amount}
          </button>
        ))}
        <button
          className="button button-chip button-bet-all"
          disabled={busy || pot < 1}
          onClick={() => void submit(() => onBet(pot))}
          type="button"
        >
          Bet all
        </button>
      </div>
      <form
        className="custom-bet"
        onSubmit={(event) => {
          event.preventDefault();
          void submit(() => onBet(clampBet(Number(custom), pot)));
        }}
      >
        <label htmlFor="custom-bet">Custom</label>
        <input
          id="custom-bet"
          inputMode="numeric"
          max={pot}
          min={1}
          onChange={(event) => setCustom(event.target.value)}
          type="number"
          value={custom}
        />
        <button className="button button-gold" disabled={busy || pot < 1} type="submit">
          Bet
        </button>
      </form>
      <button className="button button-quiet" disabled={busy} onClick={() => void submit(onFold)} type="button">
        Fold
      </button>
    </section>
  );
}
