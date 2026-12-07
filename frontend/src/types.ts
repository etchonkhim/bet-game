export type CandidateType = "PLAYER" | "BANKER";

export interface Auth {
  username: string;
  password: string;
  id: number;
}

export interface Seat {
  id: number;
  username: string;
  seat_index: number;
  net_total: number;
  is_active: boolean;
}

export interface Bet {
  user_id: number;
  username: string;
  amount: number;
  folded: boolean;
}

export interface Vote {
  voter_id: number;
  voter: string;
  candidate_type: CandidateType;
  candidate_user_id: number | null;
  candidate: string;
  cast_by_host: boolean;
}

export interface RoundState {
  id: number;
  number: number;
  dealer_id: number;
  state: "FIRST_BET" | "BETTING" | "VOTING" | "COMPLETED" | "VOIDED" | "SKIPPED";
  turn_order: number[];
  current_turn_index: number;
  result: CandidateType | null;
  host_forced?: boolean;
  winner_id: number | null;
  bets: Bet[];
  votes: Vote[];
}

export interface LogEntry {
  at: string;
  round: number | null;
  kind: string;
  user: string;
  amount?: number;
  message: string;
}

export interface LobbySnapshot {
  id: number;
  code: string;
  admin_id: number;
  share: number;
  direction: "CCW" | "CW";
  status: "WAITING" | "ACTIVE" | "ENDED";
  pool: number;
  seats: Seat[];
  dealer_id: number | null;
  round: RoundState | null;
  round_history: RoundState[];
  log: LogEntry[];
}
