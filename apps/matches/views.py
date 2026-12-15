from django.db import transaction
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import GameError

from . import engine
from .constants import DISTRICT_CODES
from .models import Match
from .state import build_state


class CreateMatchSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=Match.Mode.values, default=Match.Mode.PVP)
    difficulty = serializers.ChoiceField(choices=Match.Difficulty.values, default=Match.Difficulty.NORMAL)
    duration_seconds = serializers.IntegerField(min_value=60, max_value=1800, required=False)


class StartTurnSerializer(serializers.Serializer):
    # İlçe kodu ya da (kuşatmada, Lağımcı ile) sur kapısı kodu
    target_district_code = serializers.CharField(required=False, allow_null=True)


class AnswerSerializer(serializers.Serializer):
    option_index = serializers.IntegerField(required=False)
    numeric_value = serializers.FloatField(required=False)


class AbilitySerializer(serializers.Serializer):
    ability_type = serializers.CharField(required=False)
    target_district_code = serializers.ChoiceField(choices=DISTRICT_CODES, required=False)
    chosen_category = serializers.CharField(required=False)


class DistrictSerializer(serializers.Serializer):
    district_code = serializers.ChoiceField(choices=DISTRICT_CODES)


def _locked_match(**lookup):
    # `of=("self",)`: PostgreSQL, nullable join (player2) üzerinde FOR UPDATE'e izin vermez.
    qs = Match.objects.select_for_update(of=("self",)).select_related("player1", "player2")
    match = qs.filter(**lookup).first()
    if match is None:
        raise GameError("match_not_found", "Maç bulunamadı.", 404)
    return match


def _participant_match(request, match_id):
    match = _locked_match(id=match_id)
    if not match.is_participant(request.user.id):
        raise GameError("not_a_participant", "Bu maçın oyuncusu değilsiniz.", 403)
    return match


def _run(request, match_id, action=None):
    """Kilitle -> görüldü işaretle -> süresi dolanları işle -> eylemi uygula -> kaydet -> durumu döndür."""
    with transaction.atomic():
        match = _participant_match(request, match_id)
        now = timezone.now()
        before = match.version
        engine.mark_seen(match, request.user.id, now)
        engine.advance(match, now)
        if action:
            action(match, now)
            engine.advance(match, now)
        match.save()
        state = build_state(match, request.user, now)
    return state, before


class MatchCreateView(APIView):
    @extend_schema(request=CreateMatchSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        data = CreateMatchSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        with transaction.atomic():
            now = timezone.now()
            match = engine.create_match(
                request.user, v["mode"], v["difficulty"], now, duration=v.get("duration_seconds")
            )
            state = build_state(match, request.user, now)
        return Response(state, status=status.HTTP_201_CREATED)


class MatchJoinView(APIView):
    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, room_code):
        with transaction.atomic():
            match = _locked_match(room_code=room_code.upper())
            now = timezone.now()
            engine.advance(match, now)  # süresi dolmuş odaya katılım engellensin
            engine.join_match(match, request.user, now)
            match.save()
            state = build_state(match, request.user, now)
        return Response(state)


class MatchStateView(APIView):
    @extend_schema(
        parameters=[OpenApiParameter("since", int, description="İstemcideki son `version`; değişmediyse hafif yanıt döner.")],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request, match_id):
        state, _ = _run(request, match_id)
        since = request.query_params.get("since")
        if since is not None and since.isdigit() and int(since) == state["version"]:
            return Response({"changed": False, "version": state["version"], "server_time": state["server_time"]})
        return Response({"changed": True, **state})


class TurnStartView(APIView):
    @extend_schema(request=StartTurnSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, match_id):
        data = StartTurnSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        target = data.validated_data.get("target_district_code")
        state, _ = _run(request, match_id, lambda m, now: engine.start_turn(m, request.user, target, now))
        return Response(state)


class TurnAnswerView(APIView):
    @extend_schema(request=AnswerSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, match_id, turn_id):
        data = AnswerSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        payload = dict(data.validated_data)
        state, _ = _run(
            request, match_id, lambda m, now: engine.submit_answer(m, turn_id, request.user, payload, now)
        )
        return Response(state)


class DistrictClaimView(APIView):
    @extend_schema(request=DistrictSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, match_id):
        data = DistrictSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        code = data.validated_data["district_code"]
        state, _ = _run(request, match_id, lambda m, now: engine.claim_district(m, request.user, code, now))
        return Response(state)


class DistrictForfeitView(APIView):
    @extend_schema(request=DistrictSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, match_id):
        data = DistrictSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        code = data.validated_data["district_code"]
        state, _ = _run(request, match_id, lambda m, now: engine.forfeit_district(m, request.user, code, now))
        return Response(state)


class AbilityActivateView(APIView):
    @extend_schema(request=AbilitySerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, match_id):
        data = AbilitySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        payload = dict(data.validated_data)
        state, _ = _run(request, match_id, lambda m, now: engine.activate_ability(m, request.user, payload, now))
        return Response(state)


class JokerView(APIView):
    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, match_id):
        state, _ = _run(request, match_id, lambda m, now: engine.use_joker(m, request.user, now))
        return Response(state)


class MatchLeaveView(APIView):
    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, match_id):
        state, _ = _run(request, match_id, lambda m, now: engine.leave_match(m, request.user, now))
        return Response(state)
