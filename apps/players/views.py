from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import AVATARS, Player


class GuestLoginSerializer(serializers.Serializer):
    username = serializers.CharField(min_length=2, max_length=20, trim_whitespace=True)
    avatar = serializers.ChoiceField(choices=AVATARS, required=False)

    def validate_username(self, value):
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise serializers.ValidationError("Kullanıcı adı geçersiz karakter içeriyor.")
        return value


class GuestLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "guest"

    @extend_schema(request=GuestLoginSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        data = GuestLoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        player = Player.objects.create(**data.validated_data)
        return Response({**player_payload(player), "session_token": player.session_token}, status=status.HTTP_201_CREATED)


def player_payload(player):
    return {"player_id": str(player.id), "username": player.username, "avatar": player.avatar}


class ProfileUpdateSerializer(GuestLoginSerializer):
    username = serializers.CharField(min_length=2, max_length=20, trim_whitespace=True, required=False)


class MeView(APIView):
    """Oyuncunun kendi profili: kullanıcı adı ve piyon karakteri."""

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response(player_payload(request.user))

    @extend_schema(request=ProfileUpdateSerializer, responses={200: OpenApiTypes.OBJECT})
    def patch(self, request):
        data = ProfileUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        for field, value in data.validated_data.items():
            setattr(request.user, field, value)
        request.user.save(update_fields=list(data.validated_data) or None)
        return Response(player_payload(request.user))
