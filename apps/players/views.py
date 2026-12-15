from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Player


class GuestLoginSerializer(serializers.Serializer):
    username = serializers.CharField(min_length=2, max_length=20, trim_whitespace=True)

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
        player = Player.objects.create(username=data.validated_data["username"])
        return Response(
            {
                "player_id": str(player.id),
                "username": player.username,
                "session_token": player.session_token,
            },
            status=status.HTTP_201_CREATED,
        )
