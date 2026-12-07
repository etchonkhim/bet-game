# Copilot Instructions: Card Game Bet Tracker

Place this file at `.github/copilot-instructions.md` so Copilot loads it for every chat and edit.

## 1. What this project is

A mobile-first web app (installable PWA) that supplements a **physical 5-card betting game**. It replaces real money with a shared digital log. There is **no wallet and no balance**. Players cannot run out of money. The app only tracks:

- the **pot** (also called the pool),
- each round's **bets**,
- the **vote** on who won,
- each player's **net total** (sum of their ledger entries, may be negative).

Cards are dealt and compared in real life. The app never sees cards. Settling up happens outside the app.

## 2. Tech stack

- **Backend:** Python 3.14, Django 5, Django REST Framework, Django Channels (WebSockets), Postgres, Redis (channel layer).
- **Frontend:** React + TypeScript + Vite + Tailwind, as a PWA. Mobile viewport first (360 to 430 px wide).
- **Tests:** pytest + pytest-django (backend), Vitest (frontend).
- **Local dev:** Docker Compose with `web`, `db`, `redis`.
- **Auth:** Django session or token auth with register and login. Username and password.

If a library choice is not specified here, pick the most common, well-supported option and keep dependencies minimal.

## 3. Non-negotiable engineering rules

1. **Money is always an integer.** Never use floats or `Decimal` for amounts. Units are whole numbers (for example pesos).
2. **Ledger is the source of truth.** All money movement is an append-only `LedgerEntry` row. `net_total` on a player is a cached sum, updated in the **same DB transaction** as the ledger write.
3. **Server is the only authority.** Clients send intents (bet, fold, vote). The server validates state, turn, and amount. Never trust client-computed values.
4. **One service layer.** Put all game logic in `game/services.py` (or a `services/` package) as plain functions. Views, consumers, and the admin only call services. No game logic in views, serializers, or consumers.
5. **Transactions and locks.** Every service function that changes state runs inside `transaction.atomic()` and uses `select_for_update()` on the lobby row (and the round row) first.
6. **Idempotency.** `bet`, `fold`, and `vote` accept a client `request_id` (UUID). A repeated `request_id` returns the original result and changes nothing.
7. **State machine is explicit.** Use an enum for states. Any action in the wrong state raises a typed domain error (`InvalidState`, `NotYourTurn`, `InvalidAmount`, `NotAllowed`), which the API maps to HTTP 409 or 400 with a clear message.
8. **After every state change, broadcast** the full lobby snapshot over WebSocket so clients re-render from server state. Clients never compute pot, turn, or max bet themselves.
9. **No timers anywhere.** No auto-fold, no auto-resolve, no timeouts. The game waits for people. The lobby host has manual override tools instead (section 8).
10. **Write tests with the logic.** Every service function gets unit tests in the same change.

## 4. Glossary

| Term | Meaning |
|---|---|
| **Lobby host (admin)** | The user who created the lobby. Edits settings and seat order, starts the game, overrides stuck situations. May or may not be the dealer. |
| **Dealer** | A seat at the table that physically deals the cards. Rotates every round. **Bets last** in the queue. |
| **Banker** | Not a player. A held card in the physical game. In the app it is only a **candidate** on the voting screen. |
| **Share** | The equal amount each player pays into the pot when seeding or reseeding. Set by the lobby host. |
| **Pot / Pool** | The shared money. Carries over between rounds. |
| **Seeding** | Every active player pays one `share` into the pot. |
| **Reseed** | Seeding again because the pot reached 0. |
| **Net total** | A player's cumulative sum of ledger deltas. May be negative. |

## 5. Game rules (authoritative)

### 5.1 Seating, direction, dealer

