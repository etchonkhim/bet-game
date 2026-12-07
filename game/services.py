"""Transactional game rules; all balance changes are recorded in the ledger."""

from __future__ import annotations

import secrets
import string
from collections.abc import Sequence
from uuid import UUID

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Bet, LedgerEntry, Lobby, LobbyPlayer, Round, Vote, VoteRequest

class GameError(Exception):
    """Base class for expected, user-facing game rule violations."""


class InvalidState(GameError):
    """The requested action is not valid in the current state."""


class NotYourTurn(GameError):
    """The player is not the player currently allowed to act."""


class InvalidAmount(GameError):
    """The requested bet is not a positive integer within the current pot."""


class NotAllowed(GameError):
    """The caller is not allowed to perform the requested action."""


def next_in_direction(
    seat: LobbyPlayer, seats: Sequence[LobbyPlayer], direction: str
) -> LobbyPlayer:
    """Return the next seat in the configured play direction."""
    ordered = list(seats)
    if not ordered or seat not in ordered:
        raise NotAllowed("Seat is not active in this lobby.")
    index = ordered.index(seat)
    step = 1 if direction == Lobby.Direction.CCW else -1
    return ordered[(index + step) % len(ordered)]


def _ordered_seats(lobby: Lobby) -> list[LobbyPlayer]:
    seats = list(
        LobbyPlayer.objects.select_for_update()
        .filter(lobby=lobby, is_active=True)
        .select_related("user")
        .order_by("seat_index")
    )
    return seats


def _turn_order(lobby: Lobby, dealer: LobbyPlayer) -> list[int]:
    seats = _ordered_seats(lobby)
    if len(seats) < 2:
        raise NotAllowed("A game requires at least two active players.")
    ordered = []
    current = dealer
    while len(ordered) < len(seats) - 1:
        current = next_in_direction(current, seats, lobby.direction)
        ordered.append(current.user_id)
    ordered.append(dealer.user_id)
    return ordered


def _emit(lobby_id: int, event_type: str) -> None:
    """Broadcast a full snapshot only after the state change commits."""
    def broadcast() -> None:
        from .snapshots import lobby_snapshot

        layer = get_channel_layer()
        if layer is not None:
            async_to_sync(layer.group_send)(
                f"lobby_{lobby_id}",
                {
                    "type": "lobby.snapshot",
                    "event_type": event_type,
                    "snapshot": lobby_snapshot(lobby_id),
                },
            )

    transaction.on_commit(broadcast)


def _record(
    lobby: Lobby,
    user: User,
    round_obj: Round | None,
    delta: int,
    reason: str,
) -> None:
    """Append one money movement and update its cached total atomically."""
    LedgerEntry.objects.create(
        lobby=lobby, user=user, round=round_obj, delta=delta, reason=reason
    )
    LobbyPlayer.objects.filter(lobby=lobby, user=user).update(
        net_total=F("net_total") + delta
    )


def _make_round(lobby: Lobby, number: int, dealer: LobbyPlayer) -> Round:
    return Round.objects.create(
        lobby=lobby,
        number=number,
        dealer=dealer.user,
        state=Round.State.FIRST_BET,
        turn_order=_turn_order(lobby, dealer),
    )


def _locked_round(round_id: int) -> tuple[Lobby, Round]:
    """Lock a round's lobby first, then its round, in a consistent order."""
    lobby_id = Round.objects.only("lobby_id").get(pk=round_id).lobby_id
    lobby = Lobby.objects.select_for_update().get(pk=lobby_id)
    round_obj = Round.objects.select_for_update().select_related("dealer").get(
        pk=round_id
    )
    return lobby, round_obj


def _is_admin(lobby: Lobby, actor: User) -> bool:
    return lobby.admin_id == actor.id


def _require_admin(lobby: Lobby, actor: User) -> None:
    if not _is_admin(lobby, actor):
        raise NotAllowed("Only the lobby host can do this.")


def _require_active_game(lobby: Lobby) -> None:
    if lobby.status != Lobby.Status.ACTIVE:
        raise InvalidState("This game is not active.")


def _new_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        if not Lobby.objects.filter(code=code).exists():
            return code


