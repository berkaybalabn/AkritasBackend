import secrets
import uuid

from django.db import models


# Seçilebilir piyon karakterleri (Osmanlı birlikleri ve ilmiye/adliye); "bot" (Bizans akritası) yalnızca bilgisayar rakibine ayrılmıştır.
AVATARS = ["yeniceri", "sipahi", "lagimci", "akinci", "topcu", "mehter", "seyhulislam", "kazasker"]
BOT_AVATAR = "bot"


def new_session_token():
    return secrets.token_urlsafe(32)


class Player(models.Model):
    """Kayıtsız hızlı giriş oyuncusu (veya bilgisayar rakibi)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(max_length=20)
    session_token = models.CharField(max_length=64, unique=True, default=new_session_token)
    avatar = models.CharField(max_length=16, default=AVATARS[0])
    is_bot = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    # DRF'in request.user olarak kullanabilmesi için
    is_authenticated = True
    is_anonymous = False

    def __str__(self):
        return self.username
