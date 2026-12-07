"""REST endpoints; game rules and state transitions live in services."""

from __future__ import annotations

from uuid import UUID

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import services
from .models import Lobby, Round
from .snapshots import lobby_snapshot


def _failure(error: services.GameError) -> Response:
    code = (
        status.HTTP_409_CONFLICT
        if isinstance(error, (services.InvalidState, services.NotYourTurn))
        else status.HTTP_400_BAD_REQUEST
        if isinstance(error, services.InvalidAmount)
        else status.HTTP_403_FORBIDDEN
    )
    return Response({"detail": str(error)}, status=code)


def _uuid(data: dict, key: str = "request_id") -> UUID:
    try:
        return UUID(str(data[key]))
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise services.NotAllowed(f"{key} must be a valid UUID.") from exc


def _integer(data: dict, key: str, required: bool = True) -> int | None:
    value = data.get(key)
    if value is None and not required:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise services.NotAllowed(f"{key} must be a whole number.")
    return value


def _run(action):
    try:
        return action()
    except services.GameError as error:
        return _failure(error)


@api_view(["POST"])
def create_lobby(request):
    def action():
        share = _integer(request.data, "share", required=False)
        lobby = services.create_lobby(request.user, 10 if share is None else share)
        return Response(lobby_snapshot(lobby.id), status=status.HTTP_201_CREATED)

    return _run(action)


@api_view(["POST"])
def join_lobby(request, code: str):
    def action():
        lobby = services.join_lobby(request.user, code)
        return Response(lobby_snapshot(lobby.id))

    return _run(action)


@api_view(["GET"])
def lobby_state(request, lobby_id: int):
    lobby = get_object_or_404(Lobby, pk=lobby_id)
    if not lobby.players.filter(user=request.user, is_active=True).exists():
        return Response({"detail": "You are not a member of this lobby."}, status=403)
    return Response(lobby_snapshot(lobby.id))


@api_view(["PATCH"])
def lobby_settings(request, lobby_id: int):
    def action():
        lobby = services.update_settings(
            lobby_id,
            request.user,
            _integer(request.data, "share", required=False),
            request.data.get("direction"),
        )
        return Response(lobby_snapshot(lobby.id))

    return _run(action)


@api_view(["PATCH"])
def lobby_seats(request, lobby_id: int):
    def action():
        user_ids = request.data.get("user_ids")
        if not isinstance(user_ids, list):
            raise services.NotAllowed("user_ids must be an ordered list.")
        lobby = services.update_seats(
            lobby_id,
            request.user,
            [_integer({"id": value}, "id") for value in user_ids],
            _integer(request.data, "dealer_id", required=False),
        )
        return Response(lobby_snapshot(lobby.id))

    return _run(action)


@api_view(["POST"])
def start_game(request, lobby_id: int):
    def action():
        dealer_id = _integer(request.data, "dealer_id", required=False)
        round_obj = services.start_game(lobby_id, request.user, dealer_id)
        return Response(
            lobby_snapshot(round_obj.lobby_id), status=status.HTTP_201_CREATED
        )

    return _run(action)


def _round_id(round_id: int) -> int:
    return get_object_or_404(Round, pk=round_id).id


@api_view(["POST"])
def bet(request, round_id: int):
    def action():
        result = services.place_bet(
            _round_id(round_id),
            request.user,
            _integer(request.data, "amount"),
            _uuid(request.data),
            _integer(request.data, "on_behalf_of", required=False),
        )
        return Response(lobby_snapshot(result.round.lobby_id))

    return _run(action)


@api_view(["POST"])
def fold(request, round_id: int):
    def action():
        result = services.fold(
            _round_id(round_id),
            request.user,
            _uuid(request.data),
            _integer(request.data, "on_behalf_of", required=False),
        )
        return Response(lobby_snapshot(result.round.lobby_id))

    return _run(action)


@api_view(["POST"])
def vote(request, round_id: int):
    def action():
        result = services.cast_vote(
            _round_id(round_id),
            request.user,
            request.data.get("candidate_type", ""),
            _integer(request.data, "candidate_user_id", required=False),
            _uuid(request.data),
            _integer(request.data, "on_behalf_of", required=False),
        )
        return Response(lobby_snapshot(result.round.lobby_id))

    return _run(action)


@api_view(["POST"])
def force_result(request, round_id: int):
    def action():
        result = services.force_result(
            _round_id(round_id),
            request.user,
            request.data.get("candidate_type", ""),
            _integer(request.data, "candidate_user_id", required=False),
        )
        return Response(lobby_snapshot(result.lobby_id))

    return _run(action)


@api_view(["POST"])
def void_round(request, round_id: int):
    def action():
        result = services.void_round(_round_id(round_id), request.user)
        return Response(lobby_snapshot(result.lobby_id))

    return _run(action)


@api_view(["POST"])
def skip_round(request, round_id: int):
    def action():
        result = services.skip_round(_round_id(round_id), request.user)
        return Response(lobby_snapshot(result.lobby_id))

    return _run(action)


@api_view(["POST"])
def end_game(request, lobby_id: int):
    def action():
        lobby = services.end_game(lobby_id, request.user)
        return Response(lobby_snapshot(lobby.id))

    return _run(action)