@transaction.atomic
def create_lobby(actor: User, share: int = 10) -> Lobby:
    """Create a waiting lobby and seat its host."""
    if isinstance(share, bool) or not isinstance(share, int) or share < 1:
        raise InvalidAmount("Share must be a positive whole number.")
    lobby = Lobby.objects.create(code=_new_code(), admin=actor, share=share)
    LobbyPlayer.objects.create(lobby=lobby, user=actor, seat_index=0)
    _emit(lobby.id, "lobby_updated")
    return lobby


@transaction.atomic
def join_lobby(actor: User, code: str, seat_index: int | None = None) -> Lobby:
    """Join a waiting lobby, or a fresh FIRST_BET round before anyone acts."""
    lobby = Lobby.objects.select_for_update().get(code=code.upper())
    existing = LobbyPlayer.objects.filter(lobby=lobby, user=actor).first()
    if existing is not None and existing.is_active:
        return lobby
    seats = list(
        LobbyPlayer.objects.select_for_update()
        .filter(lobby=lobby, is_active=True)
        .order_by("seat_index")
    )
    if lobby.status == Lobby.Status.ACTIVE:
        round_obj = (
            Round.objects.select_for_update()
            .filter(lobby=lobby)
            .order_by("-number")
            .first()
        )
        if (
            round_obj is None
            or round_obj.state != Round.State.FIRST_BET
            or round_obj.bets.exists()
            or lobby.pool != lobby.share * len(seats)
        ):
            raise InvalidState(
                "Joining mid-game is only allowed before the first action of a freshly seeded round."
            )
    elif lobby.status != Lobby.Status.WAITING:
        raise InvalidState("This lobby is no longer accepting players.")

    insertion = len(seats) if seat_index is None else seat_index
    if isinstance(insertion, bool) or not isinstance(insertion, int):
        raise NotAllowed("Seat position must be a whole number.")
    if insertion < 0 or insertion > len(seats):
        raise NotAllowed("Seat position is outside the current seat list.")
    for seat in sorted(seats, key=lambda item: item.seat_index, reverse=True):
        if seat.seat_index >= insertion:
            seat.seat_index += 1
            seat.save(update_fields=["seat_index"])
    player, _ = LobbyPlayer.objects.update_or_create(
        lobby=lobby,
        user=actor,
        defaults={"seat_index": insertion, "is_active": True},
    )
    if lobby.status == Lobby.Status.ACTIVE:
        lobby.pool += lobby.share
        _record(lobby, actor, round_obj, -lobby.share, LedgerEntry.Reason.SEED)
        lobby.save(update_fields=["pool"])
        dealer = LobbyPlayer.objects.get(lobby=lobby, user=round_obj.dealer)
        round_obj.turn_order = _turn_order(lobby, dealer)
        round_obj.save(update_fields=["turn_order"])
    _emit(lobby.id, "player_joined")
    return lobby


@transaction.atomic
def update_settings(
    lobby_id: int, actor: User, share: int | None = None, direction: str | None = None
) -> Lobby:
    """Update lobby settings only before a game starts or between rounds."""
    lobby = Lobby.objects.select_for_update().get(pk=lobby_id)
    _require_admin(lobby, actor)
    if lobby.status == Lobby.Status.ENDED:
        raise InvalidState("This game has ended.")
    current_round = (
        Round.objects.select_for_update().filter(lobby=lobby).order_by("-number").first()
    )
    if current_round and current_round.state not in (
        Round.State.FIRST_BET,
        Round.State.COMPLETED,
        Round.State.VOIDED,
        Round.State.SKIPPED,
    ):
        raise InvalidState("Settings can only change between rounds.")
    if current_round and current_round.state == Round.State.FIRST_BET and current_round.bets.exists():
        raise InvalidState("Settings cannot change after the first action.")
    if share is not None:
        if isinstance(share, bool) or not isinstance(share, int) or share < 1:
            raise InvalidAmount("Share must be a positive whole number.")
        if lobby.status == Lobby.Status.ACTIVE and lobby.pool != lobby.share * LobbyPlayer.objects.filter(
            lobby=lobby, is_active=True
        ).count():
            raise InvalidState("Share cannot change after the pot has changed.")
        lobby.share = share
    if direction is not None:
        if direction not in Lobby.Direction.values:
            raise NotAllowed("Direction must be CCW or CW.")
        lobby.direction = direction
        if current_round and current_round.state == Round.State.FIRST_BET:
            dealer = LobbyPlayer.objects.get(lobby=lobby, user=current_round.dealer)
            current_round.turn_order = _turn_order(lobby, dealer)
            current_round.save(update_fields=["turn_order"])
    lobby.save(update_fields=["share", "direction"])
    _emit(lobby.id, "lobby_updated")
    return lobby


