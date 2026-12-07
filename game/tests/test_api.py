from uuid import uuid4

import pytest
from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APIClient

from config.asgi import application
from game import services
from game.models import Round, Vote


@pytest.mark.django_db
@override_settings(
    CSRF_TRUSTED_ORIGINS=["http://192.168.88.254:5173"]
)
def test_session_auth_csrf_and_action_responses_are_lobby_snapshots():
    client = APIClient(enforce_csrf_checks=True)
    response = client.post(
        "/api/auth/register",
        {"username": "api-host", "password": "test-password"},
        format="json",
    )
    assert response.status_code == 200
    csrf_token = client.cookies["csrftoken"].value
    headers = {
        "HTTP_X_CSRFTOKEN": csrf_token,
        "HTTP_ORIGIN": "http://192.168.88.254:5173",
    }

    response = client.post(
        "/api/lobbies", {"share": 10}, format="json", **headers
    )
    assert response.status_code == 201
    lobby_id = response.data["id"]
    for username in ("api-player-1", "api-player-2"):
        player = User.objects.create_user(username=username)
        services.join_lobby(player, response.data["code"])

    response = client.post(
        f"/api/lobbies/{lobby_id}/start", {}, format="json", **headers
    )
    assert response.status_code == 201
    round_id = response.data["round"]["id"]
    current_round = Round.objects.get(pk=round_id)
    first_user_id = current_round.turn_order[0]
    response = client.post(
        f"/api/rounds/{round_id}/bet",
        {
            "amount": 2,
            "request_id": str(uuid4()),
            "on_behalf_of": first_user_id,
        },
        format="json",
        **headers,
    )
    assert response.status_code == 200
    assert response.data["pool"] == 32
    assert response.data["round"]["bets"][0]["amount"] == 2
    assert any("Host bet 2 for" in entry["message"] for entry in response.data["log"])

    for user_id in current_round.turn_order[1:]:
        response = client.post(
            f"/api/rounds/{round_id}/fold",
            {"request_id": str(uuid4()), "on_behalf_of": user_id},
            format="json",
            **headers,
        )
        assert response.status_code == 200
    for user_id in current_round.turn_order:
        response = client.post(
            f"/api/rounds/{round_id}/vote",
            {
                "candidate_type": Vote.CandidateType.BANKER,
                "request_id": str(uuid4()),
                "on_behalf_of": user_id,
            },
            format="json",
            **headers,
        )
        assert response.status_code == 200
        assert "pool" in response.data
        assert "round" in response.data
    assert response.data["round"]["number"] == 2
    assert response.data["round_history"][0]["result"] == Vote.CandidateType.BANKER


@pytest.mark.django_db
def test_session_can_be_restored_and_login_with_existing_session_uses_csrf():
    user = User.objects.create_user(username="session-user", password="test-password")
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)

    response = client.get("/api/auth/session")

    assert response.status_code == 200
    assert response.data == {
        "authenticated": True,
        "id": user.id,
        "username": user.username,
    }
    csrf_token = client.cookies["csrftoken"].value

    response = client.post(
        "/api/auth/login",
        {"username": "session-user", "password": "test-password"},
        format="json",
    )
    assert response.status_code == 403

    response = client.post(
        "/api/auth/login",
        {"username": "session-user", "password": "test-password"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert response.status_code == 200
    assert response.data == {"id": user.id, "username": user.username}


@pytest.mark.django_db(transaction=True)
def test_websocket_requires_membership_and_closes_on_client_messages():
    with override_settings(
        CHANNEL_LAYERS={
            "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
        }
    ):
        user = User.objects.create_user(
            username="socket-host", password="test-password"
        )
        lobby = services.create_lobby(user)
        client = APIClient()
        client.force_login(user)
        cookie = client.cookies["sessionid"].value

        async def exercise_socket():
            member = WebsocketCommunicator(
                application,
                f"/ws/lobby/{lobby.id}/",
                headers=[(b"cookie", f"sessionid={cookie}".encode())],
            )
            connected, _ = await member.connect()
            assert connected
            initial = await member.receive_json_from()
            assert initial["type"] == "lobby_updated"
            assert initial["snapshot"]["id"] == lobby.id

            await database_sync_to_async(services.update_settings)(
                lobby.id, user, direction="CW"
            )
            updated = await member.receive_json_from()
            assert updated["type"] == "lobby_updated"
            assert updated["snapshot"]["direction"] == "CW"

            await member.send_json_to({"action": "bet"})
            closed = await member.receive_output()
            assert closed["type"] == "websocket.close"
            assert closed["code"] == 1008
            await member.disconnect()

            anonymous = WebsocketCommunicator(
                application, f"/ws/lobby/{lobby.id}/"
            )
            connected, _ = await anonymous.connect()
            assert not connected

        async_to_sync(exercise_socket)()


@pytest.mark.django_db
def test_non_member_cannot_read_lobby_snapshot():
    host = User.objects.create_user(username="private-host")
    visitor = User.objects.create_user(username="visitor")
    lobby = services.create_lobby(host)
    client = APIClient()
    client.force_authenticate(visitor)

    response = client.get(f"/api/lobbies/{lobby.id}/state")

    assert response.status_code == 403
