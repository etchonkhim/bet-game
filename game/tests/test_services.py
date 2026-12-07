from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connection
from django.test import override_settings

from game import services
from game.models import Bet, LedgerEntry, Lobby, LobbyPlayer, Round, Vote


pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("channel_layer"),
]


@pytest.fixture
def channel_layer():
    with override_settings(
        CHANNEL_LAYERS={
            "default": {
                "BACKEND": "channels.layers.InMemoryChannelLayer",
                "CONFIG": {},
            }
        }
    ):
        yield


@pytest.fixture
def game():
    users = [User.objects.create_user(username=f"player{index}") for index in range(3)]
    lobby = services.create_lobby(users[0], share=10)
    services.join_lobby(users[1], lobby.code)
    services.join_lobby(users[2], lobby.code)
    round_obj = services.start_game(lobby.id, users[0], users[0].id)
    lobby.refresh_from_db()
    return users, lobby, round_obj


def assert_invariant(lobby):
    lobby.refresh_from_db()
    total = sum(
        LobbyPlayer.objects.filter(lobby=lobby).values_list("net_total", flat=True)
    )
    assert total + lobby.pool == 0


def bet_turn(round_obj, user, amount=1):
    return services.place_bet(round_obj.id, user, amount, uuid4())


def reach_voting(round_obj, users, first_amount=1):
    for user_id in round_obj.turn_order:
        user = next(player for player in users if player.id == user_id)
        if user == users[0]:
            services.fold(round_obj.id, user, uuid4())
        else:
            bet_turn(round_obj, user, first_amount)
    round_obj.refresh_from_db()
    assert round_obj.state == Round.State.VOTING


def test_seed_and_directional_queue_and_invariant(game):
    users, lobby, round_obj = game
    assert lobby.pool == 30
    assert round_obj.turn_order == [users[1].id, users[2].id, users[0].id]
    assert_invariant(lobby)

    services.update_settings(lobby.id, users[0], direction=Lobby.Direction.CW)
    services.update_seats(lobby.id, users[0], [users[0].id, users[1].id, users[2].id])
    round_obj.refresh_from_db()
    assert round_obj.turn_order == [users[2].id, users[1].id, users[0].id]


def test_pot_caps_bets_and_dealer_can_bet_earlier_round_bets(game):
    users, lobby, round_obj = game
    first = bet_turn(round_obj, users[1], 10)
    assert first.amount == 10
    assert services.place_bet(round_obj.id, users[2], 30, uuid4()).amount == 30
    assert services.place_bet(round_obj.id, users[0], 60, uuid4()).amount == 60
    assert_invariant(lobby)


def test_rejects_out_of_turn_and_over_pot_bets(game):
    users, lobby, round_obj = game
    with pytest.raises(services.NotYourTurn):
        bet_turn(round_obj, users[0], 1)
    with pytest.raises(services.InvalidAmount):
        bet_turn(round_obj, users[1], lobby.pool + 1)
    assert not Bet.objects.filter(round=round_obj).exists()
    assert_invariant(lobby)


def test_duplicate_bet_request_is_idempotent(game):
    users, lobby, round_obj = game
    request_id = uuid4()
    first = services.place_bet(round_obj.id, users[1], 4, request_id)
    repeated = services.place_bet(round_obj.id, users[1], 99, request_id)
    assert repeated.id == first.id
    assert Bet.objects.filter(round=round_obj).count() == 1
    assert_invariant(lobby)
    services.void_round(round_obj.id, users[0])
    next_round = Round.objects.filter(lobby=lobby).order_by("-number").first()
    with pytest.raises(services.NotAllowed):
        services.place_bet(next_round.id, users[1], 1, request_id)


