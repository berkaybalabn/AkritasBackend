"""Oyun süreleri. Ayarlarda GAME_<ISIM> ile değiştirilebilir (testler de bunu kullanır)."""
from django.conf import settings

DEFAULTS = {
    "MATCH_DURATION_SECONDS": 300,  # Maç süresi
    "ANSWER_SECONDS": 15,  # Soru cevaplama süresi
    "ANSWER_GRACE_SECONDS": 1.5,  # Ağ gecikmesi toleransı
    "TURN_START_TIMEOUT_SECONDS": 20,  # Sıradaki oyuncu soruyu başlatmazsa tur rakibe geçer
    "SELECTION_TIMEOUT_SECONDS": 15,  # İlçe seçimi (fetih / ceza devri) süresi; dolarsa rastgele seçilir
    "DISCONNECT_SECONDS": 35,  # Bu kadar süre hiç istek gelmezse oyuncu hükmen mağlup
    "ROOM_EXPIRY_SECONDS": 600,  # Rakip gelmeyen oda iptal olur
}


def rule(name):
    return getattr(settings, f"GAME_{name}", DEFAULTS[name])
