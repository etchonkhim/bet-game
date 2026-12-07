from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models


class Lobby(models.Model):
    class Status(models.TextChoices):
        WAITING = "WAITING"
        ACTIVE = "ACTIVE"
        ENDED = "ENDED"

    class Direction(models.TextChoices):
        CCW = "CCW"
        CW = "CW"

    code = models.CharField(max_length=6, unique=True)
    admin = models.ForeignKey(User, on_delete=models.PROTECT, related_name="admin_lobbies")
    share = models.IntegerField(default=10, validators=[MinValueValidator(1)])
    direction = models.CharField(max_length=3, choices=Direction.choices, default=Direction.CCW)
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.WAITING)
    pool = models.IntegerField(default=0, validators=[MinValueValidator(0)])


class LobbyPlayer(models.Model):
    lobby = models.ForeignKey(Lobby, on_delete=models.CASCADE, related_name="players")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    seat_index = models.IntegerField()
    net_total = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("lobby", "user")
        ordering = ["seat_index"]


class Round(models.Model):
    class State(models.TextChoices):
        FIRST_BET = "FIRST_BET"
        BETTING = "BETTING"
        VOTING = "VOTING"
        COMPLETED = "COMPLETED"
        VOIDED = "VOIDED"
        SKIPPED = "SKIPPED"

    lobby = models.ForeignKey(Lobby, on_delete=models.CASCADE, related_name="rounds")
    number = models.IntegerField()
    dealer = models.ForeignKey(User, on_delete=models.PROTECT)
    state = models.CharField(max_length=12, choices=State.choices, default=State.FIRST_BET)
    turn_order = models.JSONField(default=list)
    current_turn_index = models.IntegerField(default=0)
    result = models.CharField(max_length=6, null=True, blank=True)
    host_forced = models.BooleanField(default=False)
    winner = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("lobby", "number")
        ordering = ["number"]


class Bet(models.Model):
    round = models.ForeignKey(Round, on_delete=models.CASCADE, related_name="bets")
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    amount = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    folded = models.BooleanField(default=False)
    cast_by_host = models.BooleanField(default=False)
    request_id = models.UUIDField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("round", "user")


class Vote(models.Model):
    class CandidateType(models.TextChoices):
        PLAYER = "PLAYER"
        BANKER = "BANKER"

    round = models.ForeignKey(Round, on_delete=models.CASCADE, related_name="votes")
    voter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    candidate_type = models.CharField(max_length=6, choices=CandidateType.choices)
    candidate_user = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    cast_by_host = models.BooleanField(default=False)
    request_id = models.UUIDField(unique=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("round", "voter")


class VoteRequest(models.Model):
    vote = models.ForeignKey(Vote, on_delete=models.CASCADE, related_name="requests")
    request_id = models.UUIDField(unique=True)


class LedgerEntry(models.Model):
    class Reason(models.TextChoices):
        SEED = "seed"
        RESEED = "reseed"
        BET = "bet"
        WIN_RETURN = "win_return"
        WIN_PAYOUT = "win_payout"
        VOID_REFUND = "void_refund"

    lobby = models.ForeignKey(Lobby, on_delete=models.CASCADE, related_name="ledger")
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    round = models.ForeignKey(Round, null=True, blank=True, on_delete=models.PROTECT)
    delta = models.IntegerField()
    reason = models.CharField(max_length=20, choices=Reason.choices)
    created_at = models.DateTimeField(auto_now_add=True)
