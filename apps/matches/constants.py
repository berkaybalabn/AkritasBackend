DISTRICTS = {
    "fatih": ("Fatih", "Avrupa"),
    "bakirkoy": ("Bakırköy", "Avrupa"),
    "beyoglu": ("Beyoğlu", "Avrupa"),
    "sisli": ("Şişli", "Avrupa"),
    "besiktas": ("Beşiktaş", "Avrupa"),
    "uskudar": ("Üsküdar", "Anadolu"),
    "kadikoy": ("Kadıköy", "Anadolu"),
}
DISTRICT_CODES = list(DISTRICTS)

# Komşuluk grafiği (doküman v2.0 §3.3). Çift yönlüdür; Boğaz ve deniz hatları da komşuluk sayılır.
ADJACENCY = {
    "bakirkoy": ["fatih"],
    "fatih": ["bakirkoy", "beyoglu", "kadikoy"],
    "beyoglu": ["fatih", "sisli", "besiktas"],
    "sisli": ["beyoglu", "besiktas"],
    "besiktas": ["beyoglu", "sisli", "uskudar"],
    "uskudar": ["besiktas", "kadikoy"],
    "kadikoy": ["uskudar", "fatih"],
}

# Başkent Kuşatması: her oyuncunun savunduğu 5 sur kapısı (sıralı)
GATES = [
    ("yedikule", "Yedikule Kapısı"),
    ("samatya", "Samatya Kapısı"),
    ("balat", "Balat Kapısı"),
    ("eminonu", "Eminönü Kapısı"),
    ("sultanahmet", "Sultanahmet (Son Kale)"),
]
GATE_CODES = [c for c, _ in GATES]

ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 0/O, 1/I karışmasın
BOT_USERNAME = "Bot Akritas"