@transaction.atomic
def update_seats(
    lobby_id: int,
    actor: User,
    user_ids: Sequence[int],
    dealer_id: int | None = None,
) -> Lobby:
    """Reorder all active seats before the first action or between rounds."""
    lobby = Lobby.objects.select_for_update().get(pk=lobby_id)
    _require_admin(lobby, actor)
    if lobby.status == Lobby.Status.ENDED:
        raise InvalidState("This game has ended.")
    round_obj = Round.objects.select_for_update().filter(lobby=lobby).order_by("-number").first()
    if round_obj and round_obj.state not in (
        Round.State.FIRST_BET,
        Round.State.COMPLETED,
        Round.State.VOIDED,
        Round.State.SKIPPED,
    ):
        raise InvalidState("Seats can only change between rounds.")
    if round_obj and round_obj.state == Round.State.FIRST_BET and round_obj.bets.exists():
        raise InvalidState("Seats cannot change after the first action.")
    seats = list(LobbyPlayer.objects.select_for_update().filter(lobby=lobby, is_active=True))
    expected = {player.user_id for player in seats}
    if len(user_ids) != len(expected) or set(user_ids) != expected:
        raise NotAllowed("Seat order must contain every active player exactly once.")
    for index, user_id in enumerate(user_ids):
        LobbyPlayer.objects.filter(lobby=lobby, user_id=user_id).update(seat_index=index)
    if dealer_id is not None:
        if dealer_id not in expected:
            raise NotAllowed("Dealer must be an active player.")
        if round_obj and round_obj.state == Round.State.FIRST_BET:
            round_obj.dealer_id = dealer_id
            round_obj.save(update_fields=["dealer"])
    if round_obj and round_obj.state == Round.State.FIRST_BET:
        dealer = LobbyPlayer.objects.get(lobby=lobby, user_id=round_obj.dealer_id)
        round_obj.turn_order = _turn_order(lobby, dealer)
        round_obj.save(update_fields=["turn_order"])
    _emit(lobby.id, "seats_updated")
    return lobby


@transaction.atomic
def start_game(
    lobby_id: int, actor: User, dealer_id: int | None = None
) -> Round:
    """Seed each active player and create the first FIRST_BET round."""
    lobby = Lobby.objects.select_for_update().get(pk=lobby_id)
    _require_admin(lobby, actor)
    if lobby.status != Lobby.Status.WAITING:
        raise InvalidState("This lobby has already started.")
    seats = _ordered_seats(lobby)
    if len(seats) < 2:
        raise NotAllowed("At least two players are required to start.")
    dealer = next((seat for seat in seats if seat.user_id == dealer_id), None)
    if dealer_id is not None and dealer is None:
        raise NotAllowed("Dealer must be an active player.")
    dealer = dealer or seats[0]
    for seat in seats:
        _record(lobby, seat.user, None, -lobby.share, LedgerEntry.Reason.SEED)
    lobby.pool = lobby.share * len(seats)
    lobby.status = Lobby.Status.ACTIVE
    lobby.save(update_fields=["pool", "status"])
    round_obj = _make_round(lobby, 1, dealer)
    _emit(lobby.id, "game_started")
    return round_obj


