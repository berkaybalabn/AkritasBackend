import uuid

from django.db import models

from apps.players.models import Player
from apps.questions.models import Question


class Match(models.Model):
    class Mode(models.TextChoices):
        PVP = "pvp", "İki oyunculu"
        BOT = "bot", "Bilgisayara karşı"

    class Difficulty(models.TextChoices):
        EASY = "easy", "Kolay"
        NORMAL = "normal", "Normal"
        HARD = "hard", "Zor"

    class Phase(models.TextChoices):
        WAITING = "waiting"
        CONQUEST = "conquest"
        CHALLENGE = "challenge"
        CAPITAL_SIEGE = "capital_siege"
        FINISHED = "finished"

    class Status(models.TextChoices):
        WAITING = "waiting"
        IN_PROGRESS = "in_progress"
        COMPLETED = "completed"
        CANCELLED = "cancelled"

    class Step(models.TextChoices):
        IDLE = "idle"  # sıradaki oyuncu soruyu başlatmalı
        ANSWERING = "answering"  # aktif soru var
        SELECTING = "selecting"  # soru bitti, oyuncu ilçe seçmeli (fetih / ceza devri)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room_code = models.CharField(max_length=6, unique=True)
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.PVP)
    bot_difficulty = models.CharField(max_length=10, choices=Difficulty.choices, blank=True, default="")

    player1 = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="+")
    player2 = models.ForeignKey(Player, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    current_turn_player = models.ForeignKey(
        Player, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    phase = models.CharField(max_length=20, choices=Phase.choices, default=Phase.WAITING)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.WAITING)
    step = models.CharField(max_length=20, choices=Step.choices, default=Step.IDLE)
    step_deadline = models.DateTimeField(null=True, blank=True)
    bot_act_at = models.DateTimeField(null=True, blank=True)  # botun planlı bir sonraki hamlesi

    duration_seconds = models.IntegerField(default=300)
    started_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)

    winner = models.ForeignKey(Player, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    is_draw = models.BooleanField(default=False)
    end_reason = models.CharField(max_length=20, blank=True, default="")  # time_up, all_conquered, forfeit, disconnect, expired

    recent_categories = models.JSONField(default=list)
    # Yetenek durumu: used, armed, mehter_target, fortified, locks, akinci_chain (bkz. engine._fx)
    effects = models.JSONField(default=dict)
    player1_seen_at = models.DateTimeField(null=True, blank=True)
    player2_seen_at = models.DateTimeField(null=True, blank=True)

    # Her durum değişiminde artar; istemci `state/?since=<version>` ile gereksiz veri çekmez.
    version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.room_code

    def player_by_id(self, player_id):
        if self.player1_id == player_id:
            return self.player1
        if self.player2_id == player_id:
            return self.player2
        return None

    def opponent_id(self, player_id):
        return self.player2_id if self.player1_id == player_id else self.player1_id

    def is_participant(self, player_id):
        return player_id in (self.player1_id, self.player2_id)


class MatchDistrict(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="districts")
    district_code = models.CharField(max_length=20)
    owner = models.ForeignKey(Player, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["match", "district_code"], name="uniq_match_district")]


class MatchCapitalGate(models.Model):
    """Her oyuncunun savunduğu 5 sur kapısı. Hasar maç boyunca kalıcıdır."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="gates")
    defender = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="+")
    gate_code = models.CharField(max_length=20)
    gate_order = models.PositiveSmallIntegerField()
    is_breached = models.BooleanField(default=False)
    breached_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["gate_order"]
        constraints = [models.UniqueConstraint(fields=["match", "defender", "gate_code"], name="uniq_match_gate")]


class MatchTurn(models.Model):
    class Status(models.TextChoices):
        ANSWERING = "answering"
        AWAITING_SELECTION = "awaiting_selection"
        RESOLVED = "resolved"

    class SelectionKind(models.TextChoices):
        NONE = ""
        CLAIM = "claim"  # Faz 1: doğru bilen boş ilçe alır
        FORFEIT = "forfeit"  # Faz 2: bilemeyen kendi ilçesini devreder
        RETAKE = "retake"  # Kuşatma kırıldı: savunan, saldıranın ilçelerinden birini geri alır

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="turns")
    turn_number = models.IntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ANSWERING)

    attacker = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="+")
    defender = models.ForeignKey(Player, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    target_district_code = models.CharField(max_length=20, null=True, blank=True)
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    question_started_at = models.DateTimeField()

    attacker_answer = models.JSONField(null=True, blank=True)  # {"option_index": 2} | {"numeric_value": 12.5}
    defender_answer = models.JSONField(null=True, blank=True)
    attacker_answered_at = models.DateTimeField(null=True, blank=True)
    defender_answered_at = models.DateTimeField(null=True, blank=True)

    is_attacker_correct = models.BooleanField(null=True, blank=True)  # tur kazanıldı mı
    selection_kind = models.CharField(max_length=10, choices=SelectionKind.choices, blank=True, default="")
    transferred_district_code = models.CharField(max_length=20, null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    # Kuşatma, yetenek ve çok aşamalı tur alanları
    target_gate_code = models.CharField(max_length=20, null=True, blank=True)
    time_limit_seconds = models.IntegerField(default=15)
    stage = models.PositiveSmallIntegerField(default=1)  # Yeniçeri tahkimatı: 2 soru art arda
    stages = models.PositiveSmallIntegerField(default=1)
    ability = models.CharField(max_length=20, blank=True, default="")  # saldıranın bu turda kullandığı yetenek
    defense_ability = models.CharField(max_length=20, blank=True, default="")  # sipahi / kazasker
    hidden_category = models.BooleanField(default=False)  # Mehter: kategori gizli
    duel = models.BooleanField(default=False)  # Kazasker düellosu
    extra_penalty = models.PositiveSmallIntegerField(default=0)  # Akıncı: ek ilçe kaybı
    selection_player = models.ForeignKey(Player, on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["match", "turn_number"], name="uniq_match_turn")]
        ordering = ["turn_number"]
