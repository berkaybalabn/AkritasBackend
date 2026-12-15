from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .models import Player


class BearerPlayerAuthentication(BaseAuthentication):
    """`Authorization: Bearer <session_token>` ile oyuncuyu bulur. Bot hesapları giriş yapamaz."""

    keyword = b"bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Geçersiz Authorization başlığı.")
        try:
            token = parts[1].decode()
        except UnicodeError:
            raise AuthenticationFailed("Geçersiz token.")
        player = Player.objects.filter(session_token=token, is_bot=False).first()
        if player is None:
            raise AuthenticationFailed("Geçersiz oturum anahtarı.")
        return player, token

    def authenticate_header(self, request):
        return "Bearer"
