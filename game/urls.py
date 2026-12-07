from django.urls import path

from . import views

urlpatterns = [
    path("lobbies", views.create_lobby, name="lobby-create"),
    path("lobbies/<str:code>/join", views.join_lobby, name="lobby-join"),
    path("lobbies/<int:lobby_id>/state", views.lobby_state, name="lobby-state"),
    path("lobbies/<int:lobby_id>/settings", views.lobby_settings, name="lobby-settings"),
    path("lobbies/<int:lobby_id>/seats", views.lobby_seats, name="lobby-seats"),
    path("lobbies/<int:lobby_id>/start", views.start_game, name="game-start"),
    path("lobbies/<int:lobby_id>/end", views.end_game, name="game-end"),
    path("rounds/<int:round_id>/bet", views.bet, name="round-bet"),
    path("rounds/<int:round_id>/fold", views.fold, name="round-fold"),
    path("rounds/<int:round_id>/vote", views.vote, name="round-vote"),
    path("rounds/<int:round_id>/force-result", views.force_result, name="round-force-result"),
    path("rounds/<int:round_id>/void", views.void_round, name="round-void"),
    path("rounds/<int:round_id>/skip", views.skip_round, name="round-skip"),
]