def _validate_target(
    lobby: Lobby, round_obj: Round, actor: User, on_behalf_of: int | None
) -> tuple[User, bool]:
    """Resolve an optional host-controlled action target."""
    _require_active_game(lobby)
    if on_behalf_of is None:
        target = actor
        by_host = False
    else:
        _require_admin(lobby, actor)
        target = User.objects.get(pk=on_behalf_of)
        by_host = target.id != actor.id
    if target.id not in round_obj.turn_order:
        raise NotAllowed("Player is not active in this round.")
    return target, by_host


def _existing_bet(request_id: UUID, round_id: int) -> Bet | None:
    existing = Bet.objects.filter(request_id=request_id).first()
    if existing is not None and existing.round_id != round_id:
        raise NotAllowed("request_id has already been used in another round.")
    return existing


@transaction.atomic
def place_bet(
    round_id: int,
    actor: User,
    amount: int,
    request_id: UUID,
    on_behalf_of: int | None = None,
) -> Bet:
    """Place one positive integer bet, capped by the current pot."""
    lobby, round_obj = _locked_round(round_id)
    existing = _existing_bet(request_id, round_id)
    if existing:
        return existing
    target, by_host = _validate_target(lobby, round_obj, actor, on_behalf_of)
    if round_obj.state not in (Round.State.FIRST_BET, Round.State.BETTING):
        raise InvalidState("Betting is not open.")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise InvalidAmount("Bet must be a positive whole number.")
    if round_obj.current_turn_index >= len(round_obj.turn_order):
        raise InvalidState("There are no remaining betting turns.")
    if round_obj.turn_order[round_obj.current_turn_index] != target.id:
        raise NotYourTurn("It is not this player's turn.")
    if amount > lobby.pool:
        raise InvalidAmount(f"Bet cannot exceed the current pot of {lobby.pool}.")
    bet = Bet.objects.create(
        round=round_obj,
        user=target,
        amount=amount,
        cast_by_host=by_host,
        request_id=request_id,
    )
    lobby.pool += amount
    lobby.save(update_fields=["pool"])
    _record(lobby, target, round_obj, -amount, LedgerEntry.Reason.BET)
    _advance_after_action(lobby, round_obj)
    _emit(lobby.id, "bet_placed")
    return bet


@transaction.atomic
def fold(
    round_id: int,
    actor: User,
    request_id: UUID,
    on_behalf_of: int | None = None,
) -> Bet:
    """Record a fold as the player's one betting action."""
    lobby, round_obj = _locked_round(round_id)
    existing = _existing_bet(request_id, round_id)
    if existing:
        return existing
    target, by_host = _validate_target(lobby, round_obj, actor, on_behalf_of)
    if round_obj.state not in (Round.State.FIRST_BET, Round.State.BETTING):
        raise InvalidState("Folding is not open.")
    if round_obj.current_turn_index >= len(round_obj.turn_order) or (
        round_obj.turn_order[round_obj.current_turn_index] != target.id
    ):
        raise NotYourTurn("It is not this player's turn.")
    bet = Bet.objects.create(
        round=round_obj,
        user=target,
        amount=0,
        folded=True,
        cast_by_host=by_host,
        request_id=request_id,
    )
    _advance_after_action(lobby, round_obj)
    _emit(lobby.id, "player_folded")
    return bet


def _advance_after_action(lobby: Lobby, round_obj: Round) -> None:
    round_obj.current_turn_index += 1
    if round_obj.state == Round.State.FIRST_BET:
        round_obj.state = Round.State.BETTING
    if round_obj.current_turn_index >= len(round_obj.turn_order):
        round_obj.state = Round.State.VOTING
    round_obj.save(update_fields=["current_turn_index", "state"])