- A lobby has an ordered **seat list** of active players. The lobby host can reorder it at any time **between rounds** (and during FIRST_BET before anyone acts), to match physical position changes.
- Seats are stored in the order of play for **counter-clockwise** direction. The lobby setting `direction` is `CCW` by default and can be switched to `CW`. `CW` simply iterates the same list in reverse. All "next" logic uses a single helper `next_in_direction(seat)`.
- The **dealer rotates each round** to the next seat in the play direction. The lobby host can also set the dealer manually.
- **Betting queue** for a round: start at the seat next to the dealer (in the play direction), continue around, and **end with the dealer**. Store it as `turn_order` (list of user ids) on the round.

### 5.2 Game start and seeding

1. The lobby host starts the game (needs at least 2 players). The server fixes seat order and the first dealer.
2. **Seeding:** every active player pays one `share` into the pot (ledger reason `seed`, delta `-share` each). Pot becomes `share x active_players`.
3. Round 1 is created in state `FIRST_BET`.

### 5.3 Round states

```
FIRST_BET -> BETTING -> VOTING -> COMPLETED
                           \-> VOIDED   (host override)
FIRST_BET/BETTING -> SKIPPED            (host override; for example everyone folded)
```

- **FIRST_BET:** Only the **first bettor** (first in `turn_order`) sees active bet buttons. Everyone else sees a waiting state. When that player **bets or folds**, the server switches the round to `BETTING` for everyone. Their action counts as the first turn.
- **BETTING:** Players act in `turn_order`, one at a time. Each acts exactly once: **bet** or **fold**. The dealer is last. When the last player has acted, the state becomes `VOTING`.
- **VOTING:** see 5.5.
- A **folded** player stays in the round: they cannot bet again, but they **still vote**.

### 5.4 Betting

- Buttons: **1, 5, 10, 15, 20, custom**, and **Fold**.
- **Max bet = current pot**, where the pot already includes bets placed earlier in this round. This is the only cap. There is no balance check.
- Min bet = 1. Amount is a positive integer.
- Because of the queue, the dealer (last) can bet at most `pot + all bets this round`.
- Placing a bet: pot increases by the amount, ledger entry reason `bet`, delta `-amount`.

### 5.5 Voting

- Every **active player in the round** casts exactly one vote, including folded players, the dealer, and **self-votes**.
- Candidates: every active player, plus the **Banker**.
- Votes can be changed freely until the result is locked.
- The result is valid **only when all votes are unanimous**. The moment every voter has voted and all votes match, lock the result.
- The UI shows **who voted for whom** in real time.
- **No automatic winner.** Even if only one player bet and everyone else folded, the round still goes to a vote. Everyone may vote the Banker.
- If the vote is not unanimous, nothing happens. The group discusses and changes votes. The lobby host may force a result or void the round (section 8).

### 5.6 Payout

Let `B` be the winner's bet and `P` the pot after all bets.

