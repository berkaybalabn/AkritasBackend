"""8 piyonun aktif yetenekleri (doküman v2.0 §3.5). Maç başına oyuncu başına 1 kullanım.

Yetenek, oyuncunun seçtiği piyondan (`Player.avatar`) gelir. Bilgisayarın yeteneği yoktur.
Burada yalnızca tanımlar var; kurallar `engine.py` içinde işlenir.
"""

ABILITIES = {
    "akinci": {
        "name": "Yıldırım Baskını",
        "description": "Meydan okumayı kazanırsan sıra rakibe geçmez, hemen ikinci saldırını yaparsın. Risk: ikinci saldırıda yanılırsan 2 ilçe kaybedersin.",
        "needs": None,
    },
    "lagimci": {
        "name": "Sur Altı Tüneli",
        "description": "Komşuluk kuralını yok sayar: sıradaki saldırında haritadaki herhangi bir rakip ilçeyi (kuşatmada istediğin sur kapısını) seçebilirsin.",
        "needs": None,
    },
    "topcu": {
        "name": "Ağır Bombardman",
        "description": "Sıradaki saldırında fethettiğin ilçe 1 tur dokunulmaz olur: rakip bir sonraki turda ona saldıramaz.",
        "needs": None,
    },
    "yeniceri": {
        "name": "Garnizon Tahkimatı",
        "description": "Kendi ilçelerinden birini tahkim edersin. Rakip onu almak için art arda 2 soruyu bilmek zorundadır.",
        "needs": "own_district",
    },
    "mehter": {
        "name": "Hücum Marşı",
        "description": "Rakibin bir sonraki turunda süre 15 sn yerine 9 sn olur ve sorunun kategorisi gizlenir.",
        "needs": None,
    },
    "seyhulislam": {
        "name": "Fetva",
        "description": "Sıradaki sorunun kategorisini 5 kategoriden sen seçersin.",
        "needs": "category",
    },
    "sipahi": {
        "name": "Süvari Manevrası",
        "description": "Meydan okumayı kaybedip ilçe devretmen gerektiğinde kullanılır: ceza iptal olur, sıra rakibe geçer.",
        "needs": None,
    },
    "kazasker": {
        "name": "Hüküm Bozma",
        "description": "Meydan okumayı kaybedip ilçe devretmen gerektiğinde kullanılır: ceza durur, tek soruluk 'En Yakını Tahmin' düellosu yapılır. Kazanırsan ilçeni korursun.",
        "needs": None,
    },
}

# Yeteneğin hangi eylemden önce kuşanılıp sonraki turda uygulandığı
ARMED_ABILITIES = {"akinci", "lagimci", "topcu", "seyhulislam"}
# Ceza anında (ilçe devri beklerken) kullanılanlar
PENALTY_ABILITIES = {"sipahi", "kazasker"}