def _settle(
    lobby: Lobby,
    round_obj: Round,
    candidate_type: str,
    candidate_user: User | None,
    event_type: str,
    host_forced: bool = False,
) -> None:
    """Settle a unanimous or host-forced result and open the next round."""
    round_obj.result = candidate_type
    round_obj.winner = candidate_user
    round_obj.host_forced = host_forced
    round_obj.state = Round.State.COMPLETED
    round_obj.ended_at = timezone.now()
    round_obj.save(
        update_fields=["result", "winner", "host_forced", "state", "ended_at"]
    )
    if candidate_type == Vote.CandidateType.PLAYER and candidate_user is not None:
        winning_bet = Bet.objects.filter(round=round_obj, user=candidate_user).first()
        amount = winning_bet.amount if winning_bet and not winning_bet.folded else 0
        if amount:
            if lobby.pool < 2 * amount:
                raise InvalidState("Pot invariant violated: payout is not covered.")
            _record(lobby, candidate_user, round_obj, amount, LedgerEntry.Reason.WIN_RETURN)
            _record(lobby, candidate_user, round_obj, amount, LedgerEntry.Reason.WIN_PAYOUT)
            lobby.pool -= 2 * amount
            lobby.save(update_fields=["pool"])
    active_players = list(
        LobbyPlayer.objects.select_for_update().filter(lobby=lobby, is_active=True)
    )
    if lobby.pool == 0:
        for player in active_players:
            _record(lobby, player.user, None, -lobby.share, LedgerEntry.Reason.RESEED)
        lobby.pool = lobby.share * len(active_players)
        lobby.save(update_fields=["pool"])
    dealer = LobbyPlayer.objects.get(lobby=lobby, user=round_obj.dealer)
    next_dealer = next_in_direction(dealer, active_players, lobby.direction)
    _make_round(lobby, round_obj.number + 1, next_dealer)
    _emit(lobby.id, event_type)


@transaction.atomic
def cast_vote(
    round_id: int,
    actor: User,
    candidate_type: str,
    candidate_user_id: int | None,
    request_id: UUID,
    on_behalf_of: int | None = None,
) -> Vote:
    """Accept vote changes until all active voters unanimously agree."""
    lobby, round_obj = _locked_round(round_id)
    existing_request = (
        VoteRequest.objects.select_related("vote")
        .filter(request_id=request_id)
        .first()
    )
    if existing_request is not None:
        if existing_request.vote.round_id != round_id:
            raise NotAllowed("request_id has already been used in another round.")
        return existing_request.vote
    existing_vote = Vote.objects.filter(request_id=request_id).first()
    if existing_vote is not None:
        if existing_vote.round_id != round_id:
            raise NotAllowed("request_id has already been used in another round.")
        return existing_vote
    if round_obj.state != Round.State.VOTING:
        raise InvalidState("Voting is not open.")
    voter, by_host = _validate_target(lobby, round_obj, actor, on_behalf_of)
    if candidate_type == Vote.CandidateType.BANKER:
        if candidate_user_id is not None:
            raise NotAllowed("Banker votes cannot include a player id.")
        candidate = None
    elif candidate_type == Vote.CandidateType.PLAYER:
        try:
            candidate = User.objects.get(pk=candidate_user_id)
        except User.DoesNotExist as exc:
            raise NotAllowed("Choose an active player as the candidate.") from exc
        if not LobbyPlayer.objects.filter(
            lobby=lobby, user=candidate, is_active=True
        ).exists():
            raise NotAllowed("Choose an active player as the candidate.")
    else:
        raise NotAllowed("Candidate type must be PLAYER or BANKER.")
    vote, created = Vote.objects.get_or_create(
        round=round_obj,
        voter=voter,
        defaults={
            "candidate_type": candidate_type,
            "candidate_user": candidate,
            "cast_by_host": by_host,
            "request_id": request_id,
        },
    )
    if not created:
        vote.candidate_type = candidate_type
        vote.candidate_user = candidate
        vote.cast_by_host = by_host
        vote.request_id = request_id
        vote.save(
            update_fields=[
                "candidate_type",
                "candidate_user",
                "cast_by_host",
                "request_id",
                "updated_at",
            ]
        )
    VoteRequest.objects.create(vote=vote, request_id=request_id)
    votes = list(Vote.objects.filter(round=round_obj).order_by("voter_id"))
    if len(votes) == len(round_obj.turn_order) and len(
        {(item.candidate_type, item.candidate_user_id) for item in votes}
    ) == 1:
        _settle(
            lobby,
            round_obj,
            vote.candidate_type,
            vote.candidate_user,
            "votes_unanimous",
        )
    else:
        _emit(lobby.id, "vote_changed")
    return vote


