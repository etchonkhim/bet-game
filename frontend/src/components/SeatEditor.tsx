import { useState } from "react";

import type { LobbySnapshot } from "../types";

interface SeatEditorProps {
  lobby: LobbySnapshot;
  disabled: boolean;
  onSettings: (share: number, direction: "CCW" | "CW") => Promise<void>;
  onSeats: (userIds: number[], dealerId: number | null) => Promise<void>;
}

export function SeatEditor({ lobby, disabled, onSettings, onSeats }: SeatEditorProps) {
  const [seats, setSeats] = useState(lobby.seats);
  const [dealerId, setDealerId] = useState(lobby.dealer_id);
  const [share, setShare] = useState(String(lobby.share));
  const [direction, setDirection] = useState<"CCW" | "CW">(lobby.direction);

  function move(index: number, step: number) {
    const reordered = [...seats];
    const target = index + step;
    if (target < 0 || target >= reordered.length) return;
    [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
    setSeats(reordered);
  }

  return (
    <section className="host-tools seat-editor">
      <h2>Seats & direction</h2>
      {disabled ? (
        <p className="muted">Seat order and direction can be edited between rounds, before the next first action.</p>
      ) : (
        <>
          <div className="player-list">
            {seats.map((seat, index) => (
              <div className="lobby-player" key={seat.id}>
                <span className="seat-number">{index + 1}</span>
                <strong>{seat.username}</strong>
                <span className="reorder-controls">
                  <button aria-label={`Move ${seat.username} up`} disabled={index === 0} onClick={() => move(index, -1)} type="button">↑</button>
                  <button aria-label={`Move ${seat.username} down`} disabled={index === seats.length - 1} onClick={() => move(index, 1)} type="button">↓</button>
                </span>
              </div>
            ))}
          </div>
          <div className="host-settings">
            <label>First dealer
              <select onChange={(event) => setDealerId(Number(event.target.value))} value={dealerId ?? ""}>
                {seats.map((seat) => <option key={seat.id} value={seat.id}>{seat.username}</option>)}
              </select>
            </label>
            <label>Share
              <input min="1" onChange={(event) => setShare(event.target.value)} type="number" value={share} />
            </label>
            <label>Direction
              <select onChange={(event) => setDirection(event.target.value as "CCW" | "CW")} value={direction}>
                <option value="CCW">Counter-clockwise</option>
                <option value="CW">Clockwise</option>
              </select>
            </label>
            <button className="button button-outline" onClick={() => void onSettings(Math.max(1, Number(share)), direction)} type="button">Save settings</button>
            <button className="button button-gold" onClick={() => void onSeats(seats.map((seat) => seat.id), dealerId)} type="button">Save seats</button>
          </div>
        </>
      )}
    </section>
  );
}