def test_player_payout_and_banker_payout(game):
    users, lobby, round_obj = game
    reach_voting(round_obj, users, first_amount=5)
    for voter in users:
        services.cast_vote(
            round_obj.id,
            voter,
            Vote.CandidateType.PLAYER,
            users[1].id,
            uuid4(),
        )
    round_obj.refresh_from_db()
    lobby.refresh_from_db()
    assert round_obj.state == Round.State.COMPLETED
    assert round_obj.winner_id == users[1].id
    assert lobby.pool == 30
    assert LedgerEntry.objects.filter(
        round=round_obj, user=users[1], reason=LedgerEntry.Reason.WIN_RETURN, delta=5
    ).exists()
    assert_invariant(lobby)

    next_round = Round.objects.filter(lobby=lobby).order_by("-number").first()
    reach_voting(next_round, users, first_amount=1)
    for voter in users:
        services.cast_vote(
            next_round.id,
            voter,
            Vote.CandidateType.BANKER,
            None,
            uuid4(),
        )
    next_round.refresh_from_db()
    lobby.refresh_from_db()
    assert next_round.result == Vote.CandidateType.BANKER
    assert lobby.pool == 32
    assert_invariant(lobby)


def test_winning_full_pot_reseeds_and_keeps_invariant():
    users = [User.objects.create_user(username=f"full{index}") for index in range(2)]
    lobby = services.create_lobby(users[0], share=10)
    services.join_lobby(users[1], lobby.code)
    round_obj = services.start_game(lobby.id, users[0], users[0].id)
    services.place_bet(round_obj.id, users[1], 20, uuid4())
    services.fold(round_obj.id, users[0], uuid4())
    for voter in users:
        services.cast_vote(
            round_obj.id,
            voter,
            Vote.CandidateType.PLAYER,
            users[1].id,
            uuid4(),
        )
    round_obj.refresh_from_db()
    lobby.refresh_from_db()
    assert round_obj.state == Round.State.COMPLETED
    assert lobby.pool == 20
    assert LedgerEntry.objects.filter(reason=LedgerEntry.Reason.RESEED).count() == 2
    assert_invariant(lobby)


def test_vote_change_self_vote_and_no_lock_until_unanimous(game):
    users, lobby, round_obj = game
    reach_voting(round_obj, users, first_amount=2)
    request_id = uuid4()
    first = services.cast_vote(
        round_obj.id,
        users[0],
        Vote.CandidateType.PLAYER,
        users[0].id,
        request_id,
    )
    duplicate = services.cast_vote(
        round_obj.id,
        users[0],
        Vote.CandidateType.BANKER,
        None,
        request_id,
    )
    assert duplicate.id == first.id
    assert Vote.objects.filter(round=round_obj, voter=users[0]).count() == 1
    services.cast_vote(
        round_obj.id, users[1], Vote.CandidateType.BANKER, None, uuid4()
    )
    round_obj.refresh_from_db()
    assert round_obj.state == Round.State.VOTING
    replacement = services.cast_vote(
        round_obj.id,
        users[1],
        Vote.CandidateType.PLAYER,
        users[0].id,
        uuid4(),
    )
    services.cast_vote(
        round_obj.id,
        users[2],
        Vote.CandidateType.PLAYER,
        users[0].id,
        uuid4(),
    )
    assert replacement.id != first.id
    replay = services.cast_vote(
        round_obj.id,
        users[0],
        Vote.CandidateType.BANKER,
        None,
        request_id,
    )
    assert replay.id == first.id
    assert replay.candidate_type == Vote.CandidateType.PLAYER
    round_obj.refresh_from_db()
    assert round_obj.state == Round.State.COMPLETED
    assert_invariant(lobby)


def test_folded_player_can_vote_for_banker(game):
    users, lobby, round_obj = game
    for user_id in round_obj.turn_order:
        user = next(player for player in users if player.id == user_id)
        if user.id == users[1].id:
            services.fold(round_obj.id, user, uuid4())
        else:
            bet_turn(round_obj, user, 1)
    round_obj.refresh_from_db()
    assert round_obj.state == Round.State.VOTING
    for voter in users:
        services.cast_vote(
            round_obj.id, voter, Vote.CandidateType.BANKER, None, uuid4()
        )
    round_obj.refresh_from_db()
    assert round_obj.state == Round.State.COMPLETED
    assert_invariant(lobby)