@transaction.atomic
def force_result(
    round_id: int,
    actor: User,
    candidate_type: str,
    candidate_user_id: int | None = None,
) -> Round:
    """Let the host resolve a disputed vote without changing submitted votes."""
    lobby, round_obj = _locked_round(round_id)
    _require_admin(lobby, actor)
    _require_active_game(lobby)
    if round_obj.state != Round.State.VOTING:
        raise InvalidState("A result can only be forced during voting.")
    candidate = _resolve_result_candidate(lobby, candidate_type, candidate_user_id)
    _settle(
        lobby,
        round_obj,
        candidate_type,
        candidate,
        "host_override",
        host_forced=True,
    )
    return round_obj


def _resolve_result_candidate(
    lobby: Lobby, candidate_type: str, candidate_user_id: int | None
) -> User | None:
    if candidate_type == Vote.CandidateType.BANKER and candidate_user_id is None:
        return None
    if candidate_type == Vote.CandidateType.PLAYER and candidate_user_id is not None:
        try:
            candidate = User.objects.get(pk=candidate_user_id)
        except User.DoesNotExist as exc:
            raise NotAllowed("Winner must be an active player.") from exc
        if LobbyPlayer.objects.filter(
            lobby=lobby, user=candidate, is_active=True
        ).exists():
            return candidate
    raise NotAllowed("Choose Banker or an active player as the result.")


@transaction.atomic
def void_round(round_id: int, actor: User) -> Round:
    """Refund every bet and open a fresh round with the same dealer."""
    lobby, round_obj = _locked_round(round_id)
    _require_admin(lobby, actor)
    _require_active_game(lobby)
    if round_obj.state not in (
        Round.State.FIRST_BET,
        Round.State.BETTING,
        Round.State.VOTING,
    ):
        raise InvalidState("This round cannot be voided.")
    for bet in Bet.objects.select_for_update().filter(round=round_obj, amount__gt=0):
        lobby.pool -= bet.amount
        _record(lobby, bet.user, round_obj, bet.amount, LedgerEntry.Reason.VOID_REFUND)
    if lobby.pool < 0:
        raise InvalidState("Pot invariant violated while refunding bets.")
    lobby.save(update_fields=["pool"])
    round_obj.state = Round.State.VOIDED
    round_obj.ended_at = timezone.now()
    round_obj.save(update_fields=["state", "ended_at"])
    dealer = LobbyPlayer.objects.get(lobby=lobby, user=round_obj.dealer)
    _make_round(lobby, round_obj.number + 1, dealer)
    _emit(lobby.id, "round_voided")
    return round_obj


@transaction.atomic
def skip_round(round_id: int, actor: User) -> Round:
    """Skip a round with no positive bets and rotate the dealer."""
    lobby, round_obj = _locked_round(round_id)
    _require_admin(lobby, actor)
    _require_active_game(lobby)
    if round_obj.state not in (
        Round.State.FIRST_BET,
        Round.State.BETTING,
        Round.State.VOTING,
    ):
        raise InvalidState("Only a betting round can be skipped.")
    if round_obj.bets.filter(amount__gt=0).exists():
        raise InvalidState("A round with bets cannot be skipped.")
    round_obj.state = Round.State.SKIPPED
    round_obj.ended_at = timezone.now()
    round_obj.save(update_fields=["state", "ended_at"])
    dealer = LobbyPlayer.objects.get(lobby=lobby, user=round_obj.dealer)
    next_dealer = next_in_direction(dealer, _ordered_seats(lobby), lobby.direction)
    _make_round(lobby, round_obj.number + 1, next_dealer)
    _emit(lobby.id, "round_skipped")
    return round_obj


@transaction.atomic
def end_game(lobby_id: int, actor: User) -> Lobby:
    """End an active or waiting lobby without altering its ledger."""
    lobby = Lobby.objects.select_for_update().get(pk=lobby_id)
    _require_admin(lobby, actor)
    if lobby.status == Lobby.Status.ENDED:
        raise InvalidState("This game has already ended.")
    lobby.status = Lobby.Status.ENDED
    lobby.save(update_fields=["status"])
    _emit(lobby.id, "game_ended")
    return lobby