- **Player wins:** the winner receives `2 x B` from the pot (their own bet back plus an equal amount). Ledger: `win_return +B` and `win_payout +B`. All other players' bets **stay in the pot**. Pot becomes `P - 2B`.
  - The cap guarantees coverage: at the time of their bet, `B <= pot_before`, so `P >= 2B` always holds.
  - A winner who **folded** has no bet. The vote result cannot be a player who folded. Reject a vote for a folded player? **No: allow the vote** (physical-game disputes are the group's business), but the payout for a winner with no bet is `0`.
- **Banker wins:** nobody is paid. All bets stay in the pot, which carries over.
- **Empty pot -> reseed:** if the pot is `0` after payout, **everyone reseeds**: every active player pays one `share` (reason `reseed`, delta `-share`). Then the next round starts.
- Then the dealer rotates and a new round is created in `FIRST_BET`.

Worked example. Pot is 100. Player 1 bets 20 (pot 120). Player 2 bets 120 (pot 240).
- Player 1 wins: gets 40. Pot becomes 200. Player 1 net for the round is +20.
- Player 2 wins: gets 240. Pot becomes 0, so everyone reseeds. Player 2 net for the round is +120.
- Banker wins: pot stays 240.

### 5.7 Joining mid-game

A player may join **only if** the current round is in `FIRST_BET` with **no action taken yet** AND the pot equals exactly `share x active_players` (the fresh-seed amount, which is true right after a seed or reseed). The joiner:
- pays one `share` into the pot (ledger reason `seed`),
- is inserted into the seat list (the lobby host picks the seat, default last),
- causes `turn_order` to be recomputed (safe, since nobody has acted).

Any other time, reject the join with a clear message.

## 6. Data model

```
User(id, username, password_hash)

Lobby(id, code[6 chars, unique], admin, share:int, direction[CCW|CW], status[WAITING|ACTIVE|ENDED], pool:int)
LobbyPlayer(lobby, user, seat_index:int, net_total:int, is_active:bool)
Round(id, lobby, number, dealer, state, turn_order:JSON[list of user ids],
      current_turn_index:int, result[PLAYER|BANKER|null], winner:user|null, started_at, ended_at)
Bet(round, user, amount:int, folded:bool, request_id:UUID, created_at)   # one row per player per round
Vote(round, voter, candidate_type[PLAYER|BANKER], candidate_user:null|user, cast_by_host:bool, request_id, updated_at)
LedgerEntry(id, lobby, user, round:null, delta:int, reason, created_at)
  reason in: seed, reseed, bet, win_return, win_payout, void_refund
```

Constraints: unique `(round, user)` on `Bet` and on `Vote`; unique `request_id` per action table; `Lobby.pool >= 0`.

## 7. API (REST, all authenticated unless noted)

- `POST /api/auth/register`, `POST /api/auth/login` (public), `POST /api/auth/logout`
- `POST /api/lobbies` create (caller becomes admin)
- `POST /api/lobbies/{code}/join`
- `GET /api/lobbies/{id}/state` full snapshot (used on connect and reconnect)
- `PATCH /api/lobbies/{id}/settings` (admin): `share`, `direction`
- `PATCH /api/lobbies/{id}/seats` (admin): ordered list of user ids and optional `dealer_id`
- `POST /api/lobbies/{id}/start` (admin)
- `POST /api/rounds/{id}/bet` `{amount, request_id, on_behalf_of?}`
- `POST /api/rounds/{id}/fold` `{request_id, on_behalf_of?}`
- `POST /api/rounds/{id}/vote` `{candidate_type, candidate_user_id?, request_id, on_behalf_of?}`
- `POST /api/rounds/{id}/force-result` (admin) `{candidate_type, candidate_user_id?}`
- `POST /api/rounds/{id}/void` (admin): refund all bets in this round (reason `void_refund`)
- `POST /api/rounds/{id}/skip` (admin): for rounds with no bets
- `POST /api/lobbies/{id}/end` (admin)

`on_behalf_of` is honored **only for the lobby admin**. Record `cast_by_host = true` and show it in the log.

### WebSocket: `ws/lobby/{id}/`

Server to client events (every event carries the full snapshot: pool, seats with net totals, dealer, direction, round state, `turn_order`, `current_turn_index`, bets, votes):

`lobby_updated`, `seats_updated`, `game_started`, `first_bet_turn`, `betting_started`, `turn_changed`, `bet_placed`, `player_folded`, `voting_started`, `vote_changed`, `votes_unanimous`, `payout_done`, `reseed_done`, `round_voided`, `round_skipped`, `host_override`, `player_joined`, `game_ended`.

Clients only send actions through REST. The socket is receive-only (simplifies auth and idempotency).

## 8. Lobby host override tools (replace all timeouts)

- **Act on behalf of a player:** bet, fold, or vote for someone disconnected or away. Always flagged in the round log (for example "host voted for Ana").
- **Force result:** pick the result when votes will not become unanimous.
- **Void round:** refund every bet of the round and start a fresh round with the same dealer.
- **Skip round:** if everyone folded (no bets), skip it. The pot carries over and the dealer rotates.
- **Edit seats and direction:** as in 5.1.

## 9. Frontend

Screens:
1. Login / Register
2. Home: create lobby, join with code
3. Lobby room: players, settings, start (admin only), seat editor with drag-to-reorder and a direction toggle (admin only)
4. **Table view** (used for FIRST_BET, BETTING, VOTING): seats around the screen, pot in the center
5. Round result: payouts and updated net totals
6. Game summary: final net totals

UI requirements:
- **Bet amounts shown as chips.** Each seat shows a chip stack for its current bet plus the number. Break custom amounts into chips of 20, 10, 5, 1 (largest first). The pot in the center is a larger stack with a total label. Folded seats are dimmed with a "Folded" tag.
- **Scoreboard** always visible: each player's net total, green for positive, red for negative.
- **Betting controls** only for the player whose turn it is. Buttons 1, 5, 10, 15, 20, custom, Fold. Disable any button greater than the current pot. Custom input is clamped to `1..pot`.
- In FIRST_BET, only the first bettor sees controls. Others see "Waiting for <name>".
- **Voting screen:** one card per candidate (each player with their bet chips, plus a Banker card). Under each card, small chips for the voters currently voting for it. A progress bar of votes cast. A banner "Waiting for unanimous vote" until it locks.
- **Round log:** scrollable history of bets, folds, votes, payouts, and host overrides.
- Optional polish: chip-slide animations to the pot or winner, haptic "your turn".
- Reconnect: on socket open, call `GET /state` and render. Never rely on missed events.

## 10. Tests (must exist)

- **Payout:** player wins (small bet), player wins (bet equals whole pot, so pot hits 0 and reseed triggers), banker wins, voided round refund, skipped round.
- **Betting:** bet above pot rejected; dealer's max includes earlier bets this round; wrong-turn rejected; duplicate `request_id` ignored; fold then vote works.
- **Voting:** unanimity locks; not unanimous does not lock; vote change; self-vote; vote for Banker after a player bet.
- **Queue:** CCW and CW, dealer last, seat reorder before FIRST_BET action, dealer rotation across rounds.
- **Join rule:** allowed only in FIRST_BET with no action and pot equal to `share x players`; rejected otherwise.
- **Invariant (property test):** after every service call, `sum(net_total of all players) + pool == 0`.
- **Concurrency:** two simultaneous bets for the same turn: exactly one succeeds.

## 11. Build order (do one phase at a time, tests first)

1. **Scaffold:** Docker Compose, Django project, apps `accounts` and `game`, auth endpoints, pytest config.
2. **Models and ledger:** models from section 6 plus migrations and the ledger and `net_total` helper with the invariant test.
3. **Lobby services:** create, join, settings, seats, direction, start with seeding.
4. **Round services:** create round, turn order, first-bet gate, bet, fold, advance to VOTING.
5. **Voting and payout services:** vote, unanimity lock, payout, reseed, dealer rotation, next round.
6. **Host overrides:** on-behalf actions, force, void, skip, mid-game join.
7. **Channels:** consumer, snapshot serializer, broadcast after every service call.
8. **Frontend shell:** auth, home, lobby room, socket hook with `GET /state` bootstrap.
9. **Table, betting, voting UIs** with chip components and the scoreboard.
10. **Polish:** round log, animations, PWA manifest and offline shell, error toasts.

## 12. Style

- Python: type hints everywhere, `ruff` and `black` defaults, small pure functions, docstrings that state the rule being enforced.
- TypeScript: strict mode, no `any`, function components with hooks, one component per file.
- Commit in small steps. Never edit migrations that have been applied.
- When a rule here conflicts with a convenient shortcut, follow this file.
- When something is ambiguous, leave a `TODO(rule?)` comment and ask rather than guessing a game rule.