def test_host_can_vote_for_a_player_and_force_a_result(game):
    users, lobby, round_obj = game
    with pytest.raises(services.NotAllowed):
        services.force_result(
            round_obj.id, users[1], Vote.CandidateType.BANKER, None
        )

    host_bet = services.place_bet(
        round_obj.id, users[0], 3, uuid4(), on_behalf_of=users[1].id
    )
    assert host_bet.cast_by_host
    services.place_bet(round_obj.id, users[2], 2, uuid4())
    services.place_bet(round_obj.id, users[0], 1, uuid4())
    round_obj.refresh_from_db()
    assert round_obj.state == Round.State.VOTING

    host_vote = services.cast_vote(
        round_obj.id,
        users[0],
        Vote.CandidateType.PLAYER,
        users[2].id,
        uuid4(),
        on_behalf_of=users[1].id,
    )
    assert host_vote.cast_by_host
    services.force_result(round_obj.id, users[0], Vote.CandidateType.BANKER)
    round_obj.refresh_from_db()
    assert round_obj.result == Vote.CandidateType.BANKER
    assert round_obj.host_forced
    assert_invariant(lobby)


def test_void_refunds_bets_and_keeps_dealer(game):
    users, lobby, round_obj = game
    bet_turn(round_obj, users[1], 8)
    original_dealer = round_obj.dealer_id
    services.void_round(round_obj.id, users[0])
    round_obj.refresh_from_db()
    lobby.refresh_from_db()
    new_round = Round.objects.filter(lobby=lobby).order_by("-number").first()
    assert round_obj.state == Round.State.VOIDED
    assert lobby.pool == 30
    assert new_round.dealer_id == original_dealer
    assert LedgerEntry.objects.filter(
        round=round_obj, reason=LedgerEntry.Reason.VOID_REFUND, delta=8
    ).exists()
    assert_invariant(lobby)


def test_skip_without_bets_rotates_dealer(game):
    users, lobby, round_obj = game
    for user_id in round_obj.turn_order:
        user = next(player for player in users if player.id == user_id)
        services.fold(round_obj.id, user, uuid4())
    round_obj.refresh_from_db()
    assert round_obj.state == Round.State.VOTING
    services.skip_round(round_obj.id, users[0])
    round_obj.refresh_from_db()
    next_round = Round.objects.filter(lobby=lobby).order_by("-number").first()
    assert round_obj.state == Round.State.SKIPPED
    assert next_round.dealer_id == users[1].id
    assert_invariant(lobby)


def test_join_only_on_fresh_first_bet_and_recomputes_order(game):
    users, lobby, round_obj = game
    newcomer = User.objects.create_user(username="newcomer")
    services.join_lobby(newcomer, lobby.code)
    lobby.refresh_from_db()
    round_obj.refresh_from_db()
    assert lobby.pool == 40
    assert newcomer.id in round_obj.turn_order
    assert_invariant(lobby)

    bet_turn(round_obj, users[1], 1)
    latecomer = User.objects.create_user(username="latecomer")
    with pytest.raises(services.InvalidState):
        services.join_lobby(latecomer, lobby.code)


def test_join_rejects_first_bet_when_pool_is_not_fresh_share_multiple(game):
    users, lobby, _ = game
    services.update_settings(lobby.id, users[0], share=20)
    newcomer = User.objects.create_user(username="not-fresh")

    with pytest.raises(services.InvalidState):
        services.join_lobby(newcomer, lobby.code)

    assert not LobbyPlayer.objects.filter(lobby=lobby, user=newcomer).exists()
    assert_invariant(lobby)


def test_ended_game_rejects_round_actions_and_seat_edits(game):
    users, lobby, round_obj = game
    services.end_game(lobby.id, users[0])

    with pytest.raises(services.InvalidState):
        services.place_bet(round_obj.id, users[1], 1, uuid4())
    with pytest.raises(services.InvalidState):
        services.fold(round_obj.id, users[1], uuid4())
    with pytest.raises(services.InvalidState):
        services.update_seats(lobby.id, users[0], [user.id for user in users])


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="SQLite does not enforce select_for_update row locks.",
)
def test_concurrent_bets_for_the_same_turn_only_one_succeeds(game):
    users, _, round_obj = game
    barrier = Barrier(2)

    def submit_bet():
        close_old_connections()
        barrier.wait()
        try:
            services.place_bet(round_obj.id, users[1], 2, uuid4())
            return "success"
        except services.NotYourTurn:
            return "wrong_turn"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: submit_bet(), range(2)))
    assert results.count("success") == 1
    assert results.count("wrong_turn") == 1
