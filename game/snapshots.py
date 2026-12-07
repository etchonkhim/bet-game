"""Read-only lobby snapshots shared by REST and WebSocket clients."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import User

from .models import Bet, LedgerEntry, Lobby, LobbyPlayer, Round, Vote


def _round_snapshot(round_obj: Round | None) -> dict[str, Any] | None:
    if round_obj is None:
        return None
    bets = list(
        Bet.objects.filter(round=round_obj)
        .select_related("user")
        .order_by("created_at", "id")
    )
    votes = list(
        Vote.objects.filter(round=round_obj)
        .select_related("voter", "candidate_user")
        .order_by("updated_at", "id")
    )
    return {
        "id": round_obj.id,
        "number": round_obj.number,
        "dealer_id": round_obj.dealer_id,
        "state": round_obj.state,
        "turn_order": round_obj.turn_order,
        "current_turn_index": round_obj.current_turn_index,
        "result": round_obj.result,
        "host_forced": round_obj.host_forced,
        "winner_id": round_obj.winner_id,
        "started_at": round_obj.started_at.isoformat(),
        "ended_at": round_obj.ended_at.isoformat() if round_obj.ended_at else None,
        "bets": [
            {
                "user_id": bet.user_id,
                "username": bet.user.username,
                "amount": bet.amount,
                "folded": bet.folded,
            }
            for bet in bets
        ],
        "votes": [
            {
                "voter_id": vote.voter_id,
                "voter": vote.voter.username,
                "candidate_type": vote.candidate_type,
                "candidate_user_id": vote.candidate_user_id,
                "candidate": (
                    vote.candidate_user.username
                    if vote.candidate_user_id
                    else "Banker"
                ),
                "cast_by_host": vote.cast_by_host,
            }
            for vote in votes
        ],
    }


def _event_log(lobby: Lobby) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for bet in Bet.objects.filter(round__lobby=lobby).select_related("user", "round"):
        entries.append(
            {
                "at": bet.created_at.isoformat(),
                "round": bet.round.number,
                "kind": "fold" if bet.folded else "bet",
                "user": bet.user.username,
                "amount": bet.amount,
                "message": (
                    (
                        f"Host folded for {bet.user.username}"
                        if bet.cast_by_host
                        else f"{bet.user.username} folded"
                    )
                    if bet.folded
                    else (
                        f"Host bet {bet.amount} for {bet.user.username}"
                        if bet.cast_by_host
                        else f"{bet.user.username} bet {bet.amount}"
                    )
                ),
            }
        )
    for vote in Vote.objects.filter(round__lobby=lobby).select_related(
        "voter", "candidate_user", "round"
    ):
        candidate = vote.candidate_user.username if vote.candidate_user_id else "Banker"
        entries.append(
            {
                "at": vote.updated_at.isoformat(),
                "round": vote.round.number,
                "kind": "host_vote" if vote.cast_by_host else "vote",
                "user": vote.voter.username,
                "message": (
                    f"Host voted for {vote.voter.username}: {candidate}"
                    if vote.cast_by_host
                    else f"{vote.voter.username} voted for {candidate}"
                ),
            }
        )
    for entry in LedgerEntry.objects.filter(lobby=lobby).select_related("user", "round"):
        entries.append(
            {
                "at": entry.created_at.isoformat(),
                "round": entry.round.number if entry.round_id else None,
                "kind": entry.reason,
                "user": entry.user.username,
                "amount": entry.delta,
                "message": f"{entry.user.username}: {entry.reason} {entry.delta:+d}",
            }
        )
    for round_obj in Round.objects.filter(lobby=lobby).select_related("winner"):
        if round_obj.host_forced:
            candidate = round_obj.winner.username if round_obj.winner_id else "Banker"
            message = f"Host forced result: {candidate}"
        elif round_obj.state == Round.State.VOIDED:
            message = "Host voided the round"
        elif round_obj.state == Round.State.SKIPPED:
            message = "Host skipped the round"
        else:
            continue
        entries.append(
            {
                "at": round_obj.ended_at.isoformat(),
                "round": round_obj.number,
                "kind": "host_override",
                "user": lobby.admin.username,
                "message": message,
            }
        )
    return sorted(entries, key=lambda event: event["at"])


def lobby_snapshot(lobby_id: int) -> dict[str, Any]:
    """Return canonical server state for initial load and every socket update."""
    lobby = Lobby.objects.get(pk=lobby_id)
    seats = list(
        LobbyPlayer.objects.filter(lobby=lobby)
        .select_related("user")
        .order_by("seat_index")
    )
    rounds = list(Round.objects.filter(lobby=lobby).order_by("-number")[:10])
    current_round = rounds[0] if rounds else None
    dealer = current_round.dealer if current_round else None
    return {
        "id": lobby.id,
        "code": lobby.code,
        "admin_id": lobby.admin_id,
        "share": lobby.share,
        "direction": lobby.direction,
        "status": lobby.status,
        "pool": lobby.pool,
        "seats": [
            {
                "id": player.user_id,
                "username": player.user.username,
                "seat_index": player.seat_index,
                "net_total": player.net_total,
                "is_active": player.is_active,
            }
            for player in seats
        ],
        "dealer_id": dealer.id if dealer else None,
        "round": _round_snapshot(current_round),
        "round_history": [_round_snapshot(item) for item in rounds[1:]],
        "log": _event_log(lobby),
    }


def user_is_lobby_member(lobby_id: int, user: User) -> bool:
    """Check that the authenticated user belongs to the requested lobby."""
    return LobbyPlayer.objects.filter(
        lobby_id=lobby_id, user=user, is_active=True
    ).exists()
